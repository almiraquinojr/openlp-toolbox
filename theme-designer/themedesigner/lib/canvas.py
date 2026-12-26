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
The canvas with a theme, which OpenLP's own display page draws, and small pictures of themes.
"""
import json
from html import escape
from pathlib import Path

from PyQt5 import QtCore, QtGui, sip

from openlp.core.common.applocation import AppLocation
from openlp.core.display.window import DisplayWindow

from .common.samples import get_state
from .common.webview import MARGIN, Canvas
from .pictures import PICTURES, as_addresses
from .screen import page_script
from .themes import FILE_KINDS, SOLID, screen_size, to_theme

WEB = Path(__file__).resolve().parent / 'web'
# What the display page needs to work in a frame without OpenLP's window around it
STAND_INS = """<script>
history.replaceState = function () {};
window.qt = {webChannelTransport: {send: function () {}}};
window.displayWatcher = {setInitialised: function () {}, pleaseRepaint: function () {}, dispatchEvent: function () {}};
</script>"""
# How long to wait for more changes before the text is measured, and for a background before a picture is taken
MEASURE_DELAY = 150
PICTURE_DELAY = 450
PICTURE_WIDTH = 480


def display_html():
    """
    OpenLP's display page, as it works in a frame.
    """
    folder = AppLocation.get_directory(AppLocation.AppDir) / 'core' / 'display' / 'html'
    base = QtCore.QUrl.fromLocalFile(str(folder)).toString()
    html = (folder / 'display.html').read_text(encoding='utf-8')
    html = html.replace('<head>', f'<head><base href="{escape(base)}/">{STAND_INS}', 1)
    # (After OpenLP's own code, which it adds to)
    return html.replace('</head>', f'<script>{page_script()}</script></head>', 1)


def get_slides(state):
    """
    The slides that the display page gets. There are always two, to show the transition.

    :param state: As from :func:`~.common.samples.get_state`.
    """
    item = state['item']
    footer = '<br>'.join(escape(str(line)) for line in item.get('footer') or [])
    texts = [escape(str(slide.get('text') or '')).replace('\n', '<br>') for slide in item.get('slides') or []]
    selected = next((index for index, slide in enumerate(item.get('slides') or []) if slide.get('selected')), 0)
    texts = texts[selected:selected + 2] or ['']
    if item.get('slides'):
        # The blocks count the slides on the page
        item['slides'] = item['slides'][selected:]
    texts *= 2
    return [{'verse': str(index), 'text': text, 'footer': footer} for index, text in enumerate(texts[:2])]


class ThemeCanvas(Canvas):
    """
    The canvas of the editor, with a theme.
    """
    # Whether the text fits, and the number of lines that do
    measured = QtCore.pyqtSignal(bool, int)
    # What OpenLP's own code to give a theme to the display page uses
    is_display = False
    set_theme = DisplayWindow.set_theme
    _fix_font_name = DisplayWindow._fix_font_name

    def __init__(self, parent):
        """
        :param parent: The window it is in.
        """
        super().__init__(parent, WEB / 'theme.html')
        self._pictures = []
        self._call('load', display_html(), *screen_size())
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(MEASURE_DELAY)
        self._timer.timeout.connect(self._measure)

    def run_in_display(self, action, *_, raw_parameters=None, **__):
        """
        What :meth:`set_theme` calls: give the theme to the page.
        """
        if action == 'setTheme':
            self._call('setTheme', json.loads(raw_parameters))

    def show_design(self, design):
        """
        Show a design.
        """
        theme = to_theme(design)
        if theme.background_type in FILE_KINDS and not theme.background_filename:
            # Not chosen yet
            theme.background_type, theme.background_color = SOLID, theme.background_border_color
        # With each change of a setting they would make the canvas slow
        pictures = vars(theme).pop(PICTURES, [])
        names = [picture['name'] for picture in pictures]
        if names != self._pictures:
            self._pictures = names
            self._call('setPictures', as_addresses(pictures))
        self.set_theme(theme)
        self._timer.start()

    def show_sample(self, sample):
        """
        :param sample: One of the keys of :func:`~.common.samples.get_samples`.
        """
        state = get_state(sample)
        self._call('setSlides', get_slides(state), state)
        self._timer.start()

    def play(self):
        """
        Show the transition.
        """
        self._call('play')

    def _measure(self):
        """
        Look whether the text fits.
        """
        self.view.page().runJavaScript('window.canvas && canvas.measure()', self._on_measured)

    def _on_measured(self, answer):
        """
        Pass on whether the text fits, or look again when it is not there yet.
        """
        if sip.isdeleted(self):
            # The page answers after the window was closed
            return
        if answer:
            self.measured.emit(answer['fits'], int(answer['lines'] or 0))
        elif self.isVisible():
            self._timer.start()


class ThemePhotographer(QtCore.QObject):
    """
    Takes small pictures of designs, one after another, without showing them.
    """
    # What was given to add(), and the picture
    taken = QtCore.pyqtSignal(object, QtGui.QPixmap)

    def __init__(self, parent, sample):
        """
        :param parent: The window that the pictures are for.
        :param sample: The sample on the pictures.
        """
        super().__init__(parent)
        self._waiting = []
        width, height = screen_size()
        self._area = QtCore.QRect(MARGIN, MARGIN, PICTURE_WIDTH, round(PICTURE_WIDTH * height / width))
        self._canvas = ThemeCanvas(parent)
        self._canvas.setWindowFlags(QtCore.Qt.WindowType.Tool)
        self._canvas.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self._canvas.resize(self._area.width() + 2 * MARGIN, self._area.height() + 2 * MARGIN)
        self._canvas._call('hideMarks')
        self._canvas.show_sample(sample)
        self._canvas.measured.connect(self._on_measured)
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(PICTURE_DELAY)
        self._timer.timeout.connect(self._take)

    def add(self, key, design):
        """
        :param key: What the picture is for.
        :param design: The design to take a picture of.
        """
        self._waiting.append((key, design))
        if len(self._waiting) == 1:
            self._canvas.show()
            self._canvas.show_design(design)

    def _on_measured(self, *_):
        """
        The design is shown. Its background can take a bit longer.
        """
        if self._waiting:
            self._timer.start()

    def _take(self):
        """
        Take the picture, and go on with the next design.
        """
        if not self._waiting:
            return
        key, _design = self._waiting.pop(0)
        self.taken.emit(key, self._canvas.view.grab(self._area))
        if self._waiting:
            self._canvas.show_design(self._waiting[0][1])
        else:
            self._canvas.hide()

    def stop(self):
        """
        Forget the pictures that were not taken yet.
        """
        self._waiting = []
        self._timer.stop()
        self._canvas.close()
