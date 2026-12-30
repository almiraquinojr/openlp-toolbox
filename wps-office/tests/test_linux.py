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
Tests for controlling WPS on Linux, without WPS: finding it, and passing on what the plugin asks.
"""
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from wpsoffice.lib import wpsclient, wpsserver
from wpsoffice.lib.wpsserver import API, WpsError

# A stand-in for wpsserver.py. It repeats what it is asked, except for some names.
SERVER = '''
import json, sys, time
print(json.dumps({"object": 0, "type": "Application"}), flush=True)
for line in sys.stdin:
    released, number, name, action, arguments = json.loads(line)
    if name == "Presentations":
        answer = {"object": 1, "type": "Presentations"}
    elif name == "Item":
        answer = {"object": 1 + arguments[0], "type": "Presentation"}
    elif name == "Count":
        answer = {"value": 2}
    elif name == "Close":
        answer = {"error": "Presentation.Close: 0x80000008"}
    elif name == "Quit":
        sys.exit()
    elif name == "Version":
        time.sleep(60)
    else:
        answer = {"value": [released, number, name, action, arguments]}
    print(json.dumps(answer), flush=True)
'''


@pytest.fixture
def config(tmp_path, monkeypatch):
    """The settings of WPS, in a home folder of their own."""
    monkeypatch.setattr(Path, 'home', lambda: tmp_path)
    file = tmp_path / wpsclient.CONFIG
    file.parent.mkdir(parents=True)
    return file


@pytest.fixture
def application(tmp_path, monkeypatch):
    """WPS, played by the stand-in."""
    if not sys.platform.startswith('linux'):
        pytest.skip('Only Linux has this')
    server = tmp_path / 'wpsserver.py'
    server.write_text(SERVER)
    monkeypatch.setattr(wpsclient, '__file__', str(tmp_path / 'wpsclient.py'))
    connection = wpsclient.Connection('/wps')
    yield connection.application
    connection.close()


def test_wps_is_found(tmp_path, monkeypatch):
    # GIVEN: A folder with the files of WPS that are needed
    monkeypatch.setenv('WPS_OFFICE_FOLDER', str(tmp_path))
    for name in (wpsserver.LIBRARY, 'wpp'):
        (tmp_path / name).touch()

    # WHEN: WPS is looked for
    # THEN: It is that folder
    assert wpsclient.find_wps() == str(tmp_path)


def test_wps_without_its_library_is_not_found(tmp_path, monkeypatch):
    # GIVEN: Only a folder with the program
    monkeypatch.setattr(wpsclient, 'FOLDERS', (str(tmp_path),))
    monkeypatch.delenv('WPS_OFFICE_FOLDER', raising=False)
    (tmp_path / 'wpp').touch()

    # WHEN: WPS is looked for
    # THEN: It is not there, as it cannot be controlled
    assert wpsclient.find_wps() is None


@pytest.mark.parametrize('content, obstacle', [
    (None, 'license'),
    ('[6.0]\n', 'license'),
    ('[6.0]\ncommon\\AcceptedEULA=true\n', 'multi-component'),
    ('[6.0]\ncommon\\AcceptedEULA=true\nwpsoffice\\Application%20Settings\\AppComponentMode=prome_fushion\n',
     'multi-component'),
    ('[6.0]\nwpsoffice\\Application%20Settings\\AppComponentMode=prome_independ\ncommon\\AcceptedEULA=true\n', None),
    ('not settings', 'license')])
def test_wps_that_would_not_answer(config, content, obstacle):
    # GIVEN: The settings of WPS
    if content is not None:
        config.write_text(content)

    # WHEN: The plugin looks whether something is in the way
    found = wpsclient.get_obstacle()

    # THEN: It says what
    assert found is None if obstacle is None else obstacle in found


def test_objects_work_like_those_of_windows(application):
    # GIVEN: WPS with two presentations
    # WHEN: They are asked for one by one, and by number
    numbers = [presentation._number for presentation in application.Presentations]
    second = application.Presentations(2)

    # THEN: They are the same ones
    assert numbers == [2, 3]
    assert second._number == 3


def test_what_is_no_longer_used_is_given_back(application):
    # GIVEN: An object that is no longer used
    presentation = application.Presentations(1)
    del presentation

    # WHEN: Something else is asked
    released, *request = application.Name

    # THEN: WPS is told, once
    assert released == [1, 2]
    assert request == [0, 'Name', 'get', []]
    assert application.Name[0] == []


def test_error_of_wps(application):
    # GIVEN: A presentation that WPS cannot close
    presentation = application.Presentations(1)

    # WHEN: It is closed
    # THEN: There is an error with the reason
    with pytest.raises(WpsError, match='0x80000008'):
        presentation.Close()


def test_unknown_names_are_errors(application):
    # GIVEN: WPS
    # WHEN: Something is asked or set that it does not have
    # THEN: Those are the errors of an object without it
    with pytest.raises(AttributeError):
        application.NoSuchThing
    with pytest.raises(AttributeError):
        application.Name = 'another'


def test_wps_that_ends(application):
    # GIVEN: WPS that has ended
    with pytest.raises(WpsError):
        application.Quit()

    # WHEN: It is asked something again
    # THEN: That is an error too
    with pytest.raises(WpsError, match='closed'):
        application.Name


def test_wps_that_does_not_answer(application, monkeypatch):
    # GIVEN: A short time to answer in
    monkeypatch.setattr(wpsclient, 'TIME_LIMIT', .2)

    # WHEN: WPS does not
    # THEN: OpenLP does not wait any longer
    with pytest.raises(WpsError, match='does not answer'):
        application.Version


def test_wps_is_not_left_behind_after_a_crash(application):
    # GIVEN: A process that plays WPS, and the program that controls it
    connection = application._connection
    wps = subprocess.Popen(['sleep', '60'])
    connection.wps_process = wps.pid

    # WHEN: The program crashes, and OpenLP notices
    connection.process.kill()
    with pytest.raises(WpsError):
        application.Name

    # THEN: WPS is ended too
    assert wps.wait(5) != 0


def test_wps_is_left_to_quit_by_itself(application):
    # GIVEN: A process that plays WPS, and the program that controls it
    connection = application._connection
    wps = subprocess.Popen(['sleep', '60'])
    connection.wps_process = wps.pid

    # WHEN: The connection is closed as usual
    connection.close()

    # THEN: WPS is not ended by force, as the program has told it to quit
    assert wps.poll() is None
    wps.kill()
    wps.wait()


@pytest.mark.skipif(not sys.platform.startswith('linux'), reason='Only Linux has this')
def test_wps_that_does_not_quit_is_ended():
    """It ignores being told to during a show."""
    # GIVEN: A process that plays WPS, and goes on
    wps = subprocess.Popen(['sleep', '60'])

    # WHEN: It gets a moment to quit
    wpsserver.end_process(wps.pid, seconds=.1)

    # THEN: It is ended
    assert wps.wait(5) != 0


@pytest.fixture
def server():
    """The side of WPS, without its library."""
    wps = wpsserver.Wps.__new__(wpsserver.Wps)
    wps.objects = {number: (f'address {number}', name) for number, name in enumerate(API)}
    wps._invoke = MagicMock()
    return wps


def number_of(name):
    return list(API).index(name)


def test_request_is_passed_on(server):
    # GIVEN: A show
    number = number_of('SlideShowView')

    # WHEN: Its state is read and set, and it goes to a slide without saying how
    server.handle(number, 'State', 'get', [])
    server.handle(number, 'State', 'set', [3])
    server.handle(number, 'GotoSlide', 'call', [4])

    # THEN: The right functions are called, and the slide starts from its beginning
    address = f'address {number}'
    assert [call.args[1:] for call in server._invoke.call_args_list] == [
        (address, 13, 'int', []), (address, 14, None, [('int', 3)]),
        (address, 31, None, [('int', 4), ('int', True)])]


def test_call_without_enough_arguments(server):
    """It would end the program that controls WPS."""
    # GIVEN: The presentations
    # WHEN: One is opened without saying how
    # THEN: That is an error, and WPS is not called
    with pytest.raises(WpsError, match='4 arguments'):
        server.handle(number_of('Presentations'), 'Open', 'call', ['file'])
    server._invoke.assert_not_called()


def test_only_objects_that_are_counted_are_released(server, monkeypatch):
    """WPS's library would crash later on."""
    # GIVEN: The application and a presentation
    released = MagicMock()
    monkeypatch.setattr(wpsserver, 'call_method', released)
    application, presentation = number_of('Application'), number_of('Presentation')

    # WHEN: Neither is used any more
    server.release([application, presentation])

    # THEN: Only the presentation is released in WPS, and both are forgotten
    released.assert_called_once_with(f'address {presentation}', 2)
    assert not {application, presentation} & set(server.objects)


def test_types_in_the_table_exist():
    # GIVEN: What the functions in the table give
    results = [entry[1] for members in API.values() for group in members.values() for entry in group.values()]

    # WHEN: The simple types are left out
    others = {result for result in results if result not in (None, 'text', *wpsserver.SIMPLE_TYPES)}

    # THEN: The others are in the table too
    assert others <= set(API)
