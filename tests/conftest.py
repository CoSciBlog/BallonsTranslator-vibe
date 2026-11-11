from __future__ import annotations

import os
import shutil
from collections.abc import Iterator

import pytest

from ballontranslator.utils import shared


@pytest.fixture(scope='session', autouse=True)
def isolate_program_config_writes(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[None]:
    """Keep dialogs exercised by tests away from the user's real config.

    Several production dialogs intentionally save configuration when they
    finish. Tests also replace global module settings with small fixtures, so
    allowing those saves to reach ``config/config.json`` can discard genuine
    profiles and credentials.
    """

    original_path = shared.CONFIG_PATH
    isolated_dir = tmp_path_factory.mktemp('program-config')
    isolated_path = os.fspath(isolated_dir / 'config.json')
    if os.path.isfile(original_path):
        shutil.copy2(original_path, isolated_path)
    shared.CONFIG_PATH = isolated_path
    try:
        yield
    finally:
        shared.CONFIG_PATH = original_path
