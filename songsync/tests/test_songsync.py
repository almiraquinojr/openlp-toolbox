# -*- coding: utf-8 -*-

##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008-2024 OpenLP Developers                              #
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
Tests for the SongSync community plugin.
"""
import json as json_module
from datetime import datetime
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest
import requests
from PyQt5 import QtTest

from openlp.core.common.registry import Registry
from openlp.core.db.manager import DBManager
from openlp.core.lib.plugin import PluginStatus
from openlp.plugins.songs.lib.db import Song, init_schema as init_songs_schema
from openlp.plugins.songs.lib.openlyricsxml import OpenLyrics

from songsync.lib.common.verseorders import VerseOrder, VerseOrderStore, from_xml
from songsync.lib.db import SongLink, init_schema as init_links_schema
from songsync.lib.sync import CHANGES_ENDPOINT, CHECK_TIMEOUT, HEALTH_ENDPOINT, REQUEST_TIMEOUT, SERVER_ONLINE, \
    SERVER_TOKEN_REJECTED, SYNC_ENDPOINT, Change, Choice, Decision, Pending, SyncClient, SyncEngine, SyncError, \
    copy_title, is_unencrypted_internet_url, push_batches, song_to_payload
from songsync.lib.settingstab import STATUS_CHECKING, STATUS_ICONS, STATUS_NOT_SET, STATUS_OFFLINE, STATUS_ONLINE, \
    STATUS_TOKEN_REJECTED, SongSyncTab
from songsync.songsyncplugin import PendingChanges, SongSyncPlugin, instance_name, is_supported

OPENLYRICS_PATH = Path(__file__).parent / 'resources' / 'openlyrics'


class FakeServer(object):
    """
    An in-memory server following the same rules as server/ (protocol v1).
    """
    def __init__(self, page_size=2):
        self.songs = {}
        self.revision = 0
        self.page_size = page_size

    def push(self, songs, instance=''):
        results = []
        for song in songs:
            stored = self.songs.get(song['uuid'])
            deleting = song.get('deleted') is True
            if stored is None:
                status = 'unchanged' if deleting else 'created'
            elif deleting and stored['deleted']:
                status = 'unchanged'
            elif (not deleting and not stored['deleted'] and stored['openlyrics'] == song['openlyrics'] and
                  stored['title'] == song['title']):
                status = 'unchanged'
            elif song.get('base_revision') == stored['revision']:
                status = 'updated'
            else:
                status = 'conflict'
            if status in ('created', 'updated'):
                self.revision += 1
                if deleting:
                    stored = dict(stored, revision=self.revision, pushed_by=instance or None, deleted=True)
                else:
                    stored = dict(song, revision=self.revision, pushed_by=instance or None, deleted=False)
                    stored.pop('base_revision', None)
                self.songs[song['uuid']] = stored
            results.append({'uuid': song['uuid'], 'status': status,
                            'revision': stored['revision'] if stored else None,
                            'title': stored['title'] if stored and (deleting or status == 'conflict') else
                            song.get('title')})
        return {'results': results, 'cursor': self.revision}

    def changes(self, since, include_deleted=True):
        while True:
            page = sorted((s for s in self.songs.values() if s['revision'] > since and
                           (include_deleted or not s['deleted'])),
                          key=lambda s: s['revision'])[:self.page_size]
            if not page:
                return
            for song in page:
                yield dict(song), song['revision']
            since = page[-1]['revision']


class FakeClient(object):
    """What a :class:`SyncClient` does, talking to a :class:`FakeServer` under one computer's name."""
    def __init__(self, server, instance, supports_deletions=True):
        self.server = server
        self.instance = instance
        self.supports_deletions = supports_deletions

    def push(self, songs):
        return self.server.push(songs, self.instance)

    def changes(self, since):
        return self.server.changes(since, self.supports_deletions)

    def list_songs(self):
        return [{key: value for key, value in song.items() if key != 'openlyrics'}
                for song in self.server.songs.values()]

    def song_xml(self, song_uuid):
        return self.server.songs[song_uuid]['openlyrics']


class Instance(object):
    """One OpenLP install: its own songs database and SongSync link database."""
    def __init__(self, folder, name, server):
        folder.mkdir(parents=True, exist_ok=True)
        with patch('openlp.core.db.manager.init_url', return_value='sqlite://'):
            self.songs = DBManager('songs', None, session=init_songs_schema(f'sqlite:///{folder / name}-songs.sqlite'))
            self.links = DBManager('songsync', None,
                                   session=init_links_schema(f'sqlite:///{folder / name}-links.sqlite'))
        self.server = server
        self.name = name
        self.cursor = 0
        self.orders = VerseOrderStore(folder / f'{name}-orders.json')
        self.engine = SyncEngine(self.songs, self.links, FakeClient(server, name), self.orders)

    def add_song(self, file_name):
        return OpenLyrics(self.songs).xml_to_song((OPENLYRICS_PATH / file_name).read_text(encoding='utf-8'))

    def edit(self, song, title, when):
        song.title = title
        song.last_modified = when
        self.songs.save_object(song)

    def set_orders(self, orders, when):
        """What the Interactive Editor does: save the templates, and give the song a new date"""
        song = self.song()
        self.orders.save(song, orders)
        self.edit(song, song.title, when)

    def titles(self):
        return sorted(song.title for song in self.songs.get_all_objects(Song))

    def sync(self, review=None):
        report = self.engine.run(self.cursor, review=review)
        self.cursor = report.cursor
        return report

    def song(self):
        """The only song in the library."""
        (song,) = self.songs.get_all_objects(Song)
        return song


@pytest.fixture
def server():
    return FakeServer()


@pytest.fixture
def instance_a(settings, temp_folder, server):
    return Instance(Path(temp_folder), 'a', server)


@pytest.fixture
def instance_b(settings, temp_folder, server):
    return Instance(Path(temp_folder), 'b', server)


# Plugin

def test_about_text():
    """The about text is a non-empty string"""
    # GIVEN: The plugin
    # WHEN: Its description is asked for
    # THEN: There is one
    assert SongSyncPlugin.about()


@patch('songsync.songsyncplugin.DBManager')
def test_plugin_init(MockedDBManager, settings, state):
    """The plugin opens its link database, registers its State service and starts active"""
    # GIVEN: OpenLP with the default settings
    # WHEN: The plugin is made
    plugin = SongSyncPlugin()

    # THEN: It has its own database, is known to OpenLP, and is active
    MockedDBManager.assert_called_once()
    assert MockedDBManager.call_args.args[0] == 'songsync'
    assert plugin.name == 'songsync'
    assert Registry().get('song_sync_plugin') is plugin
    assert plugin.status == PluginStatus.Active
    assert not plugin.icon_path.isNull() and plugin.icon is plugin.icon_path
    assert settings.value('songsync/cursor') == 0


@pytest.mark.parametrize('version, supported', [
    ('3.1.7', True), ('3.1.8.dev2', True), ('3.1.12', True), ('3.1.0', False), ('3.1.6', False), ('3.2.0', False),
    (None, False)])
def test_supported_versions(version, supported):
    # GIVEN: A version of OpenLP
    # WHEN: The plugin looks whether it can work with it
    # THEN: Only 3.1.7 and later 3.1.x are supported
    assert is_supported(version) is supported


@patch('songsync.songsyncplugin.DBManager')
def test_other_versions_disable_the_plugin(MockedDBManager, settings, state):
    # GIVEN: An older OpenLP
    with patch('songsync.songsyncplugin.get_version', return_value={'version': '3.1.6'}):
        # WHEN: The plugin is made
        # THEN: It is disabled
        assert SongSyncPlugin().status == PluginStatus.Disabled


@patch('songsync.songsyncplugin.DBManager')
def test_sync_songs_without_songs_plugin(MockedDBManager, settings, state):
    """Syncing needs the songs plugin's manager"""
    # GIVEN: OpenLP without the Songs plugin
    plugin = SongSyncPlugin()

    # WHEN: The songs are synced
    # THEN: It fails with an error for the user
    with pytest.warns(UserWarning), pytest.raises(SyncError):
        plugin.sync_songs()


def _sync(settings, server_url, cursor_server, server_id, known_id, server_revision=9, link=None):
    """Run plugin.sync_songs() against a mocked client and engine; return (engine mock, link)."""
    Registry().register('songs_manager', MagicMock())
    link = link or SongLink(song_id=1, uuid='u', server_revision=4, local_modified=datetime(2026, 1, 1))
    settings.setValue('songsync/server url', server_url)
    settings.setValue('songsync/cursor server', cursor_server)
    settings.setValue('songsync/server id', known_id)
    settings.setValue('songsync/cursor', 5)
    with patch('songsync.songsyncplugin.DBManager') as MockedDBManager, \
            patch('songsync.songsyncplugin.SyncClient') as MockedClient, \
            patch('songsync.songsyncplugin.SyncEngine') as MockedEngine:
        MockedDBManager.return_value.get_all_objects.return_value = [link]
        MockedClient.return_value.server_info.return_value = (server_id, server_revision)
        MockedEngine.return_value.run.return_value = MagicMock(cursor=9)
        SongSyncPlugin().sync_songs()
    return MockedEngine.return_value, link


def test_sync_songs_saves_cursor(settings, state):
    """A sync with the same server starts from the saved cursor and saves the new one with the server's id"""
    # GIVEN: A computer that has synced with this server before
    # WHEN: It syncs again
    engine, link = _sync(settings, 'https://songs.example.org/', 'https://songs.example.org', 'id-1', 'id-1')

    # THEN: It goes on from where it was, and remembers how far it is now
    engine.run.assert_called_once_with(5, ANY, ANY)
    assert link.server_revision == 4
    assert settings.value('songsync/cursor') == 9
    assert settings.value('songsync/server id') == 'id-1'
    assert settings.value('songsync/last sync') != ''


def test_sync_songs_new_server_starts_over(settings, state):
    """Pointing at a different server resets the cursor and every link's server state, but keeps UUIDs"""
    # GIVEN: A computer that has synced with another server before
    # WHEN: It syncs
    engine, link = _sync(settings, 'https://new.example.org', 'https://old.example.org', 'id-2', 'id-1')

    # THEN: It starts from the beginning, and the songs keep their UUIDs
    engine.run.assert_called_once_with(0, ANY, None)
    assert (link.uuid, link.server_revision, link.local_modified) == ('u', None, None)
    assert settings.value('songsync/cursor server') == 'https://new.example.org'
    assert settings.value('songsync/server id') == 'id-2'


def test_sync_songs_reset_server_starts_over(settings, state):
    """A server at the same URL with a new id (its data was reset or replaced) also starts over"""
    # GIVEN: A server at the same address, with another id
    # WHEN: The computer syncs
    engine, link = _sync(settings, 'https://songs.example.org', 'https://songs.example.org', 'id-2', 'id-1')

    # THEN: It starts from the beginning, and the songs keep their UUIDs
    engine.run.assert_called_once_with(0, ANY, None)
    assert (link.uuid, link.server_revision, link.local_modified) == ('u', None, None)
    assert settings.value('songsync/server id') == 'id-2'


def test_sync_songs_adopts_first_server_id(settings, state):
    """With no id stored yet (synced before ids existed), the same URL carries on and the id is saved"""
    # GIVEN: A computer that has synced before servers had ids
    # WHEN: It syncs again
    engine, link = _sync(settings, 'https://songs.example.org', 'https://songs.example.org', 'id-1', '')

    # THEN: It goes on from where it was, and remembers the id
    engine.run.assert_called_once_with(5, ANY, ANY)
    assert link.server_revision == 4
    assert settings.value('songsync/server id') == 'id-1'


def test_sync_songs_server_behind_cursor_starts_over(settings, state):
    """A server whose latest revision is below our cursor lost data, even when no id was stored yet"""
    # GIVEN: A server that has fewer revisions than this computer has seen
    # WHEN: The computer syncs
    engine, link = _sync(settings, 'https://songs.example.org', 'https://songs.example.org', 'id-2', '',
                         server_revision=4)

    # THEN: It starts from the beginning, and the songs keep their UUIDs
    engine.run.assert_called_once_with(0, ANY, None)
    assert (link.uuid, link.server_revision, link.local_modified) == ('u', None, None)
    assert settings.value('songsync/server id') == 'id-2'


def test_sync_songs_server_without_id(settings, state):
    """A server that reports neither id nor revision is recognised by its URL alone"""
    # GIVEN: A server that has no id or revision
    # WHEN: The computer syncs again
    engine, link = _sync(settings, 'https://songs.example.org', 'https://songs.example.org', None, 'id-1',
                         server_revision=None)

    # THEN: It goes on from where it was, as the address is the same
    engine.run.assert_called_once_with(5, ANY, ANY)
    assert link.server_revision == 4
    assert settings.value('songsync/server id') == ''


def test_instance_name_setting(settings, state):
    """The instance name is the one set, trimmed"""
    # GIVEN: A name in the settings, with spaces around it
    settings.setValue('songsync/instance name', '  Church ')

    # WHEN: The name of this computer is asked for
    # THEN: It is that one, without the spaces
    assert instance_name(settings) == 'Church'


def test_instance_name_defaults_to_host_name(settings, state):
    """With no name set, the computer's host name is used"""
    # GIVEN: No name in the settings
    with patch('songsync.songsyncplugin.socket.gethostname', return_value='DESKTOP-1'):
        # WHEN: The name of this computer is asked for
        # THEN: It is the one that the system has
        assert instance_name(settings) == 'DESKTOP-1'


def test_sync_songs_pushes_under_instance_name(settings, state):
    """The client is created with this computer's name"""
    # GIVEN: A computer with a name
    settings.setValue('songsync/instance name', 'Office')

    # WHEN: It syncs
    with patch('songsync.songsyncplugin.SyncClient') as MockedClient:
        MockedClient.return_value.server_info.return_value = ('id-1', 9)
        _sync_with_client(settings)

    # THEN: The server is told that name
    assert MockedClient.call_args.args[3] == 'Office'


def _sync_with_client(settings):
    Registry().register('songs_manager', MagicMock())
    settings.setValue('songsync/server url', 'https://songs.example.org')
    with patch('songsync.songsyncplugin.DBManager'), patch('songsync.songsyncplugin.SyncEngine') as MockedEngine:
        MockedEngine.return_value.run.return_value = MagicMock(cursor=0)
        SongSyncPlugin().sync_songs()


def test_settings_tab_saves_instance_name(settings, state):
    """The settings tab loads and saves the instance name"""
    # GIVEN: A name in the settings
    settings.setValue('songsync/instance name', 'Home')

    # WHEN: The page opens
    tab = SongSyncTab(None, 'SongSync')
    tab.load()

    # THEN: It shows the name
    assert tab.instance_name_edit.text() == 'Home'

    # WHEN: Another name is saved
    tab.instance_name_edit.setText(' Church ')
    tab.save()

    # THEN: It is in the settings, without the spaces
    assert settings.value('songsync/instance name') == 'Church'


def test_settings_tab_saves_automatic_checks(settings, state):
    """The checks when OpenLP starts and closes are on by default and can be turned off"""
    # GIVEN: The page with the default settings
    tab = SongSyncTab(None, 'SongSync')
    tab.load()

    # THEN: Both checks are on
    assert tab.check_on_start_check_box.isChecked() and tab.check_on_close_check_box.isChecked()

    # WHEN: One is turned off and saved
    tab.check_on_start_check_box.setChecked(False)
    tab.save()

    # THEN: Only that one is off
    assert settings.value('songsync/check on start') is False
    assert settings.value('songsync/check on close') is True


def _wait_until(condition, timeout_ms=5000):
    """Process Qt events until ``condition()`` holds, so signals from other threads are delivered."""
    for _ in range(timeout_ms // 10):
        if condition():
            return
        QtTest.QTest.qWait(10)
    raise AssertionError('timed out')


@pytest.mark.parametrize('result, expected, details', [
    (SERVER_ONLINE, STATUS_ONLINE, ''),
    (SERVER_TOKEN_REJECTED, STATUS_TOKEN_REJECTED, ''),
    (SyncError('<refused>'), STATUS_OFFLINE, '<p>&lt;refused&gt;</p>')])
def test_settings_tab_shows_server_status(settings, state, result, expected, details):
    """Showing the tab checks the server in the form, unsaved, with the short timeout, and shows what it found"""
    # GIVEN: The page with a server that is not saved yet
    tab = SongSyncTab(None, 'SongSync')
    tab.load()
    tab.server_url_edit.setText('https://songs.example.org')
    tab.api_token_edit.setText('secret')

    # WHEN: The page is shown, and the server replies or does not
    with patch('songsync.lib.settingstab.SyncClient') as MockedClient:
        MockedClient.return_value.check_status.side_effect = [result]
        tab.tab_visible()
        assert tab.status == STATUS_CHECKING and not tab.check_button.isEnabled()
        _wait_until(lambda: tab.status != STATUS_CHECKING)

    # THEN: It shows what was found, and the server was checked with what is on the page
    assert tab.status == expected
    assert tab.status_text.toolTip() == details
    assert tab.check_button.isEnabled()
    assert MockedClient.call_args.args[:2] == ('https://songs.example.org', 'secret')
    assert MockedClient.call_args.kwargs['timeout'] == CHECK_TIMEOUT


@pytest.mark.parametrize('status', STATUS_ICONS)
def test_settings_tab_status_icons_exist(settings, state, status):
    """Every status has an icon qtawesome can draw and a text"""
    # GIVEN: The page
    tab = SongSyncTab(None, 'SongSync')

    # WHEN: A status is shown
    tab.show_status(status)

    # THEN: It has an icon and a text
    assert not tab.status_icon.pixmap().isNull()
    assert tab.status_text.text()


def test_settings_tab_status_without_server_url(settings, state):
    """With no server URL nothing is checked"""
    # GIVEN: The page without a server
    tab = SongSyncTab(None, 'SongSync')
    tab.load()

    # WHEN: The page is shown
    with patch('songsync.lib.settingstab.SyncClient') as MockedClient:
        tab.tab_visible()

    # THEN: It says so, and nothing is checked
    assert tab.status == STATUS_NOT_SET
    MockedClient.assert_not_called()


def test_settings_tab_status_shows_only_latest_check(settings, state):
    """An answer to an older check, such as one for a URL since edited, is ignored"""
    # GIVEN: A server that is being checked twice
    tab = SongSyncTab(None, 'SongSync')
    tab.server_url_edit.setText('https://songs.example.org')

    # WHEN: The checks are started
    with patch('songsync.lib.settingstab.run_thread') as mocked_run_thread:
        tab.check_server()
        tab.check_server()

    # THEN: Each has a thread of its own
    # OpenLP refuses a second thread with the name of one that is still running
    names = [call.args[1] for call in mocked_run_thread.call_args_list]
    assert len(set(names)) == 2

    # WHEN: The first check has its answer
    tab.on_status_checked(1, STATUS_OFFLINE, 'old')

    # THEN: It is not shown
    assert tab.status == STATUS_CHECKING

    # WHEN: The second has its answer
    tab.on_status_checked(2, STATUS_ONLINE, '')

    # THEN: It is shown
    assert tab.status == STATUS_ONLINE


def test_settings_tab_status_after_unexpected_error(settings, state):
    """An error nobody expected is shown too, and OpenLP's list of threads is left without the check's"""
    # GIVEN: A client that fails in a way it should not
    tab = SongSyncTab(None, 'SongSync')
    tab.server_url_edit.setText('https://songs.example.org')
    threads = Registry().get('application').worker_threads
    with patch('songsync.lib.settingstab.SyncClient') as MockedClient:
        MockedClient.return_value.check_status.side_effect = ValueError('broken')

        # WHEN: The server is checked
        tab.check_server()
        assert len(threads) == 1
        _wait_until(lambda: tab.status != STATUS_CHECKING)

    # THEN: The status says so, and the thread is gone
    assert tab.status == STATUS_OFFLINE
    assert 'broken' in tab.status_text.toolTip()
    _wait_until(lambda: not threads)


def test_settings_tab_rechecks_after_edits(settings, state):
    """Editing the URL or token checks again once typing stops"""
    # GIVEN: The page
    tab = SongSyncTab(None, 'SongSync')

    # WHEN: The address is edited, and then the token
    tab.server_url_edit.textEdited.emit('https://songs.example.org')

    # THEN: A check is about to start each time
    assert tab.check_timer.isActive()
    tab.api_token_edit.textEdited.emit('secret')
    assert tab.check_timer.isActive()


# Pending changes, as the plugin finds them

def _pending(settings, server_id='id-1', server_revision=9, cursor_server='https://songs.example.org', **kwargs):
    """Run plugin.pending_changes() against a mocked client and engine; return (result, client mock, engine)."""
    Registry().register('songs_manager', MagicMock())
    settings.setValue('songsync/server url', 'https://songs.example.org')
    settings.setValue('songsync/cursor server', cursor_server)
    settings.setValue('songsync/server id', 'id-1')
    settings.setValue('songsync/cursor', 5)
    with patch('songsync.songsyncplugin.DBManager'), \
            patch('songsync.songsyncplugin.SyncClient') as MockedClient, \
            patch('songsync.songsyncplugin.SyncEngine') as MockedEngine:
        MockedClient.return_value.server_info.return_value = (server_id, server_revision)
        MockedEngine.return_value.pending.return_value = Pending(incoming=2, outgoing=1)
        result = SongSyncPlugin().pending_changes(**kwargs)
    return result, MockedClient, MockedEngine.return_value


def test_pending_changes_checks_from_cursor_with_short_timeout(settings, state):
    """The check starts from the saved cursor and gives up quickly when the server does not answer"""
    # GIVEN: A computer that has synced before
    # WHEN: It looks for changes on the server only
    result, MockedClient, engine = _pending(settings, local=False)

    # THEN: It counts from where it was, and does not wait long for the server
    assert result == PendingChanges(incoming=2, outgoing=1)
    engine.pending.assert_called_once_with(5, False)
    assert MockedClient.call_args.kwargs['timeout'] == CHECK_TIMEOUT


def test_pending_changes_server_changed(settings, state):
    """A different or reset server needs a full sync, without counting"""
    # GIVEN: A server at the same address, with another id
    # WHEN: The computer looks for changes
    result, _client, engine = _pending(settings, server_id='id-2')

    # THEN: It needs a full sync, and nothing is counted
    assert result == PendingChanges(server_changed=True) and result
    engine.pending.assert_not_called()


def test_pending_changes_quiet_when_unreachable(settings, state):
    """A server out of reach means nothing to offer"""
    # GIVEN: A server that does not reply
    Registry().register('songs_manager', MagicMock())
    settings.setValue('songsync/server url', 'https://songs.example.org')
    with patch('songsync.songsyncplugin.DBManager'), patch('songsync.songsyncplugin.SyncClient') as MockedClient:
        MockedClient.return_value.server_info.side_effect = SyncError('offline')

        # WHEN: The computer looks for changes
        # THEN: There are none to tell of
        assert not SongSyncPlugin().pending_changes()


def test_pending_changes_without_server_url(settings, state):
    """Nothing is checked before a server is set"""
    # GIVEN: A computer without a server
    Registry().register('songs_manager', MagicMock())
    with patch('songsync.songsyncplugin.DBManager'), patch('songsync.songsyncplugin.SyncClient') as MockedClient:
        # WHEN: It looks for changes
        # THEN: Nothing is checked
        assert not SongSyncPlugin().pending_changes()
    MockedClient.assert_not_called()


# HTTP client

def test_song_to_payload():
    """A song becomes a dict with its UUID, base revision, ISO timestamp and OpenLyrics XML"""
    # GIVEN: A song with its link to the server
    song = MagicMock(id=7, title='Amazing Grace', last_modified=datetime(2026, 12, 1, 9, 30))
    openlyrics = MagicMock(**{'song_to_xml.return_value': '<song/>'})
    link = SongLink(song_id=7, uuid='abc', server_revision=3)

    # WHEN: It is made ready to send
    # THEN: It has all that the server needs
    assert song_to_payload(song, openlyrics, link) == {
        'uuid': 'abc', 'title': 'Amazing Grace', 'last_modified': '2026-12-01T09:30:00', 'openlyrics': '<song/>',
        'base_revision': 3}


def test_request_without_server_url():
    """Nothing is sent when no server URL is set"""
    # GIVEN: A client without an address
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        # WHEN: It pushes
        with pytest.raises(SyncError):
            # THEN: It fails, and nothing is sent
            SyncClient('  ', 'token', '0.2.0').push([])
    mocked_request.assert_not_called()


def test_push_sends_songs_with_token():
    """Pushing posts the songs to the sync endpoint with a bearer token"""
    # GIVEN: A server that replies
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.return_value.json.return_value = {'results': []}

        # WHEN: A song is pushed
        result = SyncClient('https://songs.example.org/', ' secret ', '0.2.0', 'Church').push([{'uuid': 'u'}])

    # THEN: It is sent to the right address, with the token and the name of the computer
    assert result == {'results': []}
    method, url = mocked_request.call_args.args
    kwargs = mocked_request.call_args.kwargs
    assert (method, url) == ('POST', 'https://songs.example.org' + SYNC_ENDPOINT)
    assert kwargs['headers']['Authorization'] == 'Bearer secret'
    assert kwargs['json']['songs'] == [{'uuid': 'u'}]
    assert kwargs['json']['instance'] == 'Church'


def test_client_timeout():
    """Requests wait REQUEST_TIMEOUT seconds unless the client was given a shorter timeout"""
    # GIVEN: A server that replies
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.return_value.json.return_value = {}

        # WHEN: A client uses it with the usual time to wait, and one with a shorter one
        SyncClient('https://songs.example.org', '', '0.2.0').server_info()
        SyncClient('https://songs.example.org', '', '0.2.0', timeout=CHECK_TIMEOUT).server_info()

    # THEN: Each waits as long as it was told
    assert [call.kwargs['timeout'] for call in mocked_request.call_args_list] == [REQUEST_TIMEOUT, CHECK_TIMEOUT]


def test_changes_follows_pages():
    """changes() keeps requesting from the last cursor while the server says there is more"""
    # GIVEN: A server that gives its changes in two parts
    replies = [{'songs': [{'uuid': 'a', 'revision': 1}], 'cursor': 1, 'more': True},
               {'songs': [{'uuid': 'b', 'revision': 2}], 'cursor': 2, 'more': False}]
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.return_value.json.side_effect = replies

        # WHEN: The changes are read
        result = list(SyncClient('https://songs.example.org', '', '0.2.0').changes(0))

    # THEN: Both parts are, the second from where the first ended
    assert [(song['uuid'], cursor) for song, cursor in result] == [('a', 1), ('b', 2)]
    assert [call.kwargs['params'] for call in mocked_request.call_args_list] == [{'since': 0}, {'since': 1}]
    assert mocked_request.call_args.args == ('GET', 'https://songs.example.org' + CHANGES_ENDPOINT)


@pytest.mark.parametrize('reply, expected', [({'status': 'ok', 'server_id': 'id-1', 'revision': 3}, ('id-1', 3)),
                                             ({'status': 'ok'}, (None, None)),
                                             ({'server_id': 7, 'revision': '3'}, (None, None)),
                                             ({'server_id': '', 'revision': True}, (None, None)),
                                             (['not', 'a', 'dict'], (None, None))])
def test_server_info(reply, expected):
    """server_info() reads the id and latest revision from the health endpoint; missing or bad values are None"""
    # GIVEN: A server with a reply that is right, or lacks something
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.return_value.json.return_value = reply

        # WHEN: Its id and revision are asked for
        result = SyncClient('https://songs.example.org', '', '0.2.0').server_info()

    # THEN: What is missing or wrong is None
    assert result == expected
    assert mocked_request.call_args.args == ('GET', 'https://songs.example.org' + HEALTH_ENDPOINT)


def _http_reply(status_code, json=None):
    response = requests.Response()
    response.status_code = status_code
    response._content = b'{}' if json is None else json_module.dumps(json).encode()
    return response


def test_check_status_online():
    """The server is online when /health answers and the token is accepted on a request for changes"""
    # GIVEN: A server that accepts the token
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.side_effect = [_http_reply(200, {'status': 'ok', 'revision': 7}),
                                      _http_reply(200, {'songs': [], 'cursor': 7, 'more': False})]

        # WHEN: It is checked
        # THEN: It is online, and the token was tried on a request that gives no songs
        assert SyncClient('https://songs.example.org', 'secret', '0.2.0').check_status() == SERVER_ONLINE

    health, changes = mocked_request.call_args_list
    assert health.args == ('GET', 'https://songs.example.org' + HEALTH_ENDPOINT)
    assert changes.args == ('GET', 'https://songs.example.org' + CHANGES_ENDPOINT)
    assert changes.kwargs['params'] == {'since': 7, 'limit': 1}
    assert changes.kwargs['headers']['Authorization'] == 'Bearer secret'


@pytest.mark.parametrize('status_code', [401, 403])
def test_check_status_token_rejected(status_code):
    """A server that is up but refuses the token says so"""
    # GIVEN: A server that refuses the token
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.side_effect = [_http_reply(200, {'status': 'ok'}), _http_reply(status_code)]

        # WHEN: It is checked
        # THEN: It says so
        assert SyncClient('https://songs.example.org', 'wrong', '0.2.0').check_status() == SERVER_TOKEN_REJECTED


@pytest.mark.parametrize('replies', [[requests.exceptions.ConnectionError('refused')],
                                     [_http_reply(500)],
                                     [_http_reply(200, {'status': 'ok'}), _http_reply(500)]])
def test_check_status_unreachable(replies):
    """A server out of reach, or failing, is a SyncError"""
    # GIVEN: A server that does not reply, or fails
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.side_effect = replies
        with pytest.raises(SyncError):
            # WHEN: It is checked
            # THEN: It fails with an error for the user
            SyncClient('https://songs.example.org', '', '0.2.0').check_status()


def test_changes_rejects_bad_reply():
    """A malformed changes reply is a SyncError"""
    # GIVEN: A reply that is not a list of changes
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.return_value.json.return_value = {'songs': 'nope'}

        # WHEN: The changes are read
        with pytest.raises(SyncError):
            # THEN: It fails with an error for the user
            list(SyncClient('https://songs.example.org', '', '0.2.0').changes(0))


def test_connection_error():
    """A network failure is reported as a SyncError"""
    # GIVEN: A server that cannot be reached
    with patch('songsync.lib.sync.requests.request',
               side_effect=requests.exceptions.ConnectionError('refused')):

        # WHEN: Songs are pushed
        with pytest.raises(SyncError, match='refused'):
            # THEN: It fails with an error that says why
            SyncClient('https://songs.example.org', '', '0.2.0').push([])


def test_non_json_reply():
    """A reply that is not JSON is reported as a SyncError"""
    # GIVEN: A reply that is not JSON
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.return_value.json.side_effect = ValueError('bad json')

        # WHEN: Songs are pushed
        with pytest.raises(SyncError, match='JSON'):
            # THEN: It fails with an error that says so
            SyncClient('https://songs.example.org', '', '0.2.0').push([])


# Two-way sync between instances

def test_first_sync_pushes_everything_once(instance_a, server):
    """Every song gets a UUID and is pushed once; an unchanged library pushes nothing next time"""
    # GIVEN: A computer with two songs that were never sent
    instance_a.add_song('Amazing Grace.xml')
    instance_a.add_song('What a friend we have in Jesus.xml')

    # WHEN: It syncs twice
    first = instance_a.sync()
    second = instance_a.sync()

    # THEN: Both are sent the first time, and nothing the second
    assert first.count(Change.SENT_NEW) == 2
    assert len(server.songs) == 2
    assert len({link.uuid for link in instance_a.links.get_all_objects(SongLink)}) == 2
    assert second.entries == []


def test_new_instance_receives_songs(instance_a, instance_b):
    """An empty install gets every song from the server"""
    # GIVEN: Two songs on the server, and a computer without songs
    instance_a.add_song('Amazing Grace.xml')
    instance_a.add_song('What a friend we have in Jesus.xml')
    instance_a.sync()

    # WHEN: That computer syncs
    report = instance_b.sync()

    # THEN: It has both, and a second sync does nothing
    assert report.count(Change.RECEIVED_NEW) == 2
    assert {entry.computer for entry in report.entries} == {'a'}
    assert instance_b.titles() == instance_a.titles()
    assert instance_b.sync().entries == []


def test_same_local_ids_do_not_overwrite(instance_a, instance_b, server):
    """Songs that share a local id on two installs stay separate songs"""
    # GIVEN: Two computers with a different song that has the same number
    instance_a.add_song('Amazing Grace.xml')
    instance_b.add_song('What a friend we have in Jesus.xml')

    # WHEN: Both sync
    instance_a.sync()
    instance_b.sync()
    instance_a.sync()

    # THEN: Both have both songs
    assert len(server.songs) == 2
    assert instance_a.titles() == instance_b.titles() == ['Amazing Grace', 'What A Friend We Have In Jesus']


def test_edit_reaches_other_instance(instance_a, instance_b):
    """An edit replaces the song on the other install instead of adding a copy"""
    # GIVEN: A song that two computers have
    song = instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    instance_b.sync()

    # WHEN: One edits it, and both sync
    instance_a.edit(song, 'Amazing Grace (edited)', datetime(2030, 1, 1))
    assert instance_a.sync().count(Change.SENT_UPDATE) == 1
    report = instance_b.sync()

    # THEN: The other has the new version in the place of the old one
    assert report.count(Change.RECEIVED_UPDATE) == 1
    assert instance_b.titles() == ['Amazing Grace (edited)']


def test_pulled_update_does_not_duplicate_authors(instance_a, instance_b):
    """Applying a server version replaces the song's authors rather than adding to them"""
    # GIVEN: A song with authors that two computers have
    song = instance_a.add_song('What a friend we have in Jesus.xml')
    instance_a.sync()
    instance_b.sync()
    authors_before = len(instance_b.songs.get_all_objects(Song)[0].authors_songs)

    # WHEN: One edits it, and both sync
    instance_a.edit(song, 'What A Friend (edited)', datetime(2030, 1, 1))
    instance_a.sync()
    instance_b.sync()

    # THEN: The other has as many authors as before
    assert authors_before > 0
    assert len(instance_b.songs.get_all_objects(Song)[0].authors_songs) == authors_before


def _make_conflict(instance_a, instance_b):
    """A edits a song and syncs; B edits the same song and syncs. Returns B's report."""
    instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    instance_b.sync()
    instance_a.edit(instance_a.song(), 'Edited on A', datetime(2030, 1, 2))
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))
    instance_a.sync()
    return instance_b.sync()


def test_conflict_is_left_for_the_user(instance_a, instance_b, server):
    """A song edited on both installs is neither replaced nor sent, and is found again by the next sync"""
    # GIVEN: A song that was edited on two computers
    # WHEN: The second one syncs
    report = _make_conflict(instance_a, instance_b)

    # THEN: Both versions stay where they are, and the next sync finds the conflict again
    (conflict,) = report.conflicts
    assert (conflict.title, conflict.remote['title'], conflict.remote_computer) == ('Edited on B', 'Edited on A', 'a')
    assert [(entry.kind, entry.computer) for entry in report.entries] == [(Change.CONFLICT, 'a')]
    assert instance_b.titles() == ['Edited on B']
    assert [song['title'] for song in server.songs.values()] == ['Edited on A']
    assert report.cursor == conflict.remote['revision'] - 1
    assert len(instance_b.sync().conflicts) == 1


def test_resolve_keep_mine(instance_a, instance_b, server):
    """Keeping this computer's version sends it to the server, and other installs receive it"""
    # GIVEN: A song that was edited on two computers
    report = _make_conflict(instance_a, instance_b)

    # WHEN: The user keeps the version of this one
    result = instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_MINE)

    # THEN: The server and the other computer get it
    assert result.count(Change.SENT_UPDATE) == 1
    assert [song['title'] for song in server.songs.values()] == ['Edited on B']
    assert instance_b.sync().conflicts == []
    assert instance_a.sync().count(Change.RECEIVED_UPDATE) == 1
    assert instance_a.titles() == ['Edited on B']


def test_resolve_keep_theirs(instance_a, instance_b, server):
    """Keeping the other version replaces the local song and sends nothing"""
    # GIVEN: A song that was edited on two computers
    report = _make_conflict(instance_a, instance_b)

    # WHEN: The user keeps the version of the other one
    result = instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_THEIRS)

    # THEN: It is in the place of this one's, and nothing is sent
    assert [entry.kind for entry in result.entries] == [Change.RECEIVED_UPDATE]
    assert instance_b.titles() == ['Edited on A']
    assert instance_b.sync().entries == []
    assert server.revision == 2


def test_resolve_keep_both(instance_a, instance_b, server):
    """Keeping both takes the other version and keeps this one as a new song named after this computer"""
    # GIVEN: A song that was edited on two computers
    report = _make_conflict(instance_a, instance_b)

    # WHEN: The user keeps both
    result = instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_BOTH)
    instance_a.sync()

    # THEN: Both computers have both, with this one's name in the title of its version
    assert result.count(Change.SENT_NEW) == 1
    assert instance_b.titles() == instance_a.titles() == ['Edited on A', 'Edited on B (b)']
    assert instance_b.sync().entries == []


@pytest.mark.parametrize('title, instance, other, expected', [
    ('Amazing Grace', 'Church', 'Amazing Grace', 'Amazing Grace (Church)'),
    ('What A Friend (Church)', 'Church', 'What A Friend', 'What A Friend (Church)'),
    ('What A Friend (church) ', 'Church', 'Other', 'What A Friend (church)'),
    ('Holy (Church)', 'Church', 'holy (church)', 'Holy (Church) (copy)'),
    ('Holy', '', 'Holy!', 'Holy (copy)'),
])
def test_copy_title(title, instance, other, expected):
    """The kept copy is named after this computer once, and never takes the other version's title"""
    # GIVEN: A title, and the name of the computer
    # WHEN: The title for a copy is made
    # THEN: It has the name once, and is not the title of the other version
    assert copy_title(title, instance, other) == expected


def test_resolve_keep_both_title_already_named(instance_a, instance_b):
    """A title that already ends with this computer's name is not given it twice"""
    # GIVEN: A conflict about a song that has this computer's name in its title
    report = _make_conflict(instance_a, instance_b)
    instance_b.edit(instance_b.song(), 'Edited (b)', datetime(2030, 1, 1))
    report.conflicts[0].title = 'Edited (b)'
    report.conflicts[0].local_xml = OpenLyrics(instance_b.songs).song_to_xml(instance_b.song())

    # WHEN: The user keeps both
    instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_BOTH)

    # THEN: The name is not in the title twice
    assert instance_b.titles() == ['Edited (b)', 'Edited on A']


def test_resolve_when_server_changed_again(instance_a, instance_b, server):
    """Keeping this computer's version fails cleanly when the server's copy changed after the sync"""
    # GIVEN: A conflict about a song that has changed on the server since
    report = _make_conflict(instance_a, instance_b)
    instance_a.edit(instance_a.song(), 'Edited on A again', datetime(2030, 1, 3))
    instance_a.sync()

    # WHEN: The user keeps the version of this computer
    with pytest.raises(SyncError, match='changed on the server again'):
        # THEN: It fails with an error for the user, and the server's version stays
        instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_MINE)
    assert [song['title'] for song in server.songs.values()] == ['Edited on A again']


def test_resolve_deleted_song(instance_a, instance_b):
    """A conflict whose song was deleted meanwhile cannot be resolved"""
    # GIVEN: A conflict about a song that was deleted here since
    report = _make_conflict(instance_a, instance_b)
    instance_b.songs.delete_object(Song, instance_b.song().id)

    # WHEN: The user keeps the version of the other computer
    with pytest.raises(SyncError, match='no longer in the song library'):
        # THEN: It fails with an error for the user
        instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_THEIRS)


def test_push_conflict_is_reported(instance_a, server):
    """A push the server rejects as a conflict is reported and left for the next sync"""
    # GIVEN: A song that was edited here, and on the server just after its changes were read
    song = instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    link = instance_a.links.get_all_objects(SongLink)[0]
    server.songs[link.uuid]['openlyrics'] = '<changed elsewhere/>'
    server.songs[link.uuid]['revision'] = 99
    instance_a.edit(song, 'Edited', datetime(2030, 1, 1))

    # WHEN: The computer syncs
    with patch.object(server, 'changes', return_value=iter([])):
        report = instance_a.sync()

    # THEN: It is left for the next sync
    assert [(entry.kind, entry.title) for entry in report.entries] == [(Change.RETRY, 'Edited')]
    assert instance_a.links.get_all_objects(SongLink)[0].server_revision == 1


def _shared_song(instance_a, instance_b):
    """Amazing Grace, added on A and synced to B."""
    song = instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    instance_b.sync()
    return song


def test_deletion_reaches_other_instance(instance_a, instance_b, server):
    """A song deleted on one install is deleted on the server and on the other install, and stays deleted"""
    # GIVEN: A song that two computers have
    song = _shared_song(instance_a, instance_b)

    # WHEN: One deletes it, and both sync
    instance_a.songs.delete_object(Song, song.id)
    sent = instance_a.sync()
    received = instance_b.sync()

    # THEN: It is deleted on the server and the other computer, and stays so
    assert [(entry.kind, entry.title, entry.computer) for entry in sent.entries] == \
        [(Change.SENT_DELETE, 'Amazing Grace', 'a')]
    assert [stored['deleted'] for stored in server.songs.values()] == [True]
    assert [(entry.kind, entry.title, entry.computer) for entry in received.entries] == \
        [(Change.RECEIVED_DELETE, 'Amazing Grace', 'a')]
    assert instance_a.titles() == instance_b.titles() == []
    assert instance_a.sync().entries == instance_b.sync().entries == []
    assert [link.deleted for link in instance_b.links.get_all_objects(SongLink)] == [True]


def test_deletion_named_by_server_when_title_unknown(instance_a, instance_b):
    """A song deleted before its title was recorded here is logged with the server's title"""
    # GIVEN: A deleted song of which the title was never noted here
    song = _shared_song(instance_a, instance_b)
    for link in instance_a.links.get_all_objects(SongLink):
        link.title = None
        instance_a.links.save_object(link)
    instance_a.songs.delete_object(Song, song.id)

    # WHEN: The computer syncs
    report = instance_a.sync()

    # THEN: The log has the title that the server knows
    assert [(entry.kind, entry.title) for entry in report.entries] == [(Change.SENT_DELETE, 'Amazing Grace')]
    assert [link.title for link in instance_a.links.get_all_objects(SongLink)] == ['Amazing Grace']


def test_deleted_song_never_seen_is_ignored(instance_a, instance_b):
    """An install that never had a song does not import its deletion"""
    # GIVEN: A song that was deleted before another computer had it
    song = instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()

    # WHEN: That computer syncs
    report = instance_b.sync()

    # THEN: It is told nothing
    assert report.entries == [] and instance_b.titles() == []


def test_deletion_without_server_support(instance_a, instance_b, server):
    """With a server that does not keep deletions, a deleted song stays deleted here only"""
    # GIVEN: A song that two computers have, and a server that does not keep deletions
    song = _shared_song(instance_a, instance_b)
    instance_a.engine.client.supports_deletions = False
    instance_b.engine.client.supports_deletions = False

    # WHEN: One deletes it, the other edits it, and both sync
    instance_a.songs.delete_object(Song, song.id)
    report = instance_a.sync()
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))
    instance_b.sync()
    instance_a.sync()

    # THEN: It is only deleted on the first
    assert report.entries == []
    assert [stored['deleted'] for stored in server.songs.values()] == [False]
    assert instance_a.titles() == []
    assert instance_b.titles() == ['Edited on B']


def test_deleted_there_edited_here_is_a_conflict(instance_a, instance_b, server):
    """A song deleted on another install but edited here is left for the user"""
    # GIVEN: A song that was deleted on one computer and edited on the other
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))

    # WHEN: The second syncs
    report = instance_b.sync()

    # THEN: It is a conflict, and the song stays
    (conflict,) = report.conflicts
    assert conflict.remote_deleted and not conflict.local_deleted
    assert instance_b.titles() == ['Edited on B']


def test_deleted_there_keep_mine_restores_everywhere(instance_a, instance_b, server):
    """Keeping the edited song undeletes it on the server, and the deleting install gets it back"""
    # GIVEN: A conflict about a song that was deleted on the other computer
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))
    report = instance_b.sync()

    # WHEN: The user keeps the song, and the other computer syncs
    instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_MINE)
    back = instance_a.sync()

    # THEN: It is back on the server and on the other computer
    assert [stored['deleted'] for stored in server.songs.values()] == [False]
    assert [(entry.kind, entry.title) for entry in back.entries] == [(Change.RECEIVED_RESTORE, 'Edited on B')]
    assert instance_a.titles() == ['Edited on B']
    assert instance_a.sync().entries == []


def test_deleted_there_keep_theirs_deletes_here(instance_a, instance_b, server):
    """Accepting the deletion removes the song here"""
    # GIVEN: A conflict about a song that was deleted on the other computer
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))
    report = instance_b.sync()

    # WHEN: The user accepts that
    result = instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_THEIRS)

    # THEN: It is deleted here too
    assert [entry.kind for entry in result.entries] == [Change.RECEIVED_DELETE]
    assert instance_b.titles() == []
    assert instance_b.sync().entries == []


def test_deleted_here_edited_there_is_a_conflict(instance_a, instance_b, server):
    """A song deleted here before syncing, while another install edited it, is left for the user"""
    # GIVEN: A song that was edited on the other computer and deleted here
    song = _shared_song(instance_a, instance_b)
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))
    instance_b.sync()
    instance_a.songs.delete_object(Song, song.id)

    # WHEN: This computer syncs
    report = instance_a.sync()

    # THEN: It is a conflict, and the song stays on the server
    (conflict,) = report.conflicts
    assert conflict.local_deleted and conflict.local_xml is None and conflict.title == 'Amazing Grace'
    assert [stored['deleted'] for stored in server.songs.values()] == [False]

    # WHEN: The user takes the other version
    instance_a.engine.resolve(conflict, Choice.KEEP_THEIRS)

    # THEN: The song is back here
    assert instance_a.titles() == ['Edited on B']
    assert instance_a.sync().entries == []


def test_deleted_here_edited_there_keep_deleted(instance_a, instance_b, server):
    """Keeping the deletion deletes the song on the server and then on the other install"""
    # GIVEN: A conflict about a song that was deleted here
    song = _shared_song(instance_a, instance_b)
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))
    instance_b.sync()
    instance_a.songs.delete_object(Song, song.id)
    report = instance_a.sync()

    # WHEN: The user keeps it deleted, and the other computer syncs
    result = instance_a.engine.resolve(report.conflicts[0], Choice.KEEP_MINE)
    received = instance_b.sync()

    # THEN: It is deleted everywhere
    assert [entry.kind for entry in result.entries] == [Change.SENT_DELETE]
    assert [entry.kind for entry in received.entries] == [Change.RECEIVED_DELETE]
    assert instance_a.titles() == instance_b.titles() == []


def test_keep_both_refused_for_deletions(instance_a, instance_b):
    # GIVEN: A conflict about a song that was deleted on the other computer
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.edit(instance_b.song(), 'Edited on B', datetime(2030, 1, 1))
    report = instance_b.sync()

    # WHEN: The user keeps both
    with pytest.raises(ValueError):
        # THEN: That is refused, as there is only one version
        instance_b.engine.resolve(report.conflicts[0], Choice.KEEP_BOTH)


def test_restore_deleted_song(instance_a, instance_b, server):
    """A deleted song is listed, restored here with its last version, and comes back on the other install"""
    # GIVEN: A song that was deleted on both computers
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.sync()

    # WHEN: The second restores it, and the first syncs
    (deleted,) = instance_b.engine.deleted_songs()
    result = instance_b.engine.restore(deleted)
    back = instance_a.sync()

    # THEN: Both have it again, and it is no longer in the list of deleted songs
    assert (deleted['title'], deleted['pushed_by']) == ('Amazing Grace', 'a')
    assert [(entry.kind, entry.title) for entry in result.entries] == [(Change.SENT_RESTORE, 'Amazing Grace')]
    assert instance_b.titles() == instance_a.titles() == ['Amazing Grace']
    assert [(entry.kind, entry.computer) for entry in back.entries] == [(Change.RECEIVED_RESTORE, 'b')]
    assert instance_b.engine.deleted_songs() == []
    assert instance_b.sync().entries == []


def test_restore_list_skips_songs_still_here(instance_a, instance_b):
    """A song deleted elsewhere but still in this library (not synced yet) is not offered for restoring"""
    # GIVEN: A song that was deleted on the other computer, but not here yet
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()

    # WHEN: The deleted songs are listed on both
    # THEN: It is only in the list of the other one
    assert instance_b.engine.deleted_songs() == []
    assert [s['title'] for s in instance_a.engine.deleted_songs()] == ['Amazing Grace']


def test_restore_needs_server_support(instance_a):
    # GIVEN: A server that does not keep deletions
    instance_a.engine.client.supports_deletions = False

    # WHEN: The deleted songs are listed
    with pytest.raises(SyncError, match='does not keep deleted songs'):
        # THEN: It fails with an error for the user
        instance_a.engine.deleted_songs()


def test_restore_twice_is_harmless(instance_a, instance_b, server):
    """Two installs restoring the same song end up with one song each, the same one"""
    # GIVEN: A deleted song that the other computer has restored since the list was made
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.sync()
    (deleted,) = instance_b.engine.deleted_songs()
    instance_a.engine.restore(instance_a.engine.deleted_songs()[0])

    # WHEN: It is restored here too
    instance_b.engine.restore(deleted)

    # THEN: Both have it once
    assert instance_a.titles() == instance_b.titles() == ['Amazing Grace']
    assert instance_a.sync().entries == instance_b.sync().entries == []


def test_restore_when_server_changed_meanwhile(instance_a, instance_b, server):
    """Restoring against an out-of-date list fails, and leaves the song deleted here"""
    # GIVEN: A deleted song that was restored and edited on the other computer since the list was made
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.sync()
    (deleted,) = instance_b.engine.deleted_songs()
    instance_a.engine.restore(instance_a.engine.deleted_songs()[0])
    instance_a.edit(instance_a.song(), 'Restored and edited on A', datetime(2030, 1, 1))
    instance_a.sync()

    # WHEN: It is restored here
    with pytest.raises(SyncError, match='changed on the server meanwhile'):
        # THEN: It fails with an error for the user, and the song stays deleted
        instance_b.engine.restore(deleted)

    assert instance_b.titles() == []
    assert [(link.song_id, link.deleted) for link in instance_b.links.get_all_objects(SongLink)] == [(None, True)]

    # WHEN: This computer syncs
    report = instance_b.sync()

    # THEN: It has the edited song
    assert [entry.kind for entry in report.entries] == [Change.RECEIVED_RESTORE]
    assert instance_b.titles() == ['Restored and edited on A']


def test_link_database_gains_new_columns(temp_folder):
    """A link database from before deletions synced gets the title and deleted columns"""
    # GIVEN: A database from before deletions were synced
    import sqlite3
    path = Path(temp_folder) / 'old-links.sqlite'
    db = sqlite3.connect(path)
    db.execute('CREATE TABLE song_links (id INTEGER PRIMARY KEY, song_id INTEGER, song_created DATETIME, '
               'uuid VARCHAR(36) NOT NULL, server_revision INTEGER, local_modified DATETIME)')
    db.execute("INSERT INTO song_links (song_id, uuid) VALUES (1, 'u')")
    db.commit()
    db.close()

    # WHEN: It is opened
    with patch('openlp.core.db.manager.init_url', return_value='sqlite://'):
        links = DBManager('songsync', None, session=init_links_schema(f'sqlite:///{path}'))

    # THEN: Its link is still there, and not deleted
    (link,) = links.get_all_objects(SongLink)
    assert (link.uuid, link.title, link.deleted) == ('u', None, False)


def test_reused_song_id_gets_new_uuid(instance_a, server):
    """A new song that reuses a deleted song's id is synced as a new song, not as an edit of the old one"""
    # GIVEN: A song that was sent and then deleted
    song = instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    old_id = song.id
    instance_a.songs.delete_object(Song, old_id)

    # WHEN: A new song gets its number, and the computer syncs
    new_song = instance_a.add_song('What a friend we have in Jesus.xml')
    new_song.create_date = datetime(2031, 1, 1)
    instance_a.songs.save_object(new_song)
    report = instance_a.sync()

    # THEN: It is sent as a new song
    assert new_song.id == old_id
    assert (report.count(Change.SENT_NEW), report.count(Change.SENT_UPDATE)) == (1, 0)
    assert sorted(s['title'] for s in server.songs.values()) == ['Amazing Grace', 'What A Friend We Have In Jesus']


def test_pulled_update_replaces_title(instance_a, instance_b):
    """The server's title replaces the local one instead of becoming its alternate title"""
    # GIVEN: A song that two computers have
    song = instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    instance_b.sync()

    # WHEN: One gives it another title, and both sync
    instance_a.edit(song, 'New Title', datetime(2030, 1, 1))
    instance_a.sync()
    instance_b.sync()

    # THEN: The other has the new title, and not the old one as a second
    song_b = instance_b.songs.get_all_objects(Song)[0]
    assert (song_b.title, song_b.alternate_title) == ('New Title', '')


def test_failed_update_leaves_song_untouched(instance_a, instance_b, server):
    """When the server's XML cannot be imported, the local song keeps its content"""
    # GIVEN: A song of which the server has a version that cannot be imported
    instance_a.add_song('Amazing Grace.xml')
    instance_a.sync()
    instance_b.sync()
    remote = next(iter(server.songs.values()))
    remote['openlyrics'] = '<song><nothing/></song>'
    remote['revision'] = server.revision = server.revision + 1

    # WHEN: The computer syncs
    report = instance_b.sync()

    # THEN: It is told so, and the song stays as it was
    assert [(entry.kind, entry.title) for entry in report.entries] == [(Change.FAILED, 'Amazing Grace')]
    instance_b.songs.session.expire_all()
    assert instance_b.titles() == ['Amazing Grace']


# Checking for changes (when OpenLP starts and closes)

def test_pending_ignores_own_pushes(instance_a):
    """Right after a sync nothing is pending, although the server's revisions are past the saved cursor"""
    # GIVEN: A computer that has just sent its songs
    instance_a.add_song('Amazing Grace.xml')
    instance_a.add_song('What a friend we have in Jesus.xml')
    instance_a.sync()
    assert instance_a.server.revision > instance_a.cursor

    # WHEN: It looks for changes
    pending = instance_a.engine.pending(instance_a.cursor)

    # THEN: There are none, although the server's revisions are new to it
    assert (pending.incoming, pending.outgoing) == (0, 0)
    assert not pending


def test_pending_counts_other_computers_changes(instance_a, instance_b):
    """Songs added, edited or deleted on another computer are incoming, and checking does not apply them"""
    # GIVEN: A song that was edited, and one that was added, on another computer
    song = _shared_song(instance_a, instance_b)
    instance_a.add_song('What a friend we have in Jesus.xml')
    instance_a.edit(song, 'New Title', datetime(2030, 1, 1))
    instance_a.sync()

    # WHEN: This one looks for changes
    pending = instance_b.engine.pending(instance_b.cursor)

    # THEN: It counts both, and they only arrive with a sync
    assert (pending.incoming, pending.outgoing) == (2, 0)
    assert instance_b.titles() == ['Amazing Grace']
    assert instance_b.sync().count(Change.RECEIVED_NEW, Change.RECEIVED_UPDATE) == 2


def test_pending_counts_local_changes_without_saving(instance_a, instance_b):
    """New, edited and deleted songs here are outgoing; checking neither links new songs nor marks deletions"""
    # GIVEN: A song that was deleted here, one that was edited and one that was added
    song = _shared_song(instance_a, instance_b)
    instance_b.add_song('What a friend we have in Jesus.xml')
    instance_b.sync()
    instance_a.sync()
    instance_a.songs.delete_object(Song, song.id)
    instance_a.edit(instance_a.songs.get_all_objects(Song)[0], 'Edited', datetime(2030, 1, 1))
    instance_a.add_song('Amazing Grace.xml')
    links_before = [(link.uuid, link.song_id) for link in instance_a.links.get_all_objects(SongLink)]

    # WHEN: The computer looks for changes
    pending = instance_a.engine.pending(instance_a.cursor)

    # THEN: It counts all three, notes nothing, and a sync sends them
    assert (pending.incoming, pending.outgoing) == (0, 3)
    assert [(link.uuid, link.song_id) for link in instance_a.links.get_all_objects(SongLink)] == links_before
    assert instance_a.sync().count(Change.SENT_NEW, Change.SENT_UPDATE, Change.SENT_DELETE) == 3


def test_pending_without_local_changes(instance_a):
    """With local=False only the server is checked"""
    # GIVEN: A new song here
    instance_a.add_song('Amazing Grace.xml')

    # WHEN: The computer looks for changes on the server only
    pending = instance_a.engine.pending(0, local=False)

    # THEN: There are none
    assert (pending.incoming, pending.outgoing) == (0, 0)
    assert instance_a.links.get_all_objects(SongLink) == []


def test_pending_ignores_what_would_change_nothing(instance_a, instance_b, server):
    """A song deleted before this computer had it, or deleted here and there, is not news"""
    # GIVEN: A song that was deleted on both computers, and one that this one never had
    song = _shared_song(instance_a, instance_b)
    instance_a.add_song('What a friend we have in Jesus.xml')
    instance_a.sync()
    (new_song,) = [s for s in instance_a.songs.get_all_objects(Song) if s.id != song.id]
    instance_a.songs.delete_object(Song, new_song.id)
    instance_b.songs.delete_object(Song, instance_b.song().id)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()

    # WHEN: This one looks for changes
    pending = instance_b.engine.pending(instance_b.cursor, local=False)

    # THEN: There are none
    assert pending.incoming == 0


def test_pending_counts_restore_of_song_deleted_here(instance_a, instance_b, server):
    """A song deleted everywhere and then restored on another computer is incoming"""
    # GIVEN: A song that was deleted on both computers, and restored on the other
    song = _shared_song(instance_a, instance_b)
    instance_a.songs.delete_object(Song, song.id)
    instance_a.sync()
    instance_b.sync()
    (remote,) = instance_a.engine.deleted_songs()
    instance_a.engine.restore(remote)

    # WHEN: This one looks for changes
    pending = instance_b.engine.pending(instance_b.cursor)

    # THEN: It counts the song
    assert (pending.incoming, pending.outgoing) == (1, 0)


# Plain HTTP warning

@pytest.mark.parametrize('url, unencrypted', [
    ('http://songs.example.org', True),
    ('HTTP://songs.example.org:8080/', True),
    ('http://93.184.216.34:8080', True),
    ('http://100.101.102.103', False),
    ('https://songs.example.org', False),
    ('http://localhost:8080', False),
    ('http://127.0.0.1:8080', False),
    ('http://[::1]:8080', False),
    ('http://192.168.1.20:8080', False),
    ('http://10.0.0.5', False),
    ('http://172.16.4.2', False),
    ('http://church-pc:8080', False),
    ('http://church-pc.local:8080', False),
    ('', False),
    ('songs.example.org', False)])
def test_is_unencrypted_internet_url(url, unencrypted):
    """Only plain http:// to a host outside this computer and the local network is flagged"""
    # GIVEN: An address
    # WHEN: It is looked at for the warning
    # THEN: Only http:// to a server on the internet is not safe
    assert is_unencrypted_internet_url(url) is unencrypted


def test_settings_tab_warns_about_plain_http(settings, state):
    """The settings show a warning while the URL is http:// to a server on the internet"""
    # GIVEN: A server on the internet, without encryption
    settings.setValue('songsync/server url', 'http://songs.example.org')
    tab = SongSyncTab(None, 'SongSync')
    tab.load()

    # THEN: The page warns about it
    assert not tab.unencrypted_warning.isHidden()

    # WHEN: The address is changed to one with encryption, or on the local network
    tab.server_url_edit.setText('https://songs.example.org')

    # THEN: The warning is gone
    assert tab.unencrypted_warning.isHidden()

    tab.server_url_edit.setText('http://192.168.1.20:8080')
    assert tab.unencrypted_warning.isHidden()


# Rate limits

def test_rate_limited_reply_names_the_reason():
    """A 429 from the server is reported with the server's own explanation"""
    # GIVEN: A server that refuses requests for now, and says why
    response = requests.Response()
    response.status_code = 429
    response._content = b'{"error": "too many attempts with a wrong API token, try again later"}'
    with patch('songsync.lib.sync.requests.request') as mocked_request:
        mocked_request.return_value.raise_for_status.side_effect = requests.HTTPError(response=response)

        # WHEN: Songs are pushed
        with pytest.raises(SyncError, match='refusing requests for now: too many attempts with a wrong API token'):
            # THEN: The error says why
            SyncClient('https://songs.example.org', 'secret', '0.2.0').push([])


# Push batches

def test_push_batches_by_count_and_size():
    """Batches hold at most max_songs songs and about max_bytes of JSON; a larger song goes alone"""
    # GIVEN: Small songs and a large one
    small, big = {'x': 'a' * 10}, {'x': 'b' * 100}

    # WHEN: They are divided over requests
    # THEN: None has too many or too much, and the large one is on its own
    assert [len(batch) for batch in push_batches([small] * 5, max_songs=2)] == [2, 2, 1]
    assert list(push_batches([small, small, big, small], max_bytes=60)) == [[small, small], [big], [small]]
    assert list(push_batches([])) == []


def test_sync_pushes_in_batches(instance_a, server):
    """A library larger than one batch is pushed in several requests, and every song arrives"""
    # GIVEN: Two songs, and room for one in a request
    instance_a.add_song('Amazing Grace.xml')
    instance_a.add_song('What a friend we have in Jesus.xml')

    # WHEN: The computer syncs
    with patch('songsync.lib.sync.push_batches', lambda payloads: push_batches(payloads, max_songs=1)), \
            patch.object(instance_a.engine.client, 'push', wraps=instance_a.engine.client.push) as spied_push:
        report = instance_a.sync()

    # THEN: Both are sent, in two requests
    assert spied_push.call_count == 2
    assert report.count(Change.SENT_NEW) == 2
    assert len(server.songs) == 2


def test_failed_batch_keeps_earlier_batches(instance_a, server):
    """When a later batch fails, the songs of earlier batches stay recorded as sent"""
    # GIVEN: Two songs, and a server that is gone after the first
    instance_a.add_song('Amazing Grace.xml')
    instance_a.add_song('What a friend we have in Jesus.xml')
    real_push = instance_a.engine.client.push
    calls = []

    def push(songs):
        calls.append(songs)
        if len(calls) > 1:
            raise SyncError('offline')
        return real_push(songs)

    # WHEN: The computer syncs
    with patch('songsync.lib.sync.push_batches', lambda payloads: push_batches(payloads, max_songs=1)), \
            patch.object(instance_a.engine.client, 'push', side_effect=push):
        with pytest.raises(SyncError):
            instance_a.sync()

    # THEN: The first is noted as sent
    sent = [link for link in instance_a.links.get_all_objects(SongLink) if link.server_revision]
    assert len(server.songs) == 1
    assert len(sent) == 1


# Progress

def test_run_reports_progress(instance_a, instance_b):
    """A sync says how many songs it received so far, and how many it has sent of those to send"""
    # GIVEN: A computer with two songs, and one without
    from songsync.lib.sync import Stage
    instance_a.add_song('Amazing Grace.xml')
    instance_a.add_song('What a friend we have in Jesus.xml')
    sent, received = MagicMock(), MagicMock()

    # WHEN: Both sync
    instance_a.engine.run(0, sent)
    instance_b.engine.run(0, received)

    # THEN: Each says how far it is, with the number of songs to send, but not to receive
    assert [call.args for call in sent.call_args_list] == [
        (Stage.RECEIVING, 0, 0), (Stage.PREPARING, 1, 2), (Stage.PREPARING, 2, 2),
        (Stage.SENDING, 0, 2), (Stage.SENDING, 2, 2)]
    assert [call.args for call in received.call_args_list] == [
        (Stage.RECEIVING, 0, 0), (Stage.RECEIVING, 1, 0), (Stage.RECEIVING, 2, 0)]


# Reviewing local changes before they are sent

def _decide(decision, seen=None):
    """A review that makes the same decision for every song, and adds the changes it was shown to ``seen``."""
    def review(changes):
        if seen is not None:
            seen.extend(changes)
        return {change.uuid: decision for change in changes}
    return review


def test_review_shows_both_versions(instance_a, instance_b, server):
    """An edited song comes with the server's version and this computer's; a new one has no server version"""
    # GIVEN: A song that was edited, and one that is new
    song = _shared_song(instance_a, instance_b)
    instance_a.edit(song, 'Test edit', datetime(2030, 1, 1))
    instance_a.add_song('What a friend we have in Jesus.xml')
    seen = []

    # WHEN: The computer syncs, with a review
    report = instance_a.sync(_decide(Decision.SEND, seen))

    # THEN: The first has both versions, the second only its own, and both are sent
    edited, new = sorted(seen, key=lambda change: change.kind, reverse=True)
    assert (edited.kind, edited.title, edited.remote['title']) == (Change.SENT_UPDATE, 'Test edit', 'Amazing Grace')
    assert 'Test edit' in edited.local_xml and 'Test edit' not in edited.remote['openlyrics']
    assert (new.kind, new.remote) == (Change.SENT_NEW, None)
    assert edited.can_discard and new.can_discard
    assert report.count(*Change.SENT) == 2


def test_review_not_shown_without_changes(instance_a, instance_b):
    """Nothing to send: nothing to review"""
    # GIVEN: A computer without changes
    _shared_song(instance_a, instance_b)
    review = MagicMock()

    # WHEN: It syncs, with a review
    instance_a.sync(review)

    # THEN: There is none
    review.assert_not_called()


def test_discard_edit_restores_server_version(instance_a, instance_b, server):
    """A discarded edit is undone in place, never reaches the server, and is not offered again"""
    # GIVEN: A song that was edited here
    song = _shared_song(instance_a, instance_b)
    song_id, lyrics, revision = song.id, song.lyrics, server.revision
    song.lyrics = song.lyrics.replace('Amazing', 'Testing')
    instance_a.edit(song, 'Test edit', datetime(2030, 1, 1))

    # WHEN: It syncs, and the user discards the edit
    report = instance_a.sync(_decide(Decision.DISCARD))

    # THEN: The song is as on the server, which was sent nothing
    assert [(entry.kind, entry.title) for entry in report.entries] == [(Change.DISCARDED, 'Test edit')]
    assert (instance_a.song().id, instance_a.song().title, instance_a.song().lyrics) == \
        (song_id, 'Amazing Grace', lyrics)
    assert server.revision == revision
    assert not instance_a.engine.pending(instance_a.cursor)
    assert instance_a.sync().entries == instance_b.sync().entries == []


def test_discarded_song_can_be_edited_again(instance_a, instance_b):
    """After a discard, a later edit syncs as usual"""
    # GIVEN: A song of which an edit was discarded
    song = _shared_song(instance_a, instance_b)
    instance_a.edit(song, 'Test edit', datetime(2030, 1, 1))
    instance_a.sync(_decide(Decision.DISCARD))

    # WHEN: It is edited again, and both computers sync
    instance_a.edit(instance_a.song(), 'Real edit', datetime(2030, 1, 2))
    instance_a.sync(_decide(Decision.SEND))
    instance_b.sync()

    # THEN: The other computer has the new edit
    assert instance_b.titles() == ['Real edit']


def test_discard_new_song_deletes_it(instance_a, instance_b, server):
    """A discarded new song is deleted here, leaving no trace to sync"""
    # GIVEN: A new song
    _shared_song(instance_a, instance_b)
    instance_a.add_song('What a friend we have in Jesus.xml')

    # WHEN: The computer syncs, and the user discards it
    instance_a.sync(_decide(Decision.DISCARD))

    # THEN: It is deleted here, and was never sent
    assert instance_a.titles() == ['Amazing Grace']
    assert len(server.songs) == 1
    assert len(instance_a.links.get_all_objects(SongLink)) == 1
    assert instance_a.sync().entries == []


def test_discard_deletion_brings_song_back(instance_a, instance_b, server):
    """A discarded deletion restores the song under the same UUID, and it stays on the server"""
    # GIVEN: A song that was deleted here
    song = _shared_song(instance_a, instance_b)
    (song_uuid,) = server.songs
    instance_a.songs.delete_object(Song, song.id)
    seen = []

    # WHEN: The computer syncs, and the user discards that
    instance_a.sync(_decide(Decision.DISCARD, seen))

    # THEN: The song is back as the same one, and still on the server
    assert [(change.kind, change.title, change.local_xml) for change in seen] == \
        [(Change.SENT_DELETE, 'Amazing Grace', None)]
    assert instance_a.titles() == ['Amazing Grace']
    assert not server.songs[song_uuid]['deleted']
    (link,) = instance_a.links.get_all_objects(SongLink)
    assert (link.uuid, link.song_id) == (song_uuid, instance_a.song().id)
    assert instance_a.sync().entries == []


def test_held_change_is_offered_again(instance_a, instance_b, server):
    """A change held back stays here, is not sent, and the next sync offers it again"""
    # GIVEN: A song that was edited here
    song = _shared_song(instance_a, instance_b)
    revision = server.revision
    instance_a.edit(song, 'Not ready', datetime(2030, 1, 1))

    # WHEN: The computer syncs, and the user holds it back
    held = instance_a.sync(_decide(Decision.HOLD))

    # THEN: It is not sent, and the edit stays
    assert [entry.kind for entry in held.entries] == [Change.HELD]
    assert (server.revision, instance_a.titles()) == (revision, ['Not ready'])

    # WHEN: The computer syncs again, and the user sends it
    # THEN: It is sent
    assert instance_a.sync(_decide(Decision.SEND)).count(Change.SENT_UPDATE) == 1


def test_each_song_gets_its_own_decision(instance_a, server):
    """Only the songs chosen are sent; one the review leaves out is held back"""
    # GIVEN: Two new songs
    sent = instance_a.add_song('Amazing Grace.xml')
    instance_a.add_song('What a friend we have in Jesus.xml')

    # WHEN: The computer syncs, and the review only sends one
    report = instance_a.sync(lambda changes: {change.uuid: Decision.SEND for change in changes
                                              if change.title == sent.title})

    # THEN: The other is held back
    assert [song['title'] for song in server.songs.values()] == ['Amazing Grace']
    assert (report.count(Change.SENT_NEW), report.count(Change.HELD)) == (1, 1)


def test_cancelled_review_sends_nothing(instance_a, instance_b, server):
    """Cancelling keeps what was received, and sends and discards nothing"""
    # GIVEN: A song that was edited here, and a new one on the server
    song = _shared_song(instance_a, instance_b)
    instance_b.add_song('What a friend we have in Jesus.xml')
    instance_b.sync()
    revision = server.revision
    instance_a.edit(song, 'Test edit', datetime(2030, 1, 1))

    # WHEN: The computer syncs, and the user cancels the review
    report = instance_a.sync(lambda _changes: None)

    # THEN: The new song is here, and the edit is still to be sent
    assert report.cancelled
    assert [entry.kind for entry in report.entries] == [Change.RECEIVED_NEW]
    assert server.revision == revision
    assert 'Test edit' in instance_a.titles()
    assert instance_a.engine.pending(instance_a.cursor).outgoing == 1


def test_conflicts_are_not_reviewed(instance_a, instance_b):
    """A song in conflict is decided in the conflict window, not in the review"""
    # GIVEN: A song that was edited on two computers
    _make_conflict(instance_a, instance_b)
    review = MagicMock()

    # WHEN: The second syncs, with a review
    report = instance_b.sync(review)

    # THEN: It is a conflict, and not in the review
    assert len(report.conflicts) == 1
    review.assert_not_called()


def test_no_discard_when_server_lost_the_song(instance_a, instance_b, server):
    """A change cannot be discarded without a server version to go back to"""
    # GIVEN: A song that was edited here, and is not on the server any more
    song = _shared_song(instance_a, instance_b)
    instance_a.edit(song, 'Test edit', datetime(2030, 1, 1))
    server.songs.clear()
    seen = []

    # WHEN: The computer syncs, with a review
    instance_a.sync(_decide(Decision.HOLD, seen))

    # THEN: The edit cannot be discarded
    assert [change.can_discard for change in seen] == [False]


# Verse order templates of the Interactive Editor

SHORT = VerseOrder('1', 'Short', 'v1 v3')
LONG = VerseOrder('2', 'Long', 'v1 v2 v3 v1')


def test_templates_reach_the_other_computer(instance_a, instance_b):
    """New, edited and deleted templates all travel with their song"""
    # GIVEN: A song that two computers have
    _shared_song(instance_a, instance_b)

    for number, orders in enumerate(([SHORT, LONG], [SHORT._replace(name='Brief', order='v3')], []), start=1):
        # WHEN: Its templates are changed on one, and both sync
        instance_a.set_orders(orders, datetime(2030, 1, number))
        sent, received = instance_a.sync(), instance_b.sync()

        # THEN: The other one has the same
        assert sent.count(Change.SENT_UPDATE) == received.count(Change.RECEIVED_UPDATE) == 1
        assert instance_b.orders.load(instance_b.song()) == orders

        # WHEN: That one syncs again
        # THEN: Receiving them was not an edit
        assert not instance_b.sync().entries


def test_new_song_brings_its_templates(instance_a, instance_b):
    # GIVEN: A new song with a template
    instance_a.add_song('Amazing Grace.xml')
    instance_a.set_orders([SHORT], datetime(2030, 1, 1))

    # WHEN: Both computers sync
    instance_a.sync()
    instance_b.sync()

    # THEN: The other one has the template too
    assert instance_b.orders.load(instance_b.song()) == [SHORT]


def test_song_without_templates_is_sent_as_before(instance_a, server):
    """Or all songs would look different to a server that has them already"""
    # GIVEN: A song that never had a template
    song = instance_a.add_song('Amazing Grace.xml')

    # WHEN: It is synced
    instance_a.sync()

    # THEN: The server has just what OpenLP makes of it
    (stored,) = server.songs.values()
    assert stored['openlyrics'] == OpenLyrics(instance_a.songs).song_to_xml(song)


def test_older_songsync_does_not_delete_templates(instance_a, instance_b, server):
    """An older version sends songs without a word about templates"""
    # GIVEN: A song with a template on two computers
    _shared_song(instance_a, instance_b)
    instance_a.set_orders([SHORT], datetime(2030, 1, 1))
    instance_a.sync()
    instance_b.sync()

    # WHEN: One of them has an older SongSync, and edits the song
    instance_b.engine.openlyrics = OpenLyrics(instance_b.songs)
    instance_b.edit(instance_b.song(), 'New title', datetime(2030, 1, 2))
    instance_b.sync()
    (stored,) = server.songs.values()
    assert from_xml(stored['openlyrics']) is None
    instance_a.sync()

    # THEN: The other one has the edit, and still its template
    assert instance_a.titles() == ['New title']
    assert instance_a.orders.load(instance_a.song()) == [SHORT]


def test_discard_undoes_templates(instance_a, instance_b):
    """Going back to the server's version also goes for templates, when that never had any"""
    # GIVEN: A song that got a template here
    _shared_song(instance_a, instance_b)
    instance_a.set_orders([SHORT], datetime(2030, 1, 1))

    # WHEN: That is discarded in the review
    instance_a.sync(review=lambda changes: {change.uuid: Decision.DISCARD for change in changes})

    # THEN: The template is gone, and there is nothing to send any more
    assert not instance_a.orders.load(instance_a.song())
    assert not instance_a.sync().entries


@pytest.mark.parametrize('choice, expected', [(Choice.KEEP_MINE, [LONG]), (Choice.KEEP_THEIRS, [SHORT])])
def test_conflicting_templates(instance_a, instance_b, choice, expected):
    """Templates changed on two computers are a conflict of the song"""
    # GIVEN: A song that got a different template on each computer
    _shared_song(instance_a, instance_b)
    instance_a.set_orders([SHORT], datetime(2030, 1, 2))
    instance_b.set_orders([LONG], datetime(2030, 1, 1))
    instance_a.sync()
    (conflict,) = instance_b.sync().conflicts

    # WHEN: The user chooses
    instance_b.engine.resolve(conflict, choice)
    instance_a.sync()

    # THEN: Both computers have the templates of that version
    assert instance_a.orders.load(instance_a.song()) == instance_b.orders.load(instance_b.song()) == expected


def test_keeping_both_songs_keeps_both_templates(instance_a, instance_b):
    # GIVEN: A song that got a different template on each computer
    _shared_song(instance_a, instance_b)
    instance_a.set_orders([SHORT], datetime(2030, 1, 2))
    instance_b.set_orders([LONG], datetime(2030, 1, 1))
    instance_a.sync()
    (conflict,) = instance_b.sync().conflicts

    # WHEN: The user keeps both versions
    instance_b.engine.resolve(conflict, Choice.KEEP_BOTH)

    # THEN: Each has its own template
    orders = {song.title: instance_b.orders.load(song) for song in instance_b.songs.get_all_objects(Song)}
    assert orders == {'Amazing Grace': [SHORT], 'Amazing Grace (b)': [LONG]}


def test_restored_song_has_its_templates(instance_a, instance_b):
    # GIVEN: A song with a template that was deleted everywhere
    _shared_song(instance_a, instance_b)
    instance_a.set_orders([SHORT], datetime(2030, 1, 1))
    instance_a.sync()
    instance_b.sync()
    instance_a.songs.delete_object(Song, instance_a.song().id)
    instance_a.sync()
    instance_b.sync()

    # WHEN: The other computer brings it back
    (deleted,) = instance_b.engine.deleted_songs()
    instance_b.engine.restore(deleted)

    # THEN: So is its template
    assert instance_b.orders.load(instance_b.song()) == [SHORT]
