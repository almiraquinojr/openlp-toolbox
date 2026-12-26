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
"""
import pytest
from openlp_fixtures import *  # noqa: F401, F403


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
