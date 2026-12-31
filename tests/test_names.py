from __future__ import annotations

from pathlib import Path

import pytest
from bffile import BioFile

from napari_bioformats._names import file_stem, layer_name, series_name


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("dir/a.tif", "a"),
        ("a.ome.tif", "a"),
        ("a.OME.TIFF", "a"),
        ("a.b.tif", "a.b"),
    ],
)
def test_file_stem(path, expected):
    assert file_stem(path) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Well A01, Field 1", "Well A01, Field 1"),
        ("#1", "#1"),
        ("{file} A1", "A1"),
        (" {file}  A1 ", "A1"),
        ("{file}x A1", "{file}x A1"),  # only looks like the file name
        (None, ""),
        (" ", ""),
        ("{file}", ""),
        ("{stem}", ""),
        ("{file} #1", ""),
        ("{file} (series 1)", ""),
    ],
)
def test_series_name(fake_file, name, expected):
    path = Path(fake_file())
    parts = {"file": path.name, "stem": path.stem}
    with BioFile(path) as bf:
        bf.ome_metadata.images[0].name = name and name.format(**parts)
        assert series_name(bf, 0) == expected.format(**parts)


def test_layer_name(fake_file):
    path = Path(fake_file("series=2"))
    with BioFile(path) as bf:
        bf.ome_metadata.images[1].name = None
        assert layer_name(bf, 0) == [f"{path.stem} - test (Series 0)"]
        assert layer_name(bf, 1) == [f"{path.stem} (Series 1)"]


def test_layer_name_channels(fake_file):
    path = Path(fake_file("sizeC=2"))
    name = f"{path.stem} - test"
    with BioFile(path) as bf:
        channels = bf.ome_metadata.images[0].pixels.channels
        channels[0].name = "DAPI"
        assert layer_name(bf, 0) == [f"{name} [DAPI]", name]

        channels.pop()  # fewer than in the data
        assert layer_name(bf, 0) == name
