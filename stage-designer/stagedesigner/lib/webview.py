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

from PyQt5 import QtCore, QtGui, QtWebEngineWidgets, QtWidgets

from .common.samples import BIBLE, OTHER, SONG, get_state
from .common.webview import Canvas, insert_script, local_view
from .store import IMAGES, WEB

# The width of the screen that a preview is of. The web engine makes a page at most four times as small
SCREEN_WIDTH = 1920
SMALLEST_WIDTH = 480
# How long a stage gets to load what it needs, before its picture is taken
PICTURE_DELAY = 450
PICTURE_TIMEOUT = 5000
# Tried one after another, until the stage shows something
PICTURE_SAMPLES = SONG, BIBLE, OTHER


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
        self.view = local_view(self)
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
        :param dict state: As from :func:`~.common.samples.get_state`.
        """
        self._state = state
        self._insert_script()
        self.page.runJavaScript(f'window.stagePreview && stagePreview.set({json.dumps(state, default=str)})')

    def _insert_script(self):
        """
        What the page gets before its own code, the next time it loads.
        """
        code = (WEB / 'preview.js').read_text(encoding='utf-8').rstrip()
        insert_script(self.page, 'preview', f'{code}({json.dumps(self._state, default=str)});')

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


class StageCanvas(Canvas):
    """
    The canvas of the editor, with a stage.
    """
    def __init__(self, parent, images_folder):
        """
        :param Path images_folder: The folder that has the stage's ``images`` folder.
        """
        super().__init__(parent, WEB / 'editor.html')
        self.images = QtCore.QUrl.fromLocalFile(str(images_folder / IMAGES)).toString() + '/'

    def set_design(self, design, shape):
        """
        Show a design.

        :param design: The design.
        :param shape: LANDSCAPE or PORTRAIT.
        """
        self._call('setDesign', design, shape, self.images)

    def set_state(self, state):
        """
        Show what is live, as from :func:`~.common.samples.get_state`.
        """
        self._call('setState', state)
