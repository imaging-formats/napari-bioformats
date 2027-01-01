from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from bffile import BioFile, Series
from qtpy.QtCore import QEvent, QEventLoop, QTimer
from qtpy.QtGui import QImage
from qtpy.QtWidgets import (
    QApplication,
    QCheckBox,
    QLabel,
    QMainWindow,
    QPushButton,
)

from napari_bioformats import _series_selector as ss


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def three_series(fake_file):
    with BioFile(fake_file("series=3")) as bf:
        yield bf


@pytest.mark.parametrize(
    ("params", "subtitle"),
    [
        ("sizeT=5&sizeC=3&sizeZ=7", f"8{ss._TIMES}16, T=5, C=3, Z=7"),
        ("sizeC=3&rgb=3", f"8{ss._TIMES}16, RGB"),
    ],
)
def test_format_series_info(fake_file, params, subtitle):
    with BioFile(fake_file(params)) as bf:
        assert ss._format_series_info(bf[0], "img") == ("Series 0: img", subtitle)


@pytest.mark.parametrize(
    ("img", "expected"),
    [
        (np.array([10, 20], np.uint8), [10, 20]),  # left alone
        (np.array([1000, 1100], np.uint16), [0, 255]),  # stretched
        (np.array([7, 7], np.uint16), [0, 0]),  # constant: no division by zero
    ],
)
def test_to_uint8(img, expected):
    out = ss._to_uint8(img)
    assert out.dtype == np.uint8
    assert out.tolist() == expected


@pytest.mark.parametrize(
    ("shape", "fmt"),
    [
        ((6, 4), QImage.Format.Format_Grayscale8),
        ((6, 4, 3), QImage.Format.Format_RGB888),
        ((6, 4, 4), QImage.Format.Format_RGBA8888),
    ],
)
def test_ndarray_to_qimage(shape, fmt):
    qimg = ss._ndarray_to_qimage(np.zeros(shape, dtype=np.uint8))
    assert (qimg.height(), qimg.width()) == shape[:2]
    assert qimg.format() == fmt


def test_dialog_names(qapp, three_series):
    path = Path(three_series.filename)
    three_series.ome_metadata.images[1].name = None

    dialog = ss.SeriesOptionsDialog(three_series)
    labels = [label.text() for label in dialog.findChildren(QLabel)]
    dialog.reject()

    assert path.name in dialog.windowTitle()
    assert [text for text in labels if text.startswith("Series")] == [
        "Series 0: test",
        f"Series 1: {path.stem}",  # no image name
        "Series 2: test 3",
    ]


def test_dialog_thumbnails(qapp, three_series, monkeypatch):
    """Thumbnails are filled in, and one that fails doesn't stop the rest."""
    get_thumbnail = Series.get_thumbnail

    def flaky_thumbnail(self):
        if self.index == 1:
            raise RuntimeError("no thumbnail")
        return get_thumbnail(self)

    monkeypatch.setattr(Series, "get_thumbnail", flaky_thumbnail)
    dialog = ss.SeriesOptionsDialog(three_series)

    loop = QEventLoop()
    dialog._thread.finished.connect(loop.quit)
    QTimer.singleShot(5000, loop.quit)  # don't hang if the thread never finishes
    loop.exec()

    thumbs = [not row._thumb_label.pixmap().isNull() for row in dialog._rows]
    finished = dialog._thread.isFinished()
    dialog.reject()
    assert finished
    assert thumbs == [True, False, True]


@pytest.mark.parametrize(
    ("buttons", "expected"),
    [
        (["OK"], [1]),
        (["Cancel"], []),
        (["Select All", "OK"], [0, 1, 2]),
        (["Deselect All", "OK"], []),
    ],
)
def test_get_series(qapp, three_series, monkeypatch, buttons, expected):
    def tick_second_series_then_click(dialog):
        dialog.findChildren(QCheckBox)[1].click()
        by_text = {b.text(): b for b in dialog.findChildren(QPushButton)}
        for text in buttons:
            by_text[text].click()
        # the caller uses the (non-thread-safe) BioFile as soon as this returns
        assert not dialog._thread.isRunning()
        return dialog.result()

    monkeypatch.setattr(ss.SeriesOptionsDialog, "exec", tick_second_series_then_click)

    assert ss.get_series(three_series) == expected


def test_get_series_deletes_the_dialog(qapp, three_series, monkeypatch):
    """The main window would otherwise keep it, and its open file, until exit."""
    window = QMainWindow()
    parents = []

    def cancel(dialog):
        parents.append(dialog.parent())
        dialog.reject()
        return dialog.result()

    monkeypatch.setattr(ss.SeriesOptionsDialog, "exec", cancel)
    ss.get_series(three_series)
    # deleteLater() waits for the event loop, which isn't running here
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)

    assert parents == [window]
    assert not window.findChildren(ss.SeriesOptionsDialog)


def test_get_series_without_qapp(three_series, monkeypatch):
    monkeypatch.setattr(QApplication, "instance", lambda: None)
    assert ss.get_series(three_series) == [0]
