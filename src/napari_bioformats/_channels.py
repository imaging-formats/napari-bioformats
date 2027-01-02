"""Channels of a series: where they are in the data, and their metadata."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bffile import BioFile, Series
    from ome_types.model import Channel


def is_rgb(series: Series) -> bool:
    """Return whether napari can show a series as RGB(A).

    This needs 3 or 4 samples per pixel, which bffile puts on a sixth axis.
    `series.is_rgb` can also be True for other numbers of samples.
    """
    return series.shape[5:] in ((3,), (4,))


def channel_axis(series: Series) -> int:
    """Return the axis of the data to split into layers.

    This is C in (T, C, Z, Y, X), or in (T, C, Z, Y, X, S) if S is RGB(A). Otherwise
    the samples are the channels, e.g. in a TIFF with 2 channels in one page, so it
    is S.
    """
    has_samples = len(series.shape) == 6
    return 5 if has_samples and not is_rgb(series) else 1


def series_channels(bf: BioFile, series: int) -> list[Channel]:
    """Return the OME metadata for each channel of a series.

    Empty if the channels in the metadata don't match the data, or if the samples are
    the channels, as there is no metadata for each sample.
    """
    if channel_axis(bf[series]) != 1:
        return []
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
    if not channels or is_rgb(bf[series]):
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
