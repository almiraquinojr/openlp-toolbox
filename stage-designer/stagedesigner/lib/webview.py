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
The web views of the plugin: previews of stages, small pictures of them, and the canvas of the editor.
"""
import json
import logging

from PyQt5 import QtCore, QtGui, QtWebChannel, QtWebEngineWidgets, QtWidgets

from .samples import BIBLE, OTHER, SONG, get_state
from .store import IMAGES, WEB

log = logging.getLogger(__name__)

Settings = QtWebEngineWidgets.QWebEngineSettings
# The width of the screen that a preview is of. The web engine makes a page at most four times as small
SCREEN_WIDTH = 1920
SMALLEST_WIDTH = 480
# How long a stage gets to load what it needs, before its picture is taken
PICTURE_DELAY = 450
PICTURE_TIMEOUT = 5000
# Tried one after another, until the stage shows something
PICTURE_SAMPLES = SONG, BIBLE, OTHER


class StagePage(QtWebEngineWidgets.QWebEnginePage):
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
        Only load what the plugin asks for, so a stage cannot lead to another page.
        """
        return navigation_type in (self.NavigationTypeTyped, self.NavigationTypeReload) or \
            (url.isLocalFile() and url.path() == self.url().path())

    def createWindow(self, window_type):
        """
        Open no other windows.
        """
        return None


def _local_view(parent):
    """
    A web view for pages on this computer.
    """
    view = QtWebEngineWidgets.QWebEngineView(parent)
    page = StagePage(view)
    view.setPage(page)
    view.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.NoContextMenu)
    for name, on in ((Settings.ShowScrollBars, False), (Settings.LocalContentCanAccessFileUrls, True),
                     (Settings.JavascriptCanOpenWindows, False)):
        page.settings().setAttribute(name, on)
    # The usual smallest size is more than what is left of small text in a preview
    page.settings().setFontSize(Settings.MinimumFontSize, 0)
    page.settings().setFontSize(Settings.MinimumLogicalFontSize, 0)
    return view


class PreviewView(QtWidgets.QWidget):
    """
    A stage as it is on a screen of 1920 pixels wide, with a sample or what is live. The widget keeps its shape.
    """
    def __init__(self, parent=None, is_portrait=False):
        """
        :param parent: The widget it is in.
        :param is_portrait: Whether it is of a tall screen.
        """
        super().__init__(parent)
        self.ratio = 9 / 16 if is_portrait else 16 / 9
        self.is_portrait = is_portrait
        self.view = _local_view(self)
        self.page = self.view.page()
        self.page.setBackgroundColor(QtGui.QColor('#000000'))
        self._state = None
        self._path = None
        if not is_portrait:
            self.setMinimumSize(SMALLEST_WIDTH, SMALLEST_WIDTH * 9 // 16)

    def resizeEvent(self, event):
        """
        Keep the shape of the screen, and show all of it.
        """
        super().resizeEvent(event)
        width = min(self.width(), int(self.height() * self.ratio))
        height = round(width / self.ratio)
        self.view.setGeometry((self.width() - width) // 2, (self.height() - height) // 2, width, height)
        self.view.setZoomFactor(max(.25, width / (SCREEN_WIDTH / (1 if not self.is_portrait else 16 / 9))))

    def set_state(self, state):
        """
        :param dict state: As from :func:`~.samples.get_state`.
        """
        self._state = state
        self._insert_script()
        self.page.runJavaScript(f'window.stagePreview && stagePreview.set({json.dumps(state, default=str)})')

    def _insert_script(self):
        """
        What the page gets before its own code, the next time it loads.
        """
        script = QtWebEngineWidgets.QWebEngineScript()
        script.setName('preview')
        script.setInjectionPoint(QtWebEngineWidgets.QWebEngineScript.DocumentCreation)
        script.setWorldId(QtWebEngineWidgets.QWebEngineScript.MainWorld)
        code = (WEB / 'preview.js').read_text(encoding='utf-8').rstrip()
        script.setSourceCode(f'{code}({json.dumps(self._state, default=str)});')
        scripts = self.page.scripts()
        for old in scripts.findScripts('preview'):
            scripts.remove(old)
        scripts.insert(script)

    def show_stage(self, path):
        """
        :param Path path: The page of a stage. Needs a state first.
        """
        self._path = path
        self.view.load(QtCore.QUrl.fromLocalFile(str(path)))

    def reload(self):
        """
        Load the stage again, with files that were changed.
        """
        if self._path:
            self.page.triggerAction(QtWebEngineWidgets.QWebEnginePage.ReloadAndBypassCache)

    def clear(self):
        """
        Show nothing.
        """
        self._path = None
        self.view.setHtml('')


class Photographer(QtCore.QObject):
    """
    Takes small pictures of stages, one after another, without showing them.
    """
    # What was given to add(), the picture, and the sample that is on it
    taken = QtCore.pyqtSignal(object, QtGui.QPixmap, str)

    def __init__(self, parent):
        """
        The web view is only made when it is needed.

        :param parent: The window that the pictures are for.
        """
        super().__init__(parent)
        self._waiting = []
        self._current = None
        self._preview = None
        self._samples = []
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._take)

    def add(self, key, path):
        """
        :param key: What the picture is for.
        :param Path path: The page of the stage.
        """
        self._waiting.append((key, path))
        if self._current is None:
            self._next()

    def _next(self):
        """
        Load the next stage that waits.
        """
        if not self._waiting:
            self._current = None
            if self._preview:
                self._preview.hide()
            return
        if self._preview is None:
            self._preview = PreviewView(self.parent())
            self._preview.setWindowFlags(QtCore.Qt.WindowType.Tool)
            self._preview.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
            self._preview.resize(SMALLEST_WIDTH, SMALLEST_WIDTH * 9 // 16)
            self._preview.view.loadFinished.connect(self._on_loaded)
        self._current, path = self._waiting.pop(0)
        self._samples = list(PICTURE_SAMPLES)
        self._preview.show()
        self._preview.set_state(get_state(self._samples[0]))
        self._preview.show_stage(path)
        # In case it never finishes
        self._timer.start(PICTURE_TIMEOUT)

    def _on_loaded(self):
        """
        Give the stage some time to show its data.
        """
        if self._current is not None:
            self._timer.start(PICTURE_DELAY)

    def _take(self):
        """
        Look whether the stage shows any text.
        """
        self._preview.page.runJavaScript('document.body.innerText.trim().length', self._on_text)

    def _on_text(self, length):
        """
        Take the picture, unless the stage shows nothing. It can be one for something else, such as Bible verses.
        """
        if self._current is None:
            return
        if not length and len(self._samples) > 1:
            self._samples.pop(0)
            self._preview.set_state(get_state(self._samples[0]))
            self._timer.start(PICTURE_DELAY)
            return
        key, self._current = self._current, None
        self.taken.emit(key, self._preview.view.grab(), self._samples[0] if length else PICTURE_SAMPLES[0])
        self._next()

    def stop(self):
        """
        Forget the pictures that were not taken yet.
        """
        self._waiting = []
        self._timer.stop()
        self._current = None
        if self._preview:
            self._preview.close()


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
    def selected(self, block_id):
        """
        The user selected a block, or none.
        """
        self.was_selected.emit(block_id)

    @QtCore.pyqtSlot(str, int, int, int, int)
    def placed(self, block_id, x, y, w, h):
        """
        The user moved or resized a block.
        """
        self.was_placed.emit(block_id, x, y, w, h)

    @QtCore.pyqtSlot(str)
    def edit(self, block_id):
        """
        The user double-clicked a block.
        """
        self.was_opened.emit(block_id)


class Canvas(QtWidgets.QWidget):
    """
    The canvas of the editor. What it is asked before it has loaded is done after that.
    """
    def __init__(self, parent, images_folder):
        """
        :param Path images_folder: The folder that has the stage's ``images`` folder.
        """
        super().__init__(parent)
        self.view = _local_view(self)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.images = QtCore.QUrl.fromLocalFile(str(images_folder / IMAGES)).toString() + '/'
        self.bridge = Bridge(self)
        self.bridge.is_loaded.connect(self._on_loaded)
        self.channel = QtWebChannel.QWebChannel(self)
        self.channel.registerObject('bridge', self.bridge)
        self.view.page().setWebChannel(self.channel)
        self.view.page().setBackgroundColor(QtGui.QColor('#404040'))
        self.is_ready = False
        self._waiting = []
        self.view.load(QtCore.QUrl.fromLocalFile(str(WEB / 'editor.html')))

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

    def set_design(self, design, shape):
        """
        Show a design.

        :param design: The design.
        :param shape: LANDSCAPE or PORTRAIT.
        """
        self._call('setDesign', design, shape, self.images)

    def set_state(self, state):
        """
        Show what is live, as from :func:`~.samples.get_state`.
        """
        self._call('setState', state)

    def select(self, block_id):
        """
        Mark a block as selected.
        """
        self._call('select', block_id)

    def set_snap(self, is_on):
        """
        Turn snapping on or off.
        """
        self._call('setSnap', is_on)
