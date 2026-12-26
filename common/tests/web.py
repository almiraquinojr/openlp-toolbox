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
Helpers to look into a page in a test.
"""
import json
import time

from PyQt5 import QtCore, QtGui, QtWidgets


def until(condition, seconds=8):
    """
    Wait until something is true.

    :return: What the condition returned last.
    """
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 20)
        value = condition()
        if value or time.monotonic() > end:
            return value


def show_hidden(widget):
    """
    Have a window work as if it is shown, without it being on the screen.
    """
    widget.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
    widget.show()


def js(page, code):
    """
    The value of JavaScript in a page.
    """
    answers = []
    page.runJavaScript(f'JSON.stringify({code})', answers.append)
    until(lambda: answers)
    return json.loads(answers[0]) if answers and answers[0] else None


def mouse(view, kind, x, y, modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
    """
    Move or click in a web view.

    :param str kind: 'press', 'move', 'release' or 'double'.
    """
    target = view.focusProxy()
    point = QtCore.QPointF(x, y)
    left, none = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
    event_type = {'press': QtCore.QEvent.MouseButtonPress, 'move': QtCore.QEvent.MouseMove,
                  'release': QtCore.QEvent.MouseButtonRelease, 'double': QtCore.QEvent.MouseButtonDblClick}[kind]
    event = QtGui.QMouseEvent(event_type, point, QtCore.QPointF(target.mapToGlobal(point.toPoint())),
                              none if kind == 'move' else left, none if kind == 'release' else left, modifiers)
    QtWidgets.QApplication.sendEvent(target, event)


def press_key(view, key, text='', modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(view.focusProxy(), QtGui.QKeyEvent(kind, key, modifiers, text))
