from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest.mock import Mock

import numpy as np
import pytest
from bffile import BioFile, Series
from napari.components import ViewerModel
from napari.layers import Image
from napari.utils.colormaps import ensure_colormap
from ome_types.model import Color

from napari_bioformats import _plugin, _series_selector
from napari_bioformats._plugin import get_reader

if TYPE_CHECKING:
    from napari.components import LayerList
    from napari.types import FullLayerData, LayerData


def read(path: str) -> list[LayerData]:
    reader = get_reader(path)
    assert reader is not None
    return reader(path)


def read_into_viewer(path: str) -> LayerList:
    viewer = ViewerModel()
    for data, kwargs, _ in cast("list[FullLayerData]", read(path)):
        viewer.add_image(data, **kwargs)
    return viewer.layers


@pytest.mark.parametrize(
    ("path", "supported"),
    [
        ("a.ome.tif", True),
        ("A.TIF", True),
        ("a.xyz", False),
        ("a_tif", False),  # suffix without the dot
        (["a.tif", "b.tif"], False),
    ],
)
def test_get_reader(path, supported):
    assert (get_reader(path) is not None) == supported


@pytest.mark.parametrize(
    ("params", "scale", "units"),
    [
        (
            "physicalSizeX=0.25&physicalSizeY=0.5&physicalSizeZ=2",
            (1, 2, 0.5, 0.25),
            ("pixel", "micrometer", "micrometer", "micrometer"),
        ),
        (
            "physicalSizeX=5nm&physicalSizeY=5nm&physicalSizeZ=20nm",
            (1, 20, 5, 5),
            ("pixel", "nanometer", "nanometer", "nanometer"),
        ),
        (
            "physicalSizeX=0.25&physicalSizeY=0.5",  # e.g. a 2D image
            (1, 1, 0.5, 0.25),
            ("pixel", "pixel", "micrometer", "micrometer"),
        ),
        ("", (1, 1, 1, 1), ("pixel",) * 4),
    ],
)
def test_scale_and_units(fake_file, params, scale, units):
    layers = read_into_viewer(fake_file(f"sizeZ=3&sizeC=2&{params}"))

    assert len(layers) == 2  # one per channel
    for layer in layers:
        assert layer.data.shape == (1, 3, 8, 16)
        assert layer.axis_labels == ("t", "z", "y", "x")
        assert tuple(layer.scale) == pytest.approx(scale)
        assert tuple(str(u) for u in layer.units) == units


RED = Color("#ff0000").as_int32()
ORANGE = Color("#ff5500").as_int32()


@pytest.mark.parametrize(
    ("params", "colormaps"),
    [
        (f"color_0={RED}&color_1={ORANGE}", ["red", "#ff5500"]),
        ("", ["magenta", "green"]),  # napari's defaults
    ],
)
def test_colormaps(fake_file, params, colormaps):
    layers = read_into_viewer(fake_file(f"sizeC=2&{params}"))

    for layer, expected in zip(layers, colormaps, strict=True):
        assert isinstance(layer, Image)
        expected = ensure_colormap(expected)
        np.testing.assert_allclose(layer.colormap.colors, expected.colors)


def test_multiresolution_rgb(fake_file):
    (layer,) = read_into_viewer(fake_file("resolutions=2&sizeC=3&rgb=3"))

    assert isinstance(layer, Image)
    assert layer.rgb
    assert layer.multiscale
    assert [level.shape for level in layer.data] == [(1, 1, 8, 16, 3), (1, 1, 4, 8, 3)]


@pytest.mark.parametrize("samples", [2, 5])
def test_samples_that_are_not_rgb_are_split_into_layers(fake_file, samples):
    """e.g. a TIFF with 2 channels in one page, or a grayscale PNG with alpha."""
    path = fake_file(f"sizeC={samples}&rgb={samples}&sizeZ=3&physicalSizeX=0.5")
    with BioFile(path) as bf:
        assert bf[0].shape == (1, 1, 3, 8, 16, samples)
        expected = np.asarray(bf[0].as_array())

    layers = read_into_viewer(path)

    assert len(layers) == samples
    for i, layer in enumerate(layers):
        assert isinstance(layer, Image)
        assert not layer.rgb
        assert layer.axis_labels == ("t", "c", "z", "y", "x")
        assert tuple(layer.scale) == (1, 1, 1, 1, 0.5)
        np.testing.assert_array_equal(layer.data, expected[..., i])


def test_one_sample_reported_as_rgb(fake_file, monkeypatch):
    """Bio-Formats does this for the "macro mask image" of some NDPI files."""
    monkeypatch.setattr(Series, "is_rgb", True)

    (layer,) = read_into_viewer(fake_file())

    assert isinstance(layer, Image)
    assert not layer.rgb
    assert layer.data.shape == (1, 1, 8, 16)


def test_single_series_does_not_prompt(fake_file, monkeypatch):
    monkeypatch.setattr(
        _series_selector, "get_series", lambda bf: pytest.fail("should not prompt")
    )
    path = fake_file()

    (layer,) = read_into_viewer(path)

    assert layer.name == f"{Path(path).stem} - test"
    assert len(layer.metadata["ome_types"].images) == 1


def test_only_selected_series_are_read(fake_file, monkeypatch):
    monkeypatch.setattr(_series_selector, "get_series", lambda bf: [0, 2])

    layers = read_into_viewer(fake_file("series=3"))

    assert [layer.name[-10:] for layer in layers] == ["(Series 0)", "(Series 2)"]
    # the first pixels of a fake image hold its series index
    assert [np.asarray(layer.data).flat[0] for layer in layers] == [0, 2]


def test_cancelled_selection_adds_no_layers(fake_file, monkeypatch):
    monkeypatch.setattr(_series_selector, "get_series", lambda bf: [])

    assert read(fake_file("series=2")) == [(None,)]  # napari's "nothing to add"


@pytest.mark.parametrize(
    ("env", "cpus", "expected"),
    [
        ("", 2, 2),  # one per CPU
        ("", 64, 8),  # up to 8
        ("", None, 1),  # unknown CPU count
        ("1", 64, 1),
        ("12", 2, 12),
    ],
)
def test_max_readers(monkeypatch, env, cpus, expected):
    monkeypatch.setenv("NAPARI_BIOFORMATS_READERS", env)
    monkeypatch.setattr(os, "process_cpu_count", lambda: cpus, raising=False)
    assert _plugin._max_readers() == expected


@pytest.mark.parametrize("env", ["many", "0"])
def test_invalid_max_readers_is_ignored_with_a_warning(monkeypatch, caplog, env):
    monkeypatch.setenv("NAPARI_BIOFORMATS_READERS", env)
    monkeypatch.setattr(os, "process_cpu_count", lambda: 4, raising=False)
    assert _plugin._max_readers() == 4
    assert "NAPARI_BIOFORMATS_READERS" in caplog.text


def test_pixels_are_the_same_with_several_readers(fake_file, monkeypatch):
    path = fake_file("sizeZ=12")
    biofile = Mock(wraps=BioFile)
    monkeypatch.setattr(_plugin, "BioFile", biofile)

    def read_pixels(max_readers: int) -> np.ndarray:
        monkeypatch.setenv("NAPARI_BIOFORMATS_READERS", str(max_readers))
        data = read(path)[0][0]
        assert biofile.call_args.kwargs["max_readers"] == max_readers
        return np.asarray(data)

    np.testing.assert_array_equal(read_pixels(1), read_pixels(3))
