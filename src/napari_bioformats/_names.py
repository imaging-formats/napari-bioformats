"""Names for series and layers."""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bffile import BioFile


def file_stem(path: str) -> str:
    """Return the file name without its extension, treating .ome.tif as one."""
    return re.sub(r"(\.ome)?\.[^.]+$", "", Path(path).name, flags=re.IGNORECASE)


def series_name(bf: BioFile, series: int) -> str:
    """Return a series' own name from the OME metadata, without the file name.

    Empty if it has none.
    """
    try:
        name = bf.ome_metadata.images[series].name or ""
    except IndexError:
        return ""
    name = name.strip()
    fname = Path(bf.filename).name
    # Bio-Formats' names for unnamed images: "a.tif", "a.tif #1", "a.nd2 (series 1)"
    default = rf"{re.escape(fname)}( #\d+| \(series \d+\))?"
    if name == file_stem(fname) or re.fullmatch(default, name):
        return ""
    # ND2 files put the file name before the real name: "a.nd2 A1"
    return name.removeprefix(f"{fname} ").strip()


def layer_name(bf: BioFile, series: int) -> str | list[str]:
    """Return a layer name for each channel of a series.

    Or a single name if the channels in the metadata don't match the data.
    """
    name = file_stem(bf.filename)
    if own_name := series_name(bf, series):
        name += f" - {own_name}"
    if len(bf) > 1:
        name += f" (Series {series})"

    try:
        channels = bf.ome_metadata.images[series].pixels.channels
    except IndexError:
        return name
    # napari needs exactly one name per channel, and numbers any duplicates
    if len(channels) != bf[series].shape[1]:
        return name
    return [f"{name} [{ch.name}]" if ch.name else name for ch in channels]
