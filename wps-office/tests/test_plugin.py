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
Tests for the plugin: when it takes the place of OpenLP's PowerPoint controller, and gives it back.
"""
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt5 import QtGui

from openlp.core.lib.plugin import PluginStatus
from openlp.plugins.presentations.lib.messagelistener import Controller
from openlp.plugins.presentations.lib.presentationcontroller import PresentationList
from wpsoffice import wpsofficeplugin
from wpsoffice.lib import wpscontroller
from wpsoffice.wpsofficeplugin import WpsOfficePlugin, is_supported


class LiveController:
    def __init__(self):
        self.service_item = self.current_hide_mode = self.screen = None
        self.original_updates = 0
        self.preview_display = MagicMock()
        self.output_has_changed = MagicMock()

    def _capture_maindisplay(self):
        return self.screen

    def update_preview(self):
        self.original_updates += 1


@pytest.fixture
def presentations(settings, state, registry, monkeypatch, tmp_path):
    """The Presentations plugin, on Windows with only WPS Office."""
    monkeypatch.setattr('openlp.core.common.applocation.AppLocation.get_section_data_path',
                        lambda section: tmp_path / section)
    monkeypatch.setattr(wpsofficeplugin, 'is_win', lambda: True)
    monkeypatch.setattr(wpsofficeplugin, 'get_version', lambda: {'version': '3.1.7'})
    monkeypatch.setattr(wpscontroller, 'is_wps_installed', lambda: True)
    monkeypatch.setattr(wpscontroller, 'is_powerpoint_installed', lambda: False)
    plugin = SimpleNamespace(controllers={'Impress': MagicMock(), 'Powerpoint': MagicMock()}, is_active=lambda: True)
    listener = SimpleNamespace(preview_handler=Controller(False), live_handler=Controller(True))
    plugin.media_item = SimpleNamespace(message_listener=listener)
    plugin.original = plugin.controllers['Powerpoint']
    registry.register('presentation_plugin', plugin)
    registry.register('live_controller', LiveController())
    return plugin


def uses_wps(presentations):
    return isinstance(presentations.controllers['Powerpoint'], wpscontroller.WpsController)


@pytest.mark.parametrize('version, supported', [
    ('3.1.7', True), ('3.1.8.dev2', True), ('3.1.6', False), ('3.2.0', False), ('4.0.0', False), (None, False)])
def test_supported_versions(version, supported):
    # GIVEN: A version of OpenLP
    # WHEN: The plugin looks whether it can work with it
    # THEN: Only 3.1.7 and later 3.1.x are supported
    assert is_supported(version) is supported


def test_wps_is_used_before_the_presentations_plugin_initialises(presentations):
    # GIVEN: The Presentations plugin, not yet initialised
    # WHEN: The plugin is made
    WpsOfficePlugin()

    # THEN: WPS is used in the place of PowerPoint, which was not looked for
    assert uses_wps(presentations)
    assert list(presentations.controllers) == ['Impress', 'Powerpoint']
    presentations.original.is_available.assert_not_called()


@pytest.mark.parametrize('name, value', [('is_wps_installed', False), ('is_powerpoint_installed', True)])
def test_powerpoint_is_left_alone(presentations, monkeypatch, name, value):
    # GIVEN: A computer with PowerPoint, or without WPS
    monkeypatch.setattr(wpscontroller, name, lambda: value)

    # WHEN: The plugin is switched on
    WpsOfficePlugin().initialise()

    # THEN: OpenLP's own controller is still there
    assert presentations.controllers['Powerpoint'] is presentations.original


def test_other_systems_and_versions_disable_the_plugin(presentations, monkeypatch):
    # GIVEN: A computer with macOS
    monkeypatch.setattr(wpsofficeplugin, 'is_win', lambda: False)
    monkeypatch.setattr(wpsofficeplugin, 'is_linux', lambda: False)

    # WHEN: The plugin is made
    # THEN: It is disabled, and OpenLP's own controller is still there
    assert WpsOfficePlugin().status == PluginStatus.Disabled
    assert presentations.controllers['Powerpoint'] is presentations.original


def test_linux_is_supported(presentations, monkeypatch):
    # GIVEN: A computer with Linux
    monkeypatch.setattr(wpsofficeplugin, 'is_win', lambda: False)
    monkeypatch.setattr(wpsofficeplugin, 'is_linux', lambda: True)

    # WHEN: The plugin is made
    # THEN: WPS is used
    assert WpsOfficePlugin().status == PluginStatus.Active
    assert uses_wps(presentations)


def test_error_does_not_stop_openlp(presentations, monkeypatch):
    # GIVEN: An error while looking for WPS
    monkeypatch.setattr(wpscontroller, 'is_wps_installed', MagicMock(side_effect=ImportError))

    # WHEN: The plugin is made
    # THEN: It is disabled, and OpenLP's own controller is still there
    assert WpsOfficePlugin().status == PluginStatus.Disabled
    assert presentations.controllers['Powerpoint'] is presentations.original


def test_only_pywin32_modules_of_the_packaged_openlp_are_used():
    """It includes what OpenLP itself uses, unlike the source checkout these tests run with."""
    # GIVEN: The plugin's own code
    used = set()

    # WHEN: The pywin32 modules it imports are collected
    for path in Path(wpsofficeplugin.__file__).parent.rglob('*.py'):
        used |= set(re.findall(r'^\s*(?:import|from) (win32\w*|pythoncom|pywintypes)', path.read_text('utf-8'), re.M))

    # THEN: They are all in the packaged OpenLP
    assert used <= {'pywintypes', 'win32api', 'win32com', 'win32con', 'win32gui', 'win32ui'}


def test_switching_off_and_on(presentations, registry):
    # GIVEN: The plugin, switched on
    rebuild = MagicMock()
    registry.register_function('mediaitem_presentation_rebuild', rebuild)
    plugin = WpsOfficePlugin()
    plugin.initialise()
    rebuild.assert_not_called()

    # WHEN: It is switched off
    plugin.toggle_status(PluginStatus.Inactive)

    # THEN: OpenLP's own controller is back, and the list of presentations is made again
    assert presentations.controllers['Powerpoint'] is presentations.original
    assert rebuild.call_count == 1

    # WHEN: It is switched on again
    plugin.toggle_status(PluginStatus.Active)

    # THEN: WPS is used, and the list is made again
    assert uses_wps(presentations)
    assert rebuild.call_count == 2


def test_closing_openlp_keeps_the_controller(presentations):
    """OpenLP's own would start and quit WPS when the Presentations plugin is finalised."""
    # GIVEN: The plugin, switched on
    plugin = WpsOfficePlugin()
    plugin.initialise()

    # WHEN: OpenLP closes
    plugin.finalise()

    # THEN: WPS is still used
    assert uses_wps(presentations)


def test_closing_a_preview_leaves_the_same_service_item_live(presentations):
    # GIVEN: A presentation that is both in the preview and live
    plugin = WpsOfficePlugin()
    plugin.initialise()
    listener = presentations.media_item.message_listener
    preview, live = MagicMock(), MagicMock()
    listener.preview_handler.add_handler(MagicMock(**{'add_document.return_value': preview}), 'file', None, 0, 'item')
    PresentationList().add(live, 'item')

    # WHEN: The preview is closed
    listener.preview_handler.shutdown('item')

    # THEN: Only the presentation of the preview is closed
    preview.close_presentation.assert_called_once_with()
    live.close_presentation.assert_not_called()

    # WHEN: Live is closed
    listener.live_handler.shutdown('item')

    # THEN: Its presentation is closed too
    live.close_presentation.assert_called_once_with()

    # WHEN: The plugin is switched off
    plugin.toggle_status(PluginStatus.Inactive)

    # THEN: OpenLP's own way of closing is back
    assert 'shutdown' not in vars(listener.preview_handler)


@pytest.fixture
def live_panel(presentations, registry, qtbot):
    """The Live panel with a WPS presentation, whose pictures are taken by hand."""
    plugin = WpsOfficePlugin()
    plugin.initialise()
    live = registry.get('live_controller')
    live.service_item = SimpleNamespace(name='presentations')
    document = MagicMock(spec=wpscontroller.WpsDocument)
    document.get_picture_instead_of_screen.return_value = None
    presentations.media_item.message_listener.live_handler.doc = document
    yield SimpleNamespace(plugin=plugin, live=live, document=document, panel=plugin.live_panel)
    plugin.live_panel.timer.stop()
    plugin.live_panel.poll_timer.stop()


def pixmap(colour):
    picture = QtGui.QPixmap(32, 18)
    picture.fill(QtGui.QColor(colour))
    return picture


def test_live_panel_does_not_wait(live_panel):
    # GIVEN: A presentation that is live
    # WHEN: The panel is updated twice
    live_panel.live.update_preview()
    live_panel.live.update_preview()

    # THEN: OpenLP does not wait for a picture, and the plugin takes one a bit later
    assert live_panel.live.original_updates == 0
    live_panel.live.preview_display.set_single_image_data.assert_not_called()
    assert live_panel.panel.timer.isActive()


def test_live_panel_follows_a_transition(live_panel):
    # GIVEN: A live panel that is waiting for a picture
    live = live_panel.live
    live.update_preview()

    # WHEN: The screen changes once in three pictures
    for colour in ('red', 'blue', 'blue'):
        live.screen = pixmap(colour)
        live_panel.panel.take_picture()

    # THEN: Only the two that differ are shown
    assert live.preview_display.set_single_image_data.call_count == 2
    assert live_panel.panel.pictures_taken == 3


def test_live_panel_shows_the_slide_when_the_show_ended(live_panel, tmp_path):
    # GIVEN: A picture of the slide, for a show that has ended
    picture = tmp_path / 'slide1.png'
    QtGui.QPixmap(64, 36).save(str(picture))
    live_panel.document.get_picture_instead_of_screen.return_value = picture

    # WHEN: The panel asks what is on the screen
    # THEN: It gets the picture of the slide
    assert live_panel.live._capture_maindisplay().width() == 64


@pytest.mark.parametrize('item, hide_mode', [('songs', None), (None, None), ('presentations', 1)])
def test_live_panel_leaves_the_rest_to_openlp(live_panel, item, hide_mode):
    # GIVEN: A panel that is waiting for a picture, when something else goes live or the screen is hidden
    live = live_panel.live
    live.update_preview()
    live.service_item = item and SimpleNamespace(name=item)
    live.current_hide_mode = hide_mode

    # WHEN: The picture is taken
    live_panel.panel.take_picture()

    # THEN: It is not shown
    live.preview_display.set_single_image_data.assert_not_called()

    # WHEN: The panel is updated
    live.update_preview()

    # THEN: OpenLP does it, as it did before
    assert live.original_updates == 1
    assert not live_panel.panel.timer.isActive()


def test_live_panel_looks_for_changes_in_the_show(live_panel):
    """Also when OpenLP has stopped doing so."""
    # GIVEN: A presentation that is live, with the plugin looking for changes
    assert live_panel.panel.poll_timer.isActive()

    # WHEN: It looks
    live_panel.panel.poll()

    # THEN: The document tells which slide it is at
    live_panel.document.poll_slidenumber.assert_called_once_with(True, None)

    # WHEN: Something else is live
    live_panel.live.service_item = SimpleNamespace(name='songs')
    live_panel.panel.poll()

    # THEN: It is not asked again
    live_panel.document.poll_slidenumber.assert_called_once()


def test_live_panel_is_given_back(live_panel):
    # GIVEN: A live panel that the plugin has changed
    # WHEN: The plugin is switched off
    live_panel.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: The panel is OpenLP's own again, and nothing looks for changes
    assert not {'_capture_maindisplay', 'update_preview'} & set(vars(live_panel.live))
    assert not live_panel.panel.poll_timer.isActive()
