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
Test fixtures for the Theme Designer plugin.
"""
from pathlib import Path

import pytest
from openlp_fixtures import *  # noqa: F401, F403
from PyQt5 import QtCore, QtGui, QtWebEngineWidgets, QtWidgets

from openlp.core.common.applocation import AppLocation
from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList
from openlp.core.display.webengine import WebViewSchemes, init_webview_custom_schemes
from openlp.core.lib.theme import Theme
from openlp.core.ui.thememanager import ThemeManager

# As OpenLP does before there is an application. The display page gets images with this
init_webview_custom_schemes()


def make_image(path, color='#204060'):
    """
    Write a picture of one colour.
    """
    image = QtGui.QImage(64, 36, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(color))
    assert image.save(str(path))
    return path


@pytest.fixture
def manager(settings, qtbot, tmp_path, monkeypatch):
    """
    OpenLP's own theme manager, with the themes "Plain", which is the default, and "Sunset", which has an image.

    ``manager.pictured`` has the themes that OpenLP was asked to make a picture of.
    """
    monkeypatch.setattr(ScreenList().current, 'geometry', QtCore.QRect(0, 0, 1920, 1080))
    monkeypatch.setattr(ScreenList().current, 'custom_geometry', None)
    monkeypatch.setattr(AppLocation, 'get_section_data_path', lambda section: tmp_path / section)
    monkeypatch.setattr(AppLocation, 'get_files', lambda section, extension: [
        path.relative_to(tmp_path / section) for path in sorted((tmp_path / section).glob('*/*.json'))])
    settings.setValue('themes/global theme', 'Plain')
    WebViewSchemes().get_scheme('openlp-library').init_handler(QtWebEngineWidgets.QWebEngineProfile.defaultProfile())
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    Registry().register('main_window', window)
    manager = ThemeManager(window)
    manager.bootstrap_initialise()
    manager.pictured = []

    def update_preview_images(names):
        manager.pictured.extend(names)
        for name in names:
            make_image(manager.theme_path / f'{name}.png')
        manager.load_themes()
    monkeypatch.setattr(manager, 'update_preview_images', update_preview_images)
    for name, file in (('Plain', None), ('Sunset', make_image(tmp_path / 'sunset.png', '#c05020'))):
        theme = Theme()
        theme.theme_name = name
        if file:
            theme.background_type, theme.background_source = 'image', file
            theme.background_filename = manager.theme_path / name / file.name
            theme.font_main_name, theme.font_main_size = 'Georgia', 52
        manager.save_theme(theme)
        make_image(manager.theme_path / f'{name}.png')
    manager.load_themes()
    return manager


@pytest.fixture
def errors(monkeypatch):
    """The messages of errors that the user got."""
    from themedesigner.lib import editordialog, session
    from openlp.core.ui import thememanager
    texts = []

    def show(title=None, message=None, parent=None, question=False):
        texts.append(message)
    for module in (session, editordialog, thememanager):
        monkeypatch.setattr(module, 'critical_error_message_box', show)
    return texts


@pytest.fixture
def picture(tmp_path):
    """A picture somewhere on the computer."""
    folder = tmp_path / 'pictures'
    folder.mkdir()
    return Path(make_image(folder / 'sea.png', '#1040a0'))
