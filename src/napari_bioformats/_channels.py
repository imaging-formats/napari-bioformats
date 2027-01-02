"""Channel metadata for a series."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bffile import BioFile
    from ome_types.model import Channel


def series_channels(bf: BioFile, series: int) -> list[Channel]:
    """Return the OME metadata for each channel of a series.

    Empty if the channels in the metadata don't match the data.
    """
    try:
        channels = bf.ome_metadata.images[series].pixels.channels
    except IndexError:
        return []
    return channels if len(channels) == bf[series].shape[1] else []


def channel_colormaps(bf: BioFile, series: int) -> list[str] | None:
    """Return the color stored in the file for each channel, as "#rrggbb".

    napari makes each one into a black-to-color colormap. None, for napari's
    default colormaps, if the series is RGB or any channel has no usable color:
    mixing stored and default colors could give two channels the same one.
    """
    channels = series_channels(bf, series)
    if not channels or bf[series].is_rgb:
        return None

    colormaps = []
    for channel in channels:
        # ome-types defaults a missing color to white, so check that it was set.
        if "color" not in channel.model_fields_set:
            return None
        # Drop alpha: some files set it to 0 for channels that are visible.
        color = channel.color.as_hex("long")[:7]
        # napari would make black an all-black or an inverted colormap.
        if color == "#000000":
            return None
        colormaps.append(color)
    return colormaps
