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
The timer and the message on the stages. They are sent to the screens through OpenLP's WebSocket, and also saved, for
screens that are turned on later.
"""
import json
import logging
import time

from PyQt5 import QtCore

from openlp.core.api.websockets import WebSocketMessage, websocket_send_message

from .store import CONTROL, write_file

log = logging.getLogger(__name__)

PLUGIN = 'stage_designer'
DOWN, UP = 'down', 'up'


def tell_saved(slug):
    """
    Have the screens with a stage load it again.
    """
    websocket_send_message(WebSocketMessage(plugin=PLUGIN, key='saved', value=slug))


class StageControl(QtCore.QObject):
    """
    What the user says to the stage.
    """
    changed = QtCore.pyqtSignal()

    def __init__(self, store):
        """
        :param store: The :class:`~.store.StageStore`, which has the folder to save in.
        """
        super().__init__()
        self.store = store
        self.message = ''
        self.mode = DOWN
        self.duration = 0
        self.running = False
        # In milliseconds: what had passed when it was started last, and when that was
        self.elapsed = 0
        self.started = 0

    @staticmethod
    def now():
        """
        The time it is in milliseconds, as in JavaScript. Tests replace this.
        """
        return int(time.time() * 1000)

    def get_state(self):
        """
        What the screens are told.
        """
        return {'message': self.message, 'now': self.now(),
                'timer': {'mode': self.mode, 'duration': self.duration, 'running': self.running,
                          'elapsed': self.elapsed, 'started': self.started}}

    def publish(self):
        """
        Tell all screens.
        """
        state = self.get_state()
        try:
            folder = self.store.folder / CONTROL
            folder.mkdir(parents=True, exist_ok=True)
            write_file(folder / 'state.json', json.dumps(state))
        except OSError:
            log.exception('Could not save the timer and the message')
        websocket_send_message(WebSocketMessage(plugin=PLUGIN, key='control', value=state))
        self.changed.emit()

    def clear(self):
        """
        Forget what was left from the last time OpenLP was open.
        """
        if (self.store.folder / CONTROL).exists():
            self.publish()

    def set_message(self, text):
        """
        Show a message on the stage.

        :param text: The message, or nothing to take it away.
        """
        self.message = text.strip()[:500]
        self.publish()

    def set_timer(self, mode, duration):
        """
        A new timer, which does not run yet.

        :param int duration: In seconds, for one that counts down.
        """
        self.mode, self.duration = mode, duration if mode == DOWN else 0
        self.running, self.elapsed, self.started = False, 0, 0
        self.publish()

    def start(self):
        """
        Start the timer, or let it go on after a pause.
        """
        if not self.running:
            self.running, self.started = True, self.now()
            self.publish()

    def pause(self):
        """
        Stop the timer where it is.
        """
        if self.running:
            self.elapsed += self.now() - self.started
            self.running = False
            self.publish()

    def reset(self):
        """
        Put the timer back at its start.
        """
        self.set_timer(self.mode, self.duration)

    def add_time(self, seconds):
        """
        More or less time for the one that counts down.
        """
        self.duration = max(0, self.duration + seconds)
        self.publish()

    def seconds(self):
        """
        What the timer says: the time that is left, which is negative after its end, or the time that passed.
        """
        passed = self.elapsed + (self.now() - self.started if self.running else 0)
        if self.mode == UP:
            return passed // 1000
        return -((passed - self.duration * 1000) // 1000)
