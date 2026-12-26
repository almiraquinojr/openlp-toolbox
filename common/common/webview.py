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
Pages on this computer in Qt's web engine, and the canvas that the designers have.
"""
import json
import logging
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtWebChannel, QtWebEngineWidgets, QtWidgets

log = logging.getLogger(__name__)

Settings = QtWebEngineWidgets.QWebEngineSettings
WEB = Path(__file__).resolve().parent / 'web'
# The space around the screen on a canvas, as in marks.js
MARGIN = 24


class LocalPage(QtWebEngineWidgets.QWebEnginePage):
    """
    A page that stays where it is, and that tells what its code reports.
    """
    # The text, the line, the file, and whether it is an error
    reported = QtCore.pyqtSignal(str, int, str, bool)

    def javaScriptConsoleMessage(self, level, message, line_number, source_id):
        """
        Pass on what the code reports.
        """
        log.debug('%s:%s %s', source_id, line_number, message)
        self.reported.emit(message, line_number, source_id.rpartition('/')[2],
                           level == QtWebEngineWidgets.QWebEnginePage.ErrorMessageLevel)

    def acceptNavigationRequest(self, url, navigation_type, is_main_frame):
        """
        Only load what the plugin asks for, so a page cannot lead to another one.
        """
        return navigation_type in (self.NavigationTypeTyped, self.NavigationTypeReload) or \
            (url.isLocalFile() and url.path() == self.url().path()) or \
            (not is_main_frame and url.toString() == 'about:srcdoc')

    def createWindow(self, window_type):
        """
        Open no other windows.
        """
        return None


def local_view(parent):
    """
    A web view for pages on this computer.
    """
    view = QtWebEngineWidgets.QWebEngineView(parent)
    page = LocalPage(view)
    view.setPage(page)
    view.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.NoContextMenu)
    for name, on in ((Settings.ShowScrollBars, False), (Settings.LocalContentCanAccessFileUrls, True),
                     (Settings.JavascriptCanOpenWindows, False)):
        page.settings().setAttribute(name, on)
    # The usual smallest size is more than what is left of small text in a preview
    page.settings().setFontSize(Settings.MinimumFontSize, 0)
    page.settings().setFontSize(Settings.MinimumLogicalFontSize, 0)
    return view


def insert_script(page, name, code):
    """
    Have a page run code before its own, the next time it loads. It replaces the code that had the same name.
    """
    script = QtWebEngineWidgets.QWebEngineScript()
    script.setName(name)
    script.setInjectionPoint(QtWebEngineWidgets.QWebEngineScript.DocumentCreation)
    script.setWorldId(QtWebEngineWidgets.QWebEngineScript.MainWorld)
    script.setSourceCode(code)
    scripts = page.scripts()
    for old in scripts.findScripts(name):
        scripts.remove(old)
    scripts.insert(script)


class Bridge(QtCore.QObject):
    """
    What the canvas tells the editor window.
    """
    is_loaded = QtCore.pyqtSignal()
    was_selected = QtCore.pyqtSignal(str)
    was_placed = QtCore.pyqtSignal(str, int, int, int, int)
    was_opened = QtCore.pyqtSignal(str)

    @QtCore.pyqtSlot()
    def loaded(self):
        """
        The canvas is ready.
        """
        self.is_loaded.emit()

    @QtCore.pyqtSlot(str)
    def selected(self, box_id):
        """
        The user selected a box, or none.
        """
        self.was_selected.emit(box_id)

    @QtCore.pyqtSlot(str, int, int, int, int)
    def placed(self, box_id, x, y, w, h):
        """
        The user moved or resized a box.
        """
        self.was_placed.emit(box_id, x, y, w, h)

    @QtCore.pyqtSlot(str)
    def edit(self, box_id):
        """
        The user double-clicked a box.
        """
        self.was_opened.emit(box_id)


class Canvas(QtWidgets.QWidget):
    """
    The canvas of an editor: a page that has ``window.canvas``, and the marks of ``web/marks.js`` to select, move and
    resize what is on it. What it is asked before it has loaded is done after that.
    """
    def __init__(self, parent, path):
        """
        :param Path path: The page.
        """
        super().__init__(parent)
        self.view = local_view(self)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.bridge = Bridge(self)
        self.bridge.is_loaded.connect(self._on_loaded)
        self.channel = QtWebChannel.QWebChannel(self)
        self.channel.registerObject('bridge', self.bridge)
        page = self.view.page()
        page.setWebChannel(self.channel)
        page.setBackgroundColor(QtGui.QColor('#404040'))
        # (Not in the pages themselves, as this can be in another folder)
        for name in ('stage', 'marks'):
            insert_script(page, name, (WEB / f'{name}.js').read_text(encoding='utf-8'))
        style = '\n'.join((WEB / f'{name}.css').read_text(encoding='utf-8') for name in ('stage', 'marks'))
        insert_script(page, 'style', f'window.STYLE = {json.dumps(style)};')
        self.is_ready = False
        self._waiting = []
        self.view.load(QtCore.QUrl.fromLocalFile(str(path)))

    def _on_loaded(self):
        """
        Do what was asked before the page was ready.
        """
        self.is_ready = True
        for code in self._waiting:
            self.view.page().runJavaScript(code)
        self._waiting = []

    def _call(self, name, *values):
        """
        Call a function of the page.
        """
        code = f'canvas.{name}({", ".join(json.dumps(value, default=str) for value in values)})'
        if self.is_ready:
            self.view.page().runJavaScript(code)
        else:
            self._waiting.append(code)

    def select(self, box_id):
        """
        Mark a box as selected.
        """
        self._call('select', box_id)

    def set_snap(self, is_on):
        """
        Turn snapping on or off.
        """
        self._call('setSnap', is_on)
