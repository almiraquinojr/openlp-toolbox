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
Does actions one after another, with the waits between them.
"""
import math
import time

from PyQt5 import QtCore

from .actions import START, Kind

TICK = 200


def starts_stream(action):
    """
    Whether an ``ItemAction`` goes on air.
    """
    return (action.kind, action.value) == (Kind.Stream, START)


class Sequence(QtCore.QObject):
    """
    Actions without a wait between them are done at once.
    """
    # Also while it waits, so that the time that is left can be shown
    changed = QtCore.pyqtSignal()
    # Everything was done, and not stopped before that
    done = QtCore.pyqtSignal()

    def __init__(self, do, parent=None):
        """
        :param do: Called with each ``ItemAction``, when it is its turn.
        :param parent: The parent object.
        """
        super().__init__(parent)
        self.do = do
        # What is still to be done
        self.actions = []
        # None while the user is asked whether the stream may start
        self.may_stream = True
        # Whether it was the turn of the stream already, while there was no answer
        self.is_stream_due = False
        self.longest = None
        self.end = 0
        self.is_busy = False
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(TICK)
        self.timer.timeout.connect(self.on_tick)

    @staticmethod
    def now():
        """
        A clock in seconds, which nobody sets. Tests replace this.
        """
        return time.monotonic()

    def start(self, actions, may_stream=True, longest=None):
        """
        Begin, instead of what it was doing.

        :param actions: A list with each ``ItemAction``.
        :param may_stream: None when the user is asked that, and answer() will tell.
        :param longest: The most seconds for each wait.
        """
        self.stop()
        self.actions = list(actions)
        while self.actions and self.actions[-1].kind == Kind.Wait:
            # For nothing
            self.actions.pop()
        self.may_stream, self.longest = may_stream, longest
        self.go_on()

    def stop(self):
        """
        Forget what is still to be done.
        """
        self.timer.stop()
        self.actions = []
        self.may_stream, self.is_stream_due = True, False
        self.changed.emit()

    def left(self):
        """
        :return: How many seconds it still waits, or None when it does not wait.
        """
        return max(math.ceil(self.end - self.now()), 0) if self.timer.isActive() else None

    def next_action(self):
        """
        :return: The ``ItemAction`` after the wait, or None.
        """
        return next((action for action in self.actions if action.kind != Kind.Wait), None)

    def go_on(self):
        """
        Do everything until the next wait.
        """
        if self.is_busy:
            return
        self.is_busy = True
        try:
            while self.actions and not self.timer.isActive():
                if self.actions[0].kind == Kind.Wait and self.is_stream_due:
                    # It is meant to begin when the stream does
                    break
                action = self.actions.pop(0)
                if action.kind == Kind.Wait:
                    seconds = int(action.value)
                    self.end = self.now() + (seconds if self.longest is None else min(seconds, self.longest))
                    self.timer.start()
                elif starts_stream(action) and self.may_stream is None:
                    self.is_stream_due = True
                elif not starts_stream(action) or self.may_stream:
                    self.do(action)
        finally:
            self.is_busy = False
        self.changed.emit()
        if not self.actions and not self.is_stream_due and not self.timer.isActive():
            self.done.emit()

    def answer(self, may_stream, start):
        """
        The user has answered whether the stream may start.

        :param may_stream: Whether it may.
        :param start: The ``ItemAction`` that starts it.
        """
        was_due, self.is_stream_due, self.may_stream = self.is_stream_due, False, may_stream
        if was_due and may_stream:
            self.do(start)
        self.go_on()

    def on_tick(self):
        """
        Look whether the wait is over.
        """
        if self.now() >= self.end:
            self.skip()
        else:
            self.changed.emit()

    def skip(self):
        """
        Do not wait any longer.
        """
        self.timer.stop()
        self.go_on()
