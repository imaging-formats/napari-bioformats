from __future__ import annotations

import pytest
from bffile import BioFile
from ome_types.model import Color

from napari_bioformats._channels import (
    channel_axis,
    channel_colormaps,
    is_rgb,
    series_channels,
)

# OME stores a color as a signed 32-bit RGBA integer
RED = Color("#ff0000").as_int32()
GREEN = Color("#00ff00").as_int32()
ORANGE_TRANSPARENT = Color("#ff550000").as_int32()
WHITE = Color("#ffffff").as_int32()
BLACK = Color("#000000").as_int32()


@pytest.mark.parametrize(
    ("params", "rgb", "axis"),
    [
        ("sizeC=3", False, 1),  # 3 channels
        ("sizeC=3&rgb=3", True, 1),
        ("sizeC=4&rgb=4", True, 1),
        ("sizeC=6&rgb=3", True, 1),  # 2 channels that are both RGB
        ("sizeC=2&rgb=2", False, 5),
        ("sizeC=5&rgb=5", False, 5),
        ("sizeC=4&rgb=2", False, 5),  # 2 channels with 2 samples each
    ],
)
def test_rgb_and_channel_axis(fake_file, params, rgb, axis):
    with BioFile(fake_file(params)) as bf:
        assert is_rgb(bf[0]) == rgb
        assert channel_axis(bf[0]) == axis
        # there is no metadata for each sample
        assert bool(series_channels(bf, 0)) == (axis == 1)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        (f"sizeC=2&color_0={RED}&color_1={GREEN}", ["#ff0000", "#00ff00"]),
        (f"color_0={ORANGE_TRANSPARENT}", ["#ff5500"]),  # alpha is ignored
        (f"color_0={WHITE}", ["#ffffff"]),  # white is only a default if unset
        ("sizeC=2", None),
        (f"sizeC=2&color_0={RED}", None),  # only some channels have a color
        (f"sizeC=2&color_0={RED}&color_1={BLACK}", None),
        (f"sizeC=3&rgb=3&color_0={RED}", None),
    ],
)
def test_channel_colormaps(fake_file, params, expected):
    with BioFile(fake_file(params)) as bf:
        assert channel_colormaps(bf, 0) == expected


def test_metadata_does_not_match_data(fake_file):
    path = fake_file(f"sizeC=2&color_0={RED}&color_1={GREEN}")
    with BioFile(path) as bf:
        assert len(series_channels(bf, 0)) == 2

        bf.ome_metadata.images[0].pixels.channels.pop()
        assert series_channels(bf, 0) == []
        assert channel_colormaps(bf, 0) is None

        bf.ome_metadata.images.clear()
        assert series_channels(bf, 0) == []
        assert channel_colormaps(bf, 0) is None
