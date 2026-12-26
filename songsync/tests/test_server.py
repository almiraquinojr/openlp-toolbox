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
Tests for the SongSync test server.
"""
import base64
import importlib.util
import re
import sqlite3
import uuid
from pathlib import Path

import pytest

APP_PATH = Path(__file__).resolve().parents[1] / 'server' / 'app.py'


STRONG_TOKEN = 'k' * 32


def load_server(monkeypatch, db_path, token='', local_testing=True, overview=None, trust_proxy=False,
                admin_password='', shared_token_sync=None):
    """
    Import a fresh copy of server/app.py using the database at ``db_path``. The returned test client's ``server``
    is the imported module.
    """
    # app.py imports lyricsdiff.py, which is next to it.
    monkeypatch.syspath_prepend(str(APP_PATH.parent))
    monkeypatch.setenv('SONGSYNC_DB', str(db_path))
    monkeypatch.setenv('SONGSYNC_ADMIN_PASSWORD', admin_password)
    if shared_token_sync is None:
        monkeypatch.delenv('SONGSYNC_SHARED_TOKEN_SYNC', raising=False)
    else:
        monkeypatch.setenv('SONGSYNC_SHARED_TOKEN_SYNC', shared_token_sync)
    monkeypatch.setenv('SONGSYNC_TOKEN', token)
    monkeypatch.setenv('SONGSYNC_LOCAL_TESTING', '1' if local_testing else '')
    monkeypatch.setenv('SONGSYNC_TRUST_PROXY', '1' if trust_proxy else '')
    if overview is None:
        monkeypatch.delenv('SONGSYNC_OVERVIEW', raising=False)
    else:
        monkeypatch.setenv('SONGSYNC_OVERVIEW', overview)
    spec = importlib.util.spec_from_file_location('songsync_server_app', APP_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    client = module.app.test_client()
    client.server = module
    return client


def test_health_reports_server_id(monkeypatch, tmp_path):
    """/health includes the server id and the latest revision"""
    # GIVEN: A server with a new database
    # WHEN: Its health is asked for
    reply = load_server(monkeypatch, tmp_path / 'songs.sqlite').get('/health').get_json()

    # THEN: It has an id, and no revisions yet
    assert reply['status'] == 'ok'
    assert reply['protocol'] == 1
    assert len(reply['server_id']) == 36
    assert reply['revision'] == 0


def test_server_id_survives_restart(monkeypatch, tmp_path):
    """Restarting on the same database keeps its id"""
    # GIVEN: A server that has run before
    first = load_server(monkeypatch, tmp_path / 'songs.sqlite').get('/health').get_json()['server_id']

    # WHEN: It starts again with the same database
    second = load_server(monkeypatch, tmp_path / 'songs.sqlite').get('/health').get_json()['server_id']

    # THEN: It has the same id
    assert first == second


def test_new_database_gets_new_server_id(monkeypatch, tmp_path):
    """A new database (for example after deleting the Docker volume) gets a new id"""
    # GIVEN: A server that has run before
    first = load_server(monkeypatch, tmp_path / 'a.sqlite').get('/health').get_json()['server_id']

    # WHEN: It starts with another database
    second = load_server(monkeypatch, tmp_path / 'b.sqlite').get('/health').get_json()['server_id']

    # THEN: It has another id
    assert first != second


def test_push_records_instance(monkeypatch, tmp_path):
    """The pushing computer's name is kept with the song and the push, and returned in the changes feed"""
    # GIVEN: A song from a computer with a name
    client = load_server(monkeypatch, tmp_path / 'songs.sqlite')
    song_uuid = str(uuid.uuid4())
    song = {'uuid': song_uuid, 'title': 'Amazing Grace', 'openlyrics': '<song/>', 'base_revision': None}

    # WHEN: It is pushed, and the feed and both pages are read
    client.post('/api/songs/sync', json={'client': 'test', 'instance': 'Church', 'songs': [song]})
    changes = client.get('/api/songs/changes?since=0').get_json()
    songs_page = client.get('/').get_data(as_text=True)
    changes_page = client.get('/changes').get_data(as_text=True)

    # THEN: Each has the name of that computer
    assert changes['songs'][0]['pushed_by'] == 'Church'
    assert songs_page.count('Church') == 1
    assert changes_page.count('Church') == 1


def test_songs_and_changes_are_separate_pages(monkeypatch, tmp_path):
    """The songs page lists the songs; the changes page lists what each push did to them"""
    # GIVEN: A song that was pushed
    client = load_server(monkeypatch, tmp_path / 'songs.sqlite')
    song = {'uuid': str(uuid.uuid4()), 'title': 'Amazing Grace', 'openlyrics': '<song/>', 'base_revision': None}
    client.post('/api/songs/sync', json={'client': 'test', 'instance': 'Church', 'songs': [song]})

    # WHEN: Both pages are opened
    songs_page = client.get('/').get_data(as_text=True)
    changes_page = client.get('/changes').get_data(as_text=True)

    # THEN: One has the song, the other what was done to it, with links between them
    assert 'Amazing Grace' in songs_page and 'added 1 song' not in songs_page
    assert 'Amazing Grace' in changes_page and 'added 1 song' in changes_page
    assert 'href="/changes"' in songs_page and 'href="/"' in changes_page


def test_changes_page_goes_back_a_page_at_a_time(monkeypatch, tmp_path):
    """50 pushes a page, newest first, with a link to the older ones"""
    # GIVEN: A server with 55 pushes
    client = load_server(monkeypatch, tmp_path / 'songs.sqlite')
    for number in range(55):
        client.post('/api/songs/sync', json={'instance': f'Computer {number}', 'songs': []})

    # WHEN: The changes page is opened, and then the older ones by its link
    first = client.get('/changes?all=1').get_data(as_text=True)
    older_link = re.search(r'href="(/changes\?all=1&amp;before=\d+)"', first).group(1).replace('&amp;', '&')
    second = client.get(older_link).get_data(as_text=True)

    # THEN: The first has the last 50, and the second the other 5 without a link
    assert 'Computer 54<' in first and 'Computer 5<' in first and 'Computer 4<' not in first
    assert 'Computer 4<' in second and 'Computer 0<' in second and 'Computer 5<' not in second
    assert 'before=' not in second


def test_changes_page_needs_the_same_login(monkeypatch, tmp_path):
    # GIVEN: A server with a token
    client = load_server(monkeypatch, tmp_path / 'songs.sqlite', token=STRONG_TOKEN, local_testing=False)

    # WHEN: The changes page is opened
    # THEN: It needs a login
    assert client.get('/changes').status_code == 401
    assert client.get('/changes', headers=basic_auth(STRONG_TOKEN)).status_code == 200


def test_changes_page_is_off_with_the_overview(monkeypatch, tmp_path):
    # GIVEN: A server of which the overview is turned off
    client = load_server(monkeypatch, tmp_path / 'songs.sqlite', overview='off')

    # WHEN: The changes page is opened
    # THEN: It is not found
    assert client.get('/changes').status_code == 404


def test_old_database_gets_new_columns(monkeypatch, tmp_path):
    """A database from before instance names gets the new columns and keeps its songs"""
    # GIVEN: A database from before computers had names
    db_path = tmp_path / 'songs.sqlite'
    db = sqlite3.connect(db_path)
    db.executescript("""
        CREATE TABLE songs (uuid TEXT PRIMARY KEY, title TEXT NOT NULL, last_modified TEXT,
                            openlyrics TEXT NOT NULL, revision INTEGER NOT NULL UNIQUE, received_at TEXT NOT NULL);
        CREATE TABLE syncs (id INTEGER PRIMARY KEY AUTOINCREMENT, received_at TEXT NOT NULL, client TEXT,
                            version TEXT, song_count INTEGER NOT NULL, created INTEGER NOT NULL,
                            updated INTEGER NOT NULL, unchanged INTEGER NOT NULL, conflicts INTEGER NOT NULL);
        INSERT INTO songs VALUES ('6f1c3e4e-0000-4000-8000-000000000001', 'Old', NULL, '<song/>', 1, 'then');
    """)
    db.close()

    # WHEN: The server starts with it
    changes = load_server(monkeypatch, db_path).get('/api/songs/changes?since=0').get_json()

    # THEN: It still has its song, without the name of a computer
    assert [(song['title'], song['pushed_by']) for song in changes['songs']] == [('Old', None)]


def _push(client, song_uuid, base=None, deleted=False, title='Amazing Grace', xml='<song/>', instance='Church'):
    song = {'uuid': song_uuid, 'base_revision': base}
    if deleted:
        song['deleted'] = True
    else:
        song.update(title=title, openlyrics=xml)
    return client.post('/api/songs/sync', json={'instance': instance, 'songs': [song]}).get_json()['results'][0]


def test_health_lists_deletions(monkeypatch, tmp_path):
    # GIVEN: A new server
    # WHEN: Its health is asked for
    # THEN: It says that it can keep deletions
    assert load_server(monkeypatch, tmp_path / 's.sqlite').get('/health').get_json()['features'] == ['deletions']


def test_deletion_keeps_song_for_restoring(monkeypatch, tmp_path):
    """A deletion is a new revision; the song keeps its lyrics, and only clients asking for deletions see it"""
    # GIVEN: A song that was pushed
    client = load_server(monkeypatch, tmp_path / 's.sqlite')
    song_uuid = str(uuid.uuid4())
    _push(client, song_uuid, xml='<song>v1</song>')

    # WHEN: It is deleted
    result = _push(client, song_uuid, base=1, deleted=True, instance='Home')

    # THEN: That is a new revision, and the song keeps its lyrics
    assert (result['status'], result['revision'], result['title']) == ('updated', 2, 'Amazing Grace')
    (listed,) = client.get('/api/songs').get_json()
    assert (listed['deleted'], listed['pushed_by'], listed['title']) == (True, 'Home', 'Amazing Grace')
    assert client.get(f'/api/songs/{song_uuid}').get_data(as_text=True) == '<song>v1</song>'

    # THEN: Only a client that asks for deletions gets it
    assert client.get('/api/songs/changes?since=0').get_json()['songs'] == []
    (change,) = client.get('/api/songs/changes?since=0&include_deleted=1').get_json()['songs']
    assert change['deleted'] is True


def test_deletion_rules(monkeypatch, tmp_path):
    """Deleting needs the current revision, deleting twice changes nothing, unknown songs are ignored"""
    # GIVEN: A song that was pushed and edited
    client = load_server(monkeypatch, tmp_path / 's.sqlite')
    song_uuid = str(uuid.uuid4())
    _push(client, song_uuid)
    _push(client, song_uuid, base=1, title='Edited')

    # WHEN: It is deleted from an old version, from the last one and once more, and so is one that is not there
    # THEN: Only the deletion of the last version changes something
    assert _push(client, song_uuid, base=1, deleted=True)['status'] == 'conflict'
    assert _push(client, song_uuid, base=2, deleted=True)['status'] == 'updated'
    assert _push(client, song_uuid, base=2, deleted=True)['status'] == 'unchanged'
    unknown = _push(client, str(uuid.uuid4()), deleted=True)
    assert (unknown['status'], unknown['revision']) == ('unchanged', None)


def test_restore_by_pushing_again(monkeypatch, tmp_path):
    """Pushing a deleted song against its deletion revision brings it back"""
    # GIVEN: A song that was deleted
    client = load_server(monkeypatch, tmp_path / 's.sqlite')
    song_uuid = str(uuid.uuid4())
    _push(client, song_uuid)
    _push(client, song_uuid, base=1, deleted=True)

    # WHEN: It is pushed again, from before and after the deletion
    assert _push(client, song_uuid, base=1)['status'] == 'conflict'
    result = _push(client, song_uuid, base=2, instance='Office')

    # THEN: Only the second brings it back, as a new revision
    assert (result['status'], result['revision']) == ('updated', 3)
    (listed,) = client.get('/api/songs').get_json()
    assert (listed['deleted'], listed['pushed_by']) == (False, 'Office')
    assert len(client.get('/api/songs/changes?since=2').get_json()['songs']) == 1


def test_deletion_needs_no_lyrics_but_a_song_does(monkeypatch, tmp_path):
    # GIVEN: A new server
    client = load_server(monkeypatch, tmp_path / 's.sqlite')
    song_uuid = str(uuid.uuid4())

    # WHEN: A song without lyrics is pushed, and one that is deleted in a wrong way
    bad = client.post('/api/songs/sync', json={'songs': [{'uuid': song_uuid, 'title': 'x'}]})
    odd = client.post('/api/songs/sync', json={'songs': [{'uuid': song_uuid, 'deleted': 'yes'}]})

    # THEN: Both are refused
    assert bad.status_code == odd.status_code == 400


def basic_auth(password, user='admin'):
    return {'Authorization': 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()}


def test_refuses_to_start_without_token(monkeypatch, tmp_path):
    """Outside local testing, a server with no token would accept anyone: it does not start"""
    # GIVEN: No token, outside local testing
    with pytest.raises(SystemExit, match='SONGSYNC_TOKEN is not set'):
        # WHEN: The server starts
        # THEN: It stops with an error that says why
        load_server(monkeypatch, tmp_path / 's.sqlite', local_testing=False)


def test_refuses_to_start_with_short_token(monkeypatch, tmp_path):
    """Outside local testing, a token short enough to guess is refused"""
    # GIVEN: A token that is easy to guess, outside local testing
    with pytest.raises(SystemExit, match='shorter than 32'):
        # WHEN: The server starts
        # THEN: It stops with an error that says why
        load_server(monkeypatch, tmp_path / 's.sqlite', token='dev-token', local_testing=False)


def test_local_testing_allows_short_token(monkeypatch, tmp_path):
    """SONGSYNC_LOCAL_TESTING=1 keeps the short token of the local compose file working"""
    # GIVEN: A short token, for local testing
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token='dev-token')

    # WHEN: The songs are read with it
    # THEN: It works
    assert client.get('/api/songs', headers={'Authorization': 'Bearer dev-token'}).status_code == 200


def test_strong_token_guards_api(monkeypatch, tmp_path):
    """With a strong token the server starts, and the API needs that token"""
    # GIVEN: A server with a strong token
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False)

    # WHEN: The songs are read without a token, with a wrong one and with the right one
    # THEN: Only the last works
    assert client.get('/api/songs').status_code == 401
    assert client.get('/api/songs', headers={'Authorization': 'Bearer wrong'}).status_code == 401
    assert client.get('/api/songs', headers={'Authorization': f'Bearer {STRONG_TOKEN}'}).status_code == 200

    # WHEN: Its health is asked for
    # THEN: That needs no token
    assert client.get('/health').status_code == 200


def test_overview_asks_for_login(monkeypatch, tmp_path):
    """With a token set, the overview page makes the browser ask for a login and shows no songs"""
    # GIVEN: A server with a token, and a song
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False)
    song = {'uuid': str(uuid.uuid4()), 'title': 'Amazing Grace', 'openlyrics': '<song/>', 'base_revision': None}
    client.post('/api/songs/sync', json={'songs': [song]}, headers={'Authorization': f'Bearer {STRONG_TOKEN}'})

    # WHEN: The overview is opened without a login
    reply = client.get('/')

    # THEN: The browser is told to ask for one, and the song is not shown
    assert reply.status_code == 401
    assert reply.headers['WWW-Authenticate'].startswith('Basic ')
    assert 'Amazing Grace' not in reply.get_data(as_text=True)

    # WHEN: A wrong password is used
    # THEN: It is refused
    assert client.get('/', headers=basic_auth('wrong')).status_code == 401


def test_overview_accepts_token_as_password(monkeypatch, tmp_path):
    """The token is the login password (any user name), or a bearer token"""
    # GIVEN: A server with a token
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False)

    # WHEN: The overview is opened with the token as the password, or as itself
    # THEN: It opens
    assert client.get('/', headers=basic_auth(STRONG_TOKEN)).status_code == 200
    assert client.get('/', headers=basic_auth(STRONG_TOKEN, user='')).status_code == 200
    assert client.get('/', headers={'Authorization': f'Bearer {STRONG_TOKEN}'}).status_code == 200


def test_overview_can_be_turned_off(monkeypatch, tmp_path):
    """SONGSYNC_OVERVIEW=off hides the page, even from someone with the token"""
    # GIVEN: A server of which the overview is turned off
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False, overview='off')

    # WHEN: It is opened with the right login
    # THEN: It is not found
    assert client.get('/', headers=basic_auth(STRONG_TOKEN)).status_code == 404


def bearer(token=STRONG_TOKEN):
    return {'Authorization': f'Bearer {token}'}


def test_wrong_tokens_lock_out_the_address(monkeypatch, tmp_path):
    """After too many wrong tokens, the address is refused even with the right one, but /health still answers"""
    # GIVEN: A client that has used too many wrong tokens
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False)
    for _ in range(client.server.FAILED_AUTH_LIMIT):
        assert client.get('/api/songs', headers=bearer('wrong')).status_code == 401

    # WHEN: It uses the right one
    locked = client.get('/api/songs', headers=bearer())

    # THEN: It is refused for a while, but the health is still there
    assert locked.status_code == 429
    assert int(locked.headers['Retry-After']) == client.server.FAILED_AUTH_WINDOW
    assert client.get('/health').status_code == 200

    # WHEN: Another address uses the right one
    other = client.get('/api/songs', headers=bearer(), environ_base={'REMOTE_ADDR': '203.0.113.9'})

    # THEN: It works
    assert other.status_code == 200


def test_right_token_clears_failed_attempts(monkeypatch, tmp_path):
    """A few typing mistakes do not add up to a lockout once the right token is used"""
    # GIVEN: A client that has almost used too many wrong tokens
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False)
    for _ in range(3):
        for _ in range(client.server.FAILED_AUTH_LIMIT - 1):
            client.get('/api/songs', headers=bearer('wrong'))

        # WHEN: It uses the right one, and starts over with the wrong ones
        # THEN: The right one works each time
        assert client.get('/api/songs', headers=bearer()).status_code == 200


def test_requests_without_a_token_are_not_failed_attempts(monkeypatch, tmp_path):
    """A browser's first visit to the overview sends no login: it is not counted as a wrong token"""
    # GIVEN: A browser that opens the overview many times without a login
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False)
    for _ in range(client.server.FAILED_AUTH_LIMIT + 1):
        assert client.get('/').status_code == 401

    # WHEN: It uses the right token
    # THEN: It works
    assert client.get('/api/songs', headers=bearer()).status_code == 200


def test_request_flood_is_refused(monkeypatch, tmp_path):
    """More requests than the limit within the window get 429"""
    # GIVEN: A server that takes three requests in a while
    client = load_server(monkeypatch, tmp_path / 's.sqlite')
    monkeypatch.setattr(client.server, 'REQUEST_LIMIT', 3)

    # WHEN: There are four
    statuses = [client.get('/health').status_code for _ in range(4)]

    # THEN: The last is refused
    assert statuses == [200, 200, 200, 429]


def test_limits_use_forwarded_address_behind_proxy(monkeypatch, tmp_path):
    """Behind the proxy, each client is counted by the address the proxy forwards"""
    # GIVEN: A server behind a proxy, which takes one request in a while
    client = load_server(monkeypatch, tmp_path / 's.sqlite', trust_proxy=True)
    monkeypatch.setattr(client.server, 'REQUEST_LIMIT', 1)

    # WHEN: Two clients send requests by way of the proxy
    # THEN: Each has its own limit
    assert client.get('/health', headers={'X-Forwarded-For': '198.51.100.1'}).status_code == 200
    assert client.get('/health', headers={'X-Forwarded-For': '198.51.100.1'}).status_code == 429
    assert client.get('/health', headers={'X-Forwarded-For': '198.51.100.2'}).status_code == 200


def test_forwarded_address_ignored_without_proxy(monkeypatch, tmp_path):
    """Without SONGSYNC_TRUST_PROXY a client cannot dodge the limits by faking X-Forwarded-For"""
    # GIVEN: A server without a proxy, which takes one request in a while
    client = load_server(monkeypatch, tmp_path / 's.sqlite')
    monkeypatch.setattr(client.server, 'REQUEST_LIMIT', 1)

    # WHEN: A client pretends to be another one
    # THEN: It still has only one limit
    assert client.get('/health', headers={'X-Forwarded-For': '198.51.100.1'}).status_code == 200
    assert client.get('/health', headers={'X-Forwarded-For': '198.51.100.2'}).status_code == 429


def test_push_over_10_mb_is_refused(monkeypatch, tmp_path):
    """A request body over 10 MB gets 413; the plugin pushes in smaller batches"""
    # GIVEN: A song of 10 MB
    client = load_server(monkeypatch, tmp_path / 's.sqlite')
    song = {'uuid': str(uuid.uuid4()), 'title': 'Big', 'openlyrics': 'x' * (10 * 1024 * 1024), 'base_revision': None}

    # WHEN: It is pushed
    # THEN: It is too large
    assert client.post('/api/songs/sync', json={'songs': [song]}).status_code == 413


def test_plugin_status_checks_with_wrong_token_lock_out(monkeypatch, tmp_path):
    """
    The plugin's status check sends its token to /health too, which needs none: that must not clear the count, or
    repeated checks with a wrong token never lock out
    """
    # GIVEN: A plugin with a wrong token that has checked its server many times
    client = load_server(monkeypatch, tmp_path / 's.sqlite', token=STRONG_TOKEN, local_testing=False)
    for _ in range(client.server.FAILED_AUTH_LIMIT):
        assert client.get('/health', headers=bearer('wrong')).status_code == 200
        assert client.get('/api/songs/changes?since=0&limit=1', headers=bearer('wrong')).status_code == 401

    # WHEN: It has the right one
    # THEN: It is refused for a while
    assert client.get('/api/songs/changes?since=0&limit=1', headers=bearer()).status_code == 429
