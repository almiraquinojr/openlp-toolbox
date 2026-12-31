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
Tests for finding, downloading and installing updates, with a stand-in for the web.
"""
import hashlib
import io
import json
import os
import sqlite3
import sys
import zipfile
from contextlib import closing
from unittest.mock import patch

import pytest
import requests

from toolboxupdates.lib import updates
from toolboxupdates.lib.updates import RELEASES_URL, UpdateError, Updater, is_newer, read_version


def plugin_code(version):
    return f"import logging\n\n__version__ = '{version}'\n"


def add_plugin(folder, name, version):
    (folder / name / 'lib').mkdir(parents=True)
    (folder / name / f'{name}plugin.py').write_text(plugin_code(version))
    (folder / name / 'lib' / 'old_module.py').write_text('# only in the old version')


def make_zip(files):
    content = io.BytesIO()
    with zipfile.ZipFile(content, 'w') as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return content.getvalue()


class Web:
    """The releases: pages by their path"""
    def __init__(self):
        self.pages = {}
        self.plugins = {}

    def release(self, name, version, **changes):
        content = make_zip({f'{name}/{name}plugin.py': plugin_code(version), f'{name}/lib/new_module.py': '# new'})
        self.pages[f'download/2026.12.24/{name}.zip'] = content
        self.plugins[name] = {'title': name.title(), 'version': version, 'openlp_from': '3.1.7',
                              'openlp_before': '3.2', 'sha256': hashlib.sha256(content).hexdigest(), **changes}
        self.pages['latest/download/plugins.json'] = json.dumps(
            {'release': '2026.12.24', 'plugins': self.plugins}).encode()

    def get(self, url, **_kwargs):
        assert url.startswith(RELEASES_URL + '/')
        response = requests.Response()
        page = self.pages.get(url[len(RELEASES_URL) + 1:])
        if isinstance(page, Exception):
            raise page
        response.status_code = 404 if page is None else 200
        response._content = page or b''
        return response


@pytest.fixture
def web():
    web = Web()
    with patch.object(updates.requests, 'get', side_effect=web.get):
        yield web


@pytest.fixture
def updater(tmp_path):
    add_plugin(tmp_path / 'contrib' / 'plugins', 'songsync', '0.4.0')
    add_plugin(tmp_path / 'contrib' / 'plugins', 'songselect', '0.1.0')
    return Updater(tmp_path / 'contrib', tmp_path / 'data', tmp_path / 'backups', '3.1.7')


def find(updater, name):
    return next(plugin for plugin in updater.check() if plugin.name == name)


def add_databases(updater):
    for folder, name in (('songs', 'songs.sqlite'), ('songsync', 'songsync.sqlite')):
        (updater.data_folder / folder).mkdir(parents=True)
        with closing(sqlite3.connect(updater.data_folder / folder / name)) as database:
            database.execute('CREATE TABLE kept (name TEXT)')
            database.execute('INSERT INTO kept VALUES (?)', [name])
            database.commit()


@pytest.mark.parametrize('version, other, expected', [
    ('0.4.1', '0.4.0', True), ('0.10.0', '0.9.0', True), ('1.0', '0.9.9', True), ('0.4.0', '0.4.0', False),
    ('0.3.9', '0.4.0', False), ('nonsense', '0.4.0', False), ('0.4.0', '', False)])
def test_is_newer(version, other, expected):
    # GIVEN: Two versions
    # WHEN: They are compared
    # THEN: Only a higher number is newer
    assert is_newer(version, other) is expected


def test_check(updater, web):
    # GIVEN: A release with an update, the same version of another plugin, and a plugin that is not installed, which an
    #        older release has no description for
    web.release('songsync', '0.4.1')
    web.release('songselect', '0.1.0')
    web.release('wpsoffice', '0.2.0')

    # WHEN: The updates are checked
    found = {plugin.name: (plugin.installed, plugin.latest, plugin.has_update, plugin.can_be_added)
             for plugin in updater.check()}

    # THEN: Only the first has an update, and only the last can be added
    assert found == {'songsync': ('0.4.0', '0.4.1', True, False), 'songselect': ('0.1.0', '0.1.0', False, False),
                     'wpsoffice': ('', '0.2.0', False, True)}


@pytest.mark.parametrize('changes, is_offered', [
    ({}, True), ({'platforms': [sys.platform]}, True), ({'platforms': ['another']}, False),
    ({'openlp_from': '3.1.8'}, False)])
def test_new_plugin_for_this_computer(updater, web, changes, is_offered):
    # GIVEN: A plugin that is not installed, for some systems and versions of OpenLP
    web.release('tweaks', '0.1.0', description='Small corrections', **changes)

    # WHEN: The updates are checked
    found = updater.check()

    # THEN: It is only offered when it works here
    assert [plugin.description for plugin in found] == (['Small corrections'] if is_offered else [])


def test_add_plugin(updater, web):
    # GIVEN: A plugin that is not installed, and songs to back up
    add_databases(updater)
    web.release('tweaks', '0.1.0')
    installed = updater.plugins_folder / 'tweaks'

    # WHEN: It is downloaded
    updater.download(find(updater, 'tweaks'))

    # THEN: It is ready, but OpenLP does not have it yet
    assert not installed.exists()
    assert find(updater, 'tweaks').is_ready and not find(updater, 'tweaks').can_be_added

    # WHEN: What is ready is installed
    # THEN: The plugin is there, after a backup, and there is nothing left to do
    assert updater.install_ready() == ['tweaks']
    assert read_version(installed) == '0.1.0'
    assert len(list(updater.backup_folder.iterdir())) == 1
    assert not updater.has_ready() and not find(updater, 'tweaks').can_be_added


def test_add_plugin_and_update(updater, web):
    # GIVEN: An update and a new plugin that are ready
    web.release('songsync', '0.4.1')
    web.release('tweaks', '0.1.0')
    for name in ('songsync', 'tweaks'):
        updater.download(find(updater, name))

    # WHEN: What is ready is installed
    # THEN: It is both of them
    assert updater.install_ready() == ['songsync', 'tweaks']


def test_add_plugin_over_leftovers(updater, web):
    # GIVEN: A new plugin that is ready, and a folder that is left of it from before
    web.release('tweaks', '0.1.0')
    updater.download(find(updater, 'tweaks'))
    (updater.plugins_folder / 'tweaks').mkdir()
    (updater.plugins_folder / 'tweaks' / 'notes.txt').write_text('mine')

    # WHEN: What is ready is installed
    # THEN: The plugin is there, and the old folder is kept elsewhere
    assert updater.install_ready() == ['tweaks']
    assert read_version(updater.plugins_folder / 'tweaks') == '0.1.0'
    assert (updater.previous_folder / 'tweaks' / 'notes.txt').is_file()


@pytest.mark.parametrize('version, expected', [('0.0.9', '0.1.0'), ('0.1.0', '0.1.0'), ('0.2.0', '0.2.0')])
def test_installer_added_plugin_first(updater, web, version, expected):
    # GIVEN: A new plugin that is ready, which an installer added after the download
    web.release('tweaks', '0.1.0')
    updater.download(find(updater, 'tweaks'))
    add_plugin(updater.plugins_folder, 'tweaks', version)

    # WHEN: What is ready is installed
    updater.install_ready()

    # THEN: The newest version is the one that stays
    assert read_version(updater.plugins_folder / 'tweaks') == expected
    assert not updater.has_ready()


@pytest.mark.parametrize('version, is_supported', [
    ('3.1.6', False), ('3.1.7', True), ('3.1.10', True), ('3.2.0', False)])
def test_openlp_version(updater, web, version, is_supported):
    # GIVEN: An OpenLP, and an update for 3.1.7 or a later 3.1.x
    updater.openlp_version = version
    web.release('songsync', '0.4.1')

    # WHEN: The updates are checked
    # THEN: The update is only for the versions that it supports
    assert find(updater, 'songsync').has_update is is_supported


def test_linked_checkout_is_left_alone(updater, web, tmp_path):
    # GIVEN: A plugin that is a link to a developer's checkout
    folder = updater.plugins_folder / 'songsync'
    os.replace(folder, tmp_path / 'songsync')
    try:
        folder.symlink_to(tmp_path / 'songsync', target_is_directory=True)
    except OSError:
        pytest.skip('Windows only lets developers and administrators make links')
    web.release('songsync', '0.4.1')

    # WHEN: The updates are checked
    # THEN: The plugin is left out
    assert updater.check() == []


@pytest.mark.parametrize('page', [
    None, requests.ConnectionError('offline'), b'<html>', b'[]', b'{"release": "../..", "plugins": {}}',
    b'{"release": "1", "plugins": {"../x": {}}}', b'{"release": "1", "plugins": {"songsync": {}}}'])
def test_check_fails(updater, web, page):
    # GIVEN: A page with the updates that cannot be read
    web.pages['latest/download/plugins.json'] = page

    # WHEN: The updates are checked
    # THEN: It fails with an error for the user
    with pytest.raises(UpdateError):
        updater.check()


def test_delivery(updater, web):
    """An update is only installed at the end, as a whole, with a backup and the previous version kept"""
    # GIVEN: An update, and songs to back up
    add_databases(updater)
    web.release('songsync', '0.4.1')
    installed = updater.plugins_folder / 'songsync'

    # WHEN: It is downloaded
    updater.download(find(updater, 'songsync'))

    # THEN: It is ready, but the installed version is still the old one
    assert read_version(installed) == '0.4.0'
    assert find(updater, 'songsync').is_ready and not find(updater, 'songsync').has_update

    # WHEN: What is ready is installed
    # THEN: The whole plugin is replaced, the others are not, and the old version and the songs are kept
    assert updater.install_ready() == ['songsync']
    assert read_version(installed) == '0.4.1'
    assert sorted(path.name for path in installed.rglob('*.py')) == ['new_module.py', 'songsyncplugin.py']
    assert read_version(updater.plugins_folder / 'songselect') == '0.1.0'
    assert read_version(updater.previous_folder / 'songsync') == '0.4.0'
    backup, = updater.backup_folder.iterdir()
    assert (backup / 'README.txt').is_file()
    for name in ('songs/songs.sqlite', 'songsync/songsync.sqlite'):
        with closing(sqlite3.connect(backup / name)) as database:
            assert database.execute('SELECT name FROM kept').fetchall() == [(name.split('/')[1],)]
    assert not updater.has_ready() and updater.install_ready() == []


def test_updates_twice(updater, web):
    # GIVEN: A plugin that was updated once
    # WHEN: It is updated again
    for version in ('0.4.1', '0.4.2'):
        web.release('songsync', version)
        updater.download(find(updater, 'songsync'))
        assert updater.install_ready() == ['songsync']

    # THEN: The version before the last one is the one that is kept
    assert read_version(updater.previous_folder / 'songsync') == '0.4.1'


def test_newer_release_replaces_one_that_is_ready(updater, web):
    # GIVEN: An update that is ready, and then a newer one
    for version in ('0.4.1', '0.4.2'):
        web.release('songsync', version)
        updater.download(find(updater, 'songsync'))

    # WHEN: What is ready is installed
    updater.install_ready()

    # THEN: It is the newer one
    assert read_version(updater.plugins_folder / 'songsync') == '0.4.2'


def test_damaged_download(updater, web):
    # GIVEN: A download that is not what the release says it is
    web.release('songsync', '0.4.1', sha256='0' * 64)

    # WHEN: It is downloaded
    # THEN: It fails, and nothing is ready to be installed
    with pytest.raises(UpdateError):
        updater.download(find(updater, 'songsync'))
    assert not updater.has_ready()


@pytest.mark.parametrize('content', [
    b'not a zip', make_zip({'songsync/songsyncplugin.py': plugin_code('0.3.0')}), make_zip({'other/x.py': ''})])
def test_wrong_download(updater, web, content):
    # GIVEN: A download that is not the plugin, although it is what the release says it is
    web.release('songsync', '0.4.1', sha256=hashlib.sha256(content).hexdigest())
    web.pages['download/2026.12.24/songsync.zip'] = content

    # WHEN: It is downloaded
    # THEN: It fails, and nothing is ready to be installed
    with pytest.raises(UpdateError):
        updater.download(find(updater, 'songsync'))
    assert not updater.has_ready()


def test_download_stays_in_its_folder(updater, web, tmp_path):
    # GIVEN: A download with a file for a folder outside its own
    content = make_zip({'songsync/songsyncplugin.py': plugin_code('0.4.1'), '../../../escaped.py': ''})
    web.release('songsync', '0.4.1', sha256=hashlib.sha256(content).hexdigest())
    web.pages['download/2026.12.24/songsync.zip'] = content

    # WHEN: It is downloaded
    updater.download(find(updater, 'songsync'))

    # THEN: That file is nowhere
    assert not list(tmp_path.rglob('escaped.py'))


@pytest.mark.parametrize('version', ['0.4.1', '0.5.0', None])
def test_installer_was_first(updater, web, version):
    """The plugin was updated or removed after the download"""
    # GIVEN: An update that is ready, for a plugin that has changed since
    web.release('songsync', '0.4.1')
    updater.download(find(updater, 'songsync'))
    file = updater.plugins_folder / 'songsync' / 'songsyncplugin.py'
    file.write_text(plugin_code(version)) if version else file.unlink()

    # WHEN: What is ready is installed
    # THEN: Nothing is, and the plugin stays as it is
    assert updater.install_ready() == []
    assert not updater.has_ready()
    assert read_version(updater.plugins_folder / 'songsync') == (version or '')


def test_replacing_fails(updater, web):
    """The plugin stays as it was, and the update is tried again"""
    # GIVEN: An update that is ready, and a folder that is in use
    web.release('songsync', '0.4.1')
    updater.download(find(updater, 'songsync'))
    replace = os.replace

    def fail(source, target):
        if source == updater.ready_folder / 'songsync':
            raise PermissionError('in use')
        replace(source, target)

    # WHEN: What is ready is installed
    with patch.object(updates.os, 'replace', side_effect=fail):
        assert updater.install_ready() == []

    # THEN: The old version is still there
    assert read_version(updater.plugins_folder / 'songsync') == '0.4.0'

    # WHEN: It is tried again later
    # THEN: The update is installed
    assert updater.install_ready() == ['songsync']


def test_backup_fails(updater, web):
    # GIVEN: An update that is ready, and no place for the backup
    add_databases(updater)
    updater.backup_folder.write_text('not a folder')
    web.release('songsync', '0.4.1')
    updater.download(find(updater, 'songsync'))

    # WHEN: What is ready is installed
    # THEN: Nothing is, as there would be no way back
    assert updater.install_ready() == []
    assert read_version(updater.plugins_folder / 'songsync') == '0.4.0'


def test_old_backups(updater):
    # GIVEN: Six backups, and a folder of the user
    add_databases(updater)
    for day in range(1, 7):
        (updater.backup_folder / f'2000-01-0{day}-000000').mkdir(parents=True)
    (updater.backup_folder / 'my own copy').mkdir()

    # WHEN: Another backup is made
    updater.back_up()

    # THEN: The two oldest are gone, and the user's folder is not
    names = sorted(folder.name for folder in updater.backup_folder.iterdir())
    assert len(names) == 6 and names[0] == '2000-01-03-000000' and names[-1] == 'my own copy'
