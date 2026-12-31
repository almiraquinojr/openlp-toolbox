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
Talks to OBS through its own WebSocket server, which is part of OBS 28 and later. See
https://github.com/obsproject/obs-websocket/blob/master/docs/generated/protocol.md
"""
import asyncio
import base64
import hashlib
import inspect
import json
import logging
import threading

from PyQt5 import QtCore
from websockets import connect
from websockets.exceptions import WebSocketException

log = logging.getLogger(__name__)

DEFAULT_PORT = 4455
# How long OBS gets for an answer, also when the connection still has to be made
ANSWER_SECONDS = 2
RETRY_SECONDS = 5
RPC_VERSION = 1
HELLO, IDENTIFY, IDENTIFIED, EVENT, REQUEST, RESPONSE = 0, 1, 2, 5, 6, 7
# The events about scene collections, scenes, and recording and streaming
SUBSCRIPTIONS = (1 << 1) | (1 << 2) | (1 << 6)
SCENE_EVENTS = {'SceneListChanged', 'SceneNameChanged', 'CurrentSceneCollectionChanged',
                'CurrentProgramSceneChanged'}
CLOSED_WRONG_PASSWORD = 4009
# OBS did already what was asked
ALREADY = {('StartRecord', 500), ('StopRecord', 501), ('StartStream', 500), ('StopStream', 501)}
# The stream ended, or did not begin
STREAM_STOPPED = 'OBS_WEBSOCKET_OUTPUT_STOPPED'
NOT_FOUND = 600


class ObsState:
    """
    How it is with the connection.
    """
    NotSetUp = 'not set up'
    Connecting = 'connecting'
    Connected = 'connected'
    WrongPassword = 'wrong password'
    Unreachable = 'unreachable'


class ObsError:
    """
    Why OBS did not do something.
    """
    NoAnswer = 'no answer'
    NoScene = 'no scene'
    Refused = 'refused'


def make_authentication(password, challenge, salt):
    """
    The password itself is not sent.
    """
    def digest(text):
        return base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
    return digest(digest(password + salt) + challenge)


class ObsClient(QtCore.QObject):
    """
    Stays connected to OBS, in a thread of its own so that OpenLP never waits for it. The signals arrive in the thread
    of OpenLP's windows.
    """
    changed = QtCore.pyqtSignal()
    # The stream began, or it ended or could not begin. ``is_streaming`` says which.
    stream_changed = QtCore.pyqtSignal()
    # The number that send() returned, and None or an ObsError
    answered = QtCore.pyqtSignal(int, object)
    # From the thread: the generation of the connection, the state, the scenes and the current one
    _told = QtCore.pyqtSignal(int, str, list, str)
    _answered = QtCore.pyqtSignal(int, int, object)
    _streamed = QtCore.pyqtSignal(int, bool, bool)

    def __init__(self):
        """
        It connects after start().
        """
        super().__init__()
        self.state = ObsState.NotSetUp
        self.scenes = []
        self.current_scene = ''
        self.is_streaming = False
        self._generation = 0
        self._number = 0
        self._link = None
        self._told.connect(self._on_told)
        self._answered.connect(self._on_answered)
        self._streamed.connect(self._on_streamed)

    def start(self, address, port, password):
        """
        Connect, and keep doing so when it does not work or OBS is closed. An existing connection is replaced.

        :param address: The name or address of the computer with OBS. Without one, there is no connection.
        :param port: The port of its server.
        :param password: Its password, or an empty text.
        """
        self.stop()
        if address:
            self.state = ObsState.Connecting
            self._link = _Link(self, self._generation, address, port, password)
        self.changed.emit()

    def stop(self):
        """
        Close the connection.
        """
        self._generation += 1
        if self._link is not None:
            self._link.close()
        self._link = None
        self.state, self.scenes, self.current_scene = ObsState.NotSetUp, [], ''
        self.is_streaming = False

    def send(self, request, data=None):
        """
        Ask OBS to do something. Requests are done one after another.

        :param request: The type of the request, such as 'StartRecord'.
        :param data: What belongs to it.
        :return: The number with which ``answered`` tells how it went. That is never before this returns.
        """
        self._number += 1
        if self._link is not None:
            self._link.send(self._number, request, data or {})
        else:
            number = self._number
            QtCore.QTimer.singleShot(0, lambda: self.answered.emit(number, ObsError.NoAnswer))
        return self._number

    def _on_told(self, generation, state, scenes, current_scene):
        """
        The thread has news. It can be of a connection that was replaced already.
        """
        if generation == self._generation:
            self.state, self.scenes, self.current_scene = state, scenes, current_scene
            if state != ObsState.Connected:
                # It is not known. OBS tells it again after connecting.
                self.is_streaming = False
            self.changed.emit()

    def _on_answered(self, generation, number, error):
        """
        The thread knows how a request went.
        """
        if generation == self._generation:
            self.answered.emit(number, error)

    def _on_streamed(self, generation, is_streaming, is_news):
        """
        The thread knows whether OBS streams.

        :param is_news: Whether that was not only asked for.
        """
        if generation == self._generation:
            self.is_streaming = is_streaming
            if is_news or is_streaming:
                self.stream_changed.emit()


class _Link:
    """
    One connection, which is made again when it is lost. Its coroutines run in a thread of its own.
    """
    def __init__(self, client, generation, address, port, password):
        """
        Start the thread.
        """
        self.client = client
        self.generation = generation
        # An IPv6 address needs the brackets
        self.url = f'ws://[{address}]:{port}' if ':' in address else f'ws://{address}:{port}'
        self.password = password
        self.socket = None
        # What waits for an answer of OBS: a future for the number of each request
        self.waiting = {}
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self._work, name='service-automation-obs', daemon=True).start()

    def close(self):
        """
        End the thread, without waiting for it.
        """
        self._call(lambda: self.task.cancel())

    def send(self, number, request, data):
        """
        Have the thread send a request.
        """
        self._call(lambda: self.requests.put_nowait((number, request, data, self.loop.time() + ANSWER_SECONDS)))

    def _call(self, function):
        try:
            self.loop.call_soon_threadsafe(function)
        except RuntimeError:
            log.warning('The connection with OBS has ended already')

    def _work(self):
        """
        What the thread does.
        """
        asyncio.set_event_loop(self.loop)
        # Before anything that _call() asks for
        self.requests = asyncio.Queue()
        self.connected, self.hurry = asyncio.Event(), asyncio.Event()
        self.task = self.loop.create_task(self._run())
        try:
            self.loop.run_until_complete(self.task)
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception('The connection with OBS stopped')
        finally:
            self.loop.close()

    async def _run(self):
        """
        Connect, again and again.
        """
        sender = self.loop.create_task(self._send_all())
        options = {'open_timeout': 2 * ANSWER_SECONDS, 'close_timeout': 1, 'ping_interval': 5, 'ping_timeout': 5}
        if 'proxy' in inspect.signature(connect.__init__).parameters:
            # OBS is on the network here. Older versions of websockets have no proxies.
            options['proxy'] = None
        try:
            while True:
                state = ObsState.Unreachable
                self.hurry.clear()
                try:
                    async with connect(self.url, **options) as self.socket:
                        await self._talk()
                except (OSError, WebSocketException, asyncio.TimeoutError, ValueError, LookupError, TypeError) as error:
                    log.info('No connection with OBS: %r', error)
                    if getattr(getattr(error, 'rcvd', None), 'code', None) == CLOSED_WRONG_PASSWORD:
                        state = ObsState.WrongPassword
                self.connected.clear()
                for future in self.waiting.values():
                    if not future.done():
                        future.set_result(None)
                self._tell(state)
                try:
                    await asyncio.wait_for(self.hurry.wait(), RETRY_SECONDS)
                except asyncio.TimeoutError:
                    pass
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)

    async def _receive(self):
        message = json.loads(await self.socket.recv())
        return message['op'], message['d']

    async def _write(self, operation, data):
        await self.socket.send(json.dumps({'op': operation, 'd': data}))

    async def _talk(self):
        """
        Sign in, and read what OBS says until the connection is lost.
        """
        _, hello = await asyncio.wait_for(self._receive(), ANSWER_SECONDS)
        identify = {'rpcVersion': RPC_VERSION, 'eventSubscriptions': SUBSCRIPTIONS}
        if hello.get('authentication'):
            identify['authentication'] = make_authentication(self.password, **hello['authentication'])
        await self._write(IDENTIFY, identify)
        operation, _ = await asyncio.wait_for(self._receive(), ANSWER_SECONDS)
        if operation != IDENTIFIED:
            raise ValueError(f'OBS answered with {operation}')
        self.connected.set()
        await self._ask_scenes()
        await self._write(REQUEST, {'requestType': 'GetStreamStatus', 'requestId': 'stream'})
        while True:
            operation, data = await self._receive()
            if operation == EVENT and data['eventType'] in SCENE_EVENTS:
                await self._ask_scenes()
            elif operation == EVENT and data['eventType'] == 'StreamStateChanged':
                # OBS tells more, such as that it is starting
                is_streaming = data['eventData']['outputActive']
                if is_streaming or data['eventData']['outputState'] == STREAM_STOPPED:
                    self.client._streamed.emit(self.generation, is_streaming, True)
            elif operation == RESPONSE and data['requestId'] == 'stream':
                is_streaming = bool((data.get('responseData') or {}).get('outputActive'))
                self.client._streamed.emit(self.generation, is_streaming, False)
            elif operation == RESPONSE and data['requestId'] == 'scenes':
                if data['requestStatus']['result']:
                    answer = data['responseData']
                    # OBS shows the last one at the top
                    self._tell(ObsState.Connected, [scene['sceneName'] for scene in reversed(answer['scenes'])],
                               answer.get('currentProgramSceneName') or '')
                else:
                    # OBS is still starting
                    await asyncio.sleep(1)
                    await self._ask_scenes()
            elif operation == RESPONSE and data['requestId'] in self.waiting:
                future = self.waiting[data['requestId']]
                if not future.done():
                    future.set_result(data['requestStatus'])

    async def _ask_scenes(self):
        await self._write(REQUEST, {'requestType': 'GetSceneList', 'requestId': 'scenes'})

    async def _send_all(self):
        """
        Send the requests, each after the answer to the one before.
        """
        while True:
            number, request, data, deadline = await self.requests.get()
            error = await self._send(str(number), request, data, deadline)
            if error:
                log.warning('OBS did not do %s: %s', request, error)
            self.client._answered.emit(self.generation, number, error)

    async def _send(self, number, request, data, deadline):
        """
        :return: None, or an ``ObsError``.
        """
        future = self.waiting[number] = self.loop.create_future()
        try:
            if not self.connected.is_set():
                # OBS may have been started since the last try
                self.hurry.set()
                await asyncio.wait_for(self.connected.wait(), max(deadline - self.loop.time(), 0))
            await self._write(REQUEST, {'requestType': request, 'requestId': number, 'requestData': data})
            status = await asyncio.wait_for(future, ANSWER_SECONDS)
        except (OSError, WebSocketException, asyncio.TimeoutError):
            return ObsError.NoAnswer
        finally:
            del self.waiting[number]
        if status is None:
            return ObsError.NoAnswer
        if status['result'] or (request, status['code']) in ALREADY:
            return None
        return ObsError.NoScene if status['code'] == NOT_FOUND else ObsError.Refused

    def _tell(self, state, scenes=(), current_scene=''):
        self.client._told.emit(self.generation, state, list(scenes), current_scene)
