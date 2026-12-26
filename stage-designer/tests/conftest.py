# -*- coding: utf-8 -*-

##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008 OpenLP Developers                                   #
# ---------------------------------------------------------------------- #
# This program is free software: you can redistribute it and/or modify   #
# it under the terms of the GNU General Public License as published by   #
# the Free Software Foundation, either version 3 of the License, or      #
# (at your option) any later version.                                    #
#                                                                        #
# This program is distributed in the hope that it will be useful,        #
# but WITHOUT ANY WARRANTY; without even the implied warranty of         #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          #
# GNU General Public License for more details.                           #
#                                                                        #
# You should have received a copy of the GNU General Public License      #
# along with this program.  If not, see <https://www.gnu.org/licenses/>. #
##########################################################################
"""
Test fixtures for the Stage Designer plugin.

The tests run against OpenLP's own code: the OpenLP 3.1.x checkout in ``.openlp`` at the root, or the one named by the
``OPENLP_SRC`` environment variable. The fixtures below are trimmed copies of the ones in OpenLP's
``tests/conftest.py``.
"""
import gc
import os
import sys
from pathlib import Path
from tempfile import mkstemp

import pytest

if sys.platform == 'win32':
    # Qt's web engine does not work on the platform without a screen. The tests do not show their windows
    os.environ['QT_QPA_PLATFORM'] = 'windows'

REPO = Path(__file__).resolve().parents[2]
openlp_src = Path(os.environ.get('OPENLP_SRC', REPO / '.openlp'))
if not (openlp_src / 'openlp' / '__init__.py').is_file():
    raise pytest.UsageError(f'OpenLP source not found at {openlp_src}. See "Development" in README.md.')
# Appended, not prepended, so the checkout's own top-level packages cannot shadow this repository's.
sys.path.append(str(openlp_src))

from PyQt5 import QtCore, QtWidgets  # noqa: E402

from openlp.core.app import OpenLP  # noqa: E402
from openlp.core.common.registry import Registry  # noqa: E402
from openlp.core.common.settings import Settings  # noqa: E402
from openlp.core.display.screens import ScreenList  # noqa: E402
from openlp.core.state import State  # noqa: E402


@pytest.fixture
def qapp(qtbot):
    """An OpenLP application instance (pytest-qt's qtbot makes sure a QApplication exists)."""
    app = OpenLP()
    yield app
    del app


@pytest.fixture
def registry():
    """A fresh Registry."""
    yield Registry.create()
    Registry._instances = {}


@pytest.fixture
def settings(qapp, registry):
    """A real Settings instance backed by a temporary ini file."""
    fd, ini_file = mkstemp('.ini')
    Settings.set_filename(ini_file)
    Settings().setDefaultFormat(QtCore.QSettings.Format.IniFormat)
    sets = Settings()
    sets.init_default_shortcuts()
    sets.setValue('themes/global theme', 'my_theme')
    registry.register('settings', sets)
    registry.register('settings_thread', sets)
    registry.register('application', qapp)
    qapp.settings = sets
    # Themes take their size from the screen
    ScreenList.create(QtWidgets.QApplication.instance())
    yield sets
    ScreenList._instances = {}
    del sets
    registry.remove('settings')
    registry.remove('settings_thread')
    os.close(fd)
    os.unlink(Settings().fileName())


@pytest.fixture
def state():
    """A fresh State."""
    yield State().load_settings()
    State._instances = {}


@pytest.fixture
def store(settings, tmp_path):
    """A folder for stages."""
    from stagedesigner.lib.store import StageStore
    (tmp_path / 'stages').mkdir()
    return StageStore(tmp_path / 'stages')


@pytest.fixture
def hand_made(store):
    """A stage made by hand, in the way of those people have, with the line endings of Windows."""
    folder = store.folder / 'by-hand'
    folder.mkdir()
    (folder / 'stage.html').write_bytes(
        b'<!DOCTYPE html>\r\n<html><head><link rel="stylesheet" href="look.css"></head>\r\n<body><div class="box">'
        b'<p id="text"></p></div><script src="code.js"></script></body></html>\r\n')
    (folder / 'look.css').write_bytes(b'.box {\r\n\tdisplay: flex;\r\n\tjustify-content: end;\r\n\theight: 100vh;\r\n'
                                      b'\tflex-direction: column;\r\n}\r\nbody { margin: 0; }\r\n')
    (folder / 'code.js').write_bytes(
        b"const ws = new WebSocket('ws://' + location.hostname + ':4317');\r\n"
        b"ws.onmessage = (e) => {\r\n\tconst reader = new FileReader();\r\n\treader.onload = () => {\r\n"
        b"\t\tconst state = JSON.parse(reader.result).results;\r\n"
        b"\t\tfetch('/api/v2/controller/live-items').then(r => r.json()).then(item => {\r\n"
        b"\t\t\tconst on = item.name === 'bibles' && !state.blank;\r\n"
        b"\t\t\tdocument.getElementById('text').textContent = on ? item.slides.find(s => s.selected).text : '';\r\n"
        b"\t\t});\r\n\t};\r\n\treader.readAsText(e.data);\r\n};\r\n")
    return store.get('by-hand')


@pytest.fixture(autouse=True)
def delete_windows():
    """Delete the windows of a test for real, as web pages that are left make Python crash when it ends."""
    yield
    app = QtWidgets.QApplication.instance()
    if app:
        for widget in app.topLevelWidgets():
            widget.deleteLater()
        gc.collect()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()
