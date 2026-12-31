from __future__ import annotations

import os
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def fake_file(tmp_path: Path) -> Callable[[str], str]:
    """Create a Bio-Formats "fake" file: an image generated from its filename.

    e.g. `fake_file("sizeZ=3&series=2")`
    """

    def _make(params: str = "") -> str:
        path = tmp_path / f"test&sizeX=16&sizeY=8&{params}.fake"
        path.touch()
        return str(path)

    return _make
