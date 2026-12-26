import os

import pytest

from ritual.detect.library import ICON_DIR


def pytest_sessionstart(session):
    if os.environ.get("CI") and not (ICON_DIR / "manifest.json").exists():
        pytest.exit("The icon library is missing, recognition would not be tested", returncode=1)
