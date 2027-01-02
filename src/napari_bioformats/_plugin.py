from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from bffile import BioFile

from ._channels import channel_axis, channel_colormaps, is_rgb
from ._names import layer_name

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from napari.types import LayerData

    # example_plugin.some_module
    PathOrPaths = str | Sequence[str]
    ReaderFunction = Callable[[PathOrPaths], list[LayerData]]

log = logging.getLogger(__name__)

# Bio-Formats suffixes have no leading dot, and include '' for extension-less
# formats, which would make `str.endswith` match every path.
SUFFIXES = tuple(f".{s}" for s in BioFile.list_supported_suffixes() if s)


def _max_readers() -> int:
    """Readers per file: $NAPARI_BIOFORMATS_READERS, or one per CPU up to 8.

    Each reader decodes on one core, but also costs memory and an open file.
    bffile only opens the extra ones when a read can use them.
    """
    if env := os.environ.get("NAPARI_BIOFORMATS_READERS"):
        try:
            if (n := int(env)) >= 1:
                return n
        except ValueError:
            pass
        log.warning("Ignoring NAPARI_BIOFORMATS_READERS=%r: not an integer >= 1", env)
    # process_cpu_count (Python 3.13+) counts only the CPUs this process may use
    return min(8, getattr(os, "process_cpu_count", os.cpu_count)() or 1)


def get_reader(path: PathOrPaths) -> ReaderFunction | None:
    """Napari reader plugin hook"""
    if isinstance(path, str):
        if path.lower().endswith(SUFFIXES):
            return _reader_function
    return None


def _reader_function(path: PathOrPaths) -> list[LayerData]:
    assert isinstance(path, str), "Should not have been called with multiple paths"

    bf = BioFile(path, max_readers=_max_readers()).open()
    if bf.series_count() == 1:
        indices = [0]
    else:
        # If there are more than one series,
        # pop up a selector dialog to choose which one(s) to load.
        from ._series_selector import get_series

        indices = get_series(bf)

    if not indices:
        return [(None,)]

    ome_meta = bf.ome_metadata
    layers = []
    for i in indices:
        series = bf[i]
        if series.resolution_count > 1:
            data: Any = [
                series.as_array(resolution=r) for r in range(series.resolution_count)
            ]
        else:
            data = series.as_array()

        # One entry per TCZYX axis. If there is a sample axis (TCZYXS), napari either
        # shows it as RGB, which takes no scale, or splits it into layers.
        axis_labels = list("tczyx")
        scale = [1.0] * 5
        units = ["pixel"] * 5
        try:
            pixels = ome_meta.images[i].pixels
            for ax, dim in enumerate("zyx", start=2):
                size = getattr(pixels, f"physical_size_{dim}", None)
                unit = getattr(pixels, f"physical_size_{dim}_unit", None)
                if size:
                    scale[ax] = size
                    # ome-types defaults the unit to µm even when size is unset,
                    # so only trust it when there is a size.
                    # "reference frame" is the one OME length unit pint rejects
                    if unit is not None and unit.value != "reference frame":
                        units[ax] = unit.value
        except (IndexError, AttributeError):
            pass

        axis = channel_axis(series)
        if axis == 1:  # napari splits C into layers, so they don't have it
            axis_labels.pop(1)
            scale.pop(1)
            units.pop(1)

        kwargs = {
            "rgb": is_rgb(series),
            "channel_axis": axis,
            "name": layer_name(bf, i),
            "colormap": channel_colormaps(bf, i),
            "axis_labels": axis_labels,
            "scale": scale,
            "units": units,
            "metadata": {"ome_types": ome_meta},
        }

        layers.append((data, kwargs, "image"))
    return layers
