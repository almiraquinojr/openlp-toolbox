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
Tests for the connection with OBS, with a server that talks as OBS does.
"""
import asyncio
import json
import threading

import pytest
import websockets

from serviceautomation.lib import obs as obs_module
from serviceautomation.lib.obs import ObsClient, ObsError, ObsState, make_authentication

CHALLENGE = {'challenge': 'question', 'salt': 'grain'}


class FakeObs:
    """The part of OBS's WebSocket server that the plugin uses, in a thread"""
    def __init__(self, port=0):
        self.port = port
        self.scenes = ['Bottom', 'Top']
        self.asked = []
        self.is_silent = False
        self.is_streaming = False
        # What it answers to a request: the code for one that failed
        self.codes = {}
        self.sockets = set()
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self.loop.run_until_complete, args=(self.serve(),), daemon=True)
        self.thread.start()
        assert self.ready.wait(5)

    async def serve(self):
        self.stopped = asyncio.Event()
        async with websockets.serve(self.talk, '127.0.0.1', self.port) as server:
            self.port = server.sockets[0].getsockname()[1]
            self.ready.set()
            await self.stopped.wait()

    def stop(self):
        self.loop.call_soon_threadsafe(self.stopped.set)
        self.thread.join(5)

    def send_event(self, name, **data):
        message = json.dumps({'op': 5, 'd': {'eventType': name, 'eventIntent': 4, 'eventData': data}})
        for socket in self.sockets:
            asyncio.run_coroutine_threadsafe(socket.send(message), self.loop).result(5)

    async def talk(self, socket):
        await socket.send(json.dumps({'op': 0, 'd': {'rpcVersion': 1, 'authentication': CHALLENGE}}))
        identify = json.loads(await socket.recv())
        if identify['d'].get('authentication') != make_authentication('secret', **CHALLENGE):
            await socket.close(4009, 'Authentication failed.')
            return
        await socket.send(json.dumps({'op': 2, 'd': {'negotiatedRpcVersion': 1}}))
        self.sockets.add(socket)
        try:
            async for message in socket:
                await self.answer(socket, json.loads(message)['d'])
        finally:
            self.sockets.discard(socket)

    async def answer(self, socket, request):
        name, data = request['requestType'], request.get('requestData')
        code = self.codes.get(name, 100)
        answer = {'requestType': name, 'requestId': request['requestId'],
                  'requestStatus': {'result': code == 100, 'code': code}}
        if name == 'GetSceneList':
            answer['responseData'] = {'currentProgramSceneName': 'Top', 'scenes': [
                {'sceneName': scene, 'sceneIndex': index} for index, scene in enumerate(self.scenes)]}
        elif name == 'GetStreamStatus':
            answer['responseData'] = {'outputActive': self.is_streaming}
        else:
            self.asked.append((name, data))
            if self.is_silent:
                return
        await socket.send(json.dumps({'op': 7, 'd': answer}))


@pytest.fixture
def server(monkeypatch):
    """An OBS that runs."""
    monkeypatch.setattr(obs_module, 'ANSWER_SECONDS', .5)
    monkeypatch.setattr(obs_module, 'RETRY_SECONDS', .1)
    server = FakeObs()
    yield server
    server.stop()


@pytest.fixture
def client(qapp, qtbot):
    """The plugin's side, which is not connected yet."""
    client = ObsClient()
    client.answers = {}
    client.answered.connect(client.answers.__setitem__)
    yield client
    client.stop()


def connect(qtbot, client, server, password='secret', state=ObsState.Connected):
    client.start('127.0.0.1', server.port, password)
    qtbot.waitUntil(lambda: client.state == state, timeout=5000)


def ask(qtbot, client, request, data=None):
    """Send a request, and wait for how it went"""
    number = client.send(request, data)
    qtbot.waitUntil(lambda: number in client.answers, timeout=5000)
    return client.answers[number]


def test_authentication():
    # GIVEN: A password, and a challenge and a salt from OBS's documentation
    # WHEN: The answer is made
    answer = make_authentication('supersecretpassword', '+IxH4CnCiqpX1rM9scsNynZzbOe4KhDeYcTNS3PDaeY=',
                                 'lM1GncleQOaCu9lT1yeUZhFYnqhsLLP1G5lAGo3ixaI=')

    # THEN: It is what OBS expects
    assert answer == '1Ct943GAT+6YQUUX47Ia/ncufilbe6+oD6lY+5kaCu4='


def test_scenes(server, client, qtbot):
    # GIVEN: OBS
    # WHEN: The plugin connects
    connect(qtbot, client, server)

    # THEN: It has the scenes in the order in which OBS shows them
    assert client.scenes == ['Top', 'Bottom'] and client.current_scene == 'Top'

    # WHEN: A scene is added in OBS
    server.scenes.append('New')
    server.send_event('SceneListChanged')

    # THEN: The plugin has it too
    qtbot.waitUntil(lambda: client.scenes == ['New', 'Top', 'Bottom'], timeout=2000)


def test_requests(server, client, qtbot):
    # GIVEN: A connection
    connect(qtbot, client, server)

    # WHEN: Two things are asked right after each other
    client.send('SetCurrentProgramScene', {'sceneName': 'Bottom'})
    result = ask(qtbot, client, 'StartRecord')

    # THEN: OBS gets them in that order, and does them
    assert server.asked == [('SetCurrentProgramScene', {'sceneName': 'Bottom'}), ('StartRecord', {})]
    assert result is None and list(client.answers.values()) == [None, None]


@pytest.mark.parametrize('request_type, code, error', [
    ('SetCurrentProgramScene', 600, ObsError.NoScene), ('StartRecord', 500, None), ('StopRecord', 501, None),
    ('StartStream', 500, None), ('StopStream', 501, None),
    ('StopRecord', 500, ObsError.Refused), ('StartRecord', 700, ObsError.Refused)])
def test_what_obs_does_not_do(server, client, qtbot, request_type, code, error):
    # GIVEN: An OBS that does not do something
    server.codes[request_type] = code
    connect(qtbot, client, server)

    # WHEN: It is asked
    # THEN: The plugin knows why. Already recording, or not recording anymore, is as good as done.
    assert ask(qtbot, client, request_type) == error


def test_obs_that_does_not_answer(server, client, qtbot):
    # GIVEN: An OBS that hangs
    connect(qtbot, client, server)
    server.is_silent = True

    # WHEN: Something is asked
    # THEN: The plugin does not wait forever
    assert ask(qtbot, client, 'StartRecord') == ObsError.NoAnswer


def test_stream(server, client, qtbot):
    # GIVEN: An OBS that streams already
    server.is_streaming = True
    changes = []
    client.stream_changed.connect(lambda: changes.append(client.is_streaming))

    # WHEN: The plugin connects
    connect(qtbot, client, server)

    # THEN: It knows that
    qtbot.waitUntil(lambda: client.is_streaming, timeout=2000)

    # WHEN: The stream ends, and begins again
    for state, is_active in (('STOPPING', False), ('STOPPED', False), ('STARTING', False), ('STARTED', True)):
        server.send_event('StreamStateChanged', outputActive=is_active, outputState=f'OBS_WEBSOCKET_OUTPUT_{state}')

    # THEN: The plugin only tells what matters
    qtbot.waitUntil(lambda: len(changes) == 3, timeout=2000)
    assert changes == [True, False, True]

    # WHEN: The connection ends
    client.stop()

    # THEN: It is not known anymore
    assert not client.is_streaming


def test_wrong_password(server, client, qtbot):
    # GIVEN: OBS, and another password
    # WHEN: The plugin connects
    connect(qtbot, client, server, 'wrong', ObsState.WrongPassword)

    # THEN: Nothing can be asked
    assert ask(qtbot, client, 'StartRecord') == ObsError.NoAnswer and not server.asked

    # WHEN: The right one is given
    connect(qtbot, client, server)

    # THEN: It can
    assert ask(qtbot, client, 'StartRecord') is None


def test_obs_that_restarts(server, client, qtbot):
    # GIVEN: A connection
    connect(qtbot, client, server)

    # WHEN: OBS is closed
    server.stop()

    # THEN: The plugin notices, and has no scenes
    qtbot.waitUntil(lambda: client.state == ObsState.Unreachable, timeout=5000)
    assert not client.scenes and ask(qtbot, client, 'StartRecord') == ObsError.NoAnswer

    # WHEN: OBS starts again
    other = FakeObs(server.port)

    # THEN: The plugin connects by itself
    try:
        qtbot.waitUntil(lambda: client.state == ObsState.Connected, timeout=10000)
        assert ask(qtbot, client, 'StartRecord') is None
    finally:
        other.stop()


def test_without_a_connection(client, qtbot):
    # GIVEN: No address
    client.start(None, 4455, '')

    # WHEN: Something is asked
    # THEN: That does not work
    assert client.state == ObsState.NotSetUp and ask(qtbot, client, 'StartRecord') == ObsError.NoAnswer


def test_stopping_ends_the_thread(server, client, qtbot):
    # GIVEN: A connection
    def threads():
        return [thread for thread in threading.enumerate() if thread.name == 'service-automation-obs']
    before = len(threads())
    connect(qtbot, client, server)
    assert len(threads()) == before + 1

    # WHEN: It is stopped
    client.stop()

    # THEN: Its thread ends
    qtbot.waitUntil(lambda: len(threads()) == before, timeout=5000)
    assert client.state == ObsState.NotSetUp
