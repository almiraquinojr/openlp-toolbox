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
Stage Designer community plugin.

OpenLP 3.1.x loads it from ``<data folder>/contrib/plugins/stagedesigner/``, so it works with an official build
without rebuilding OpenLP. It uses relative imports so the folder can live anywhere the loader finds it.

OpenLP shows web pages from its ``stages`` folder to browsers on the network. This plugin makes those pages on a canvas
and has an editor for their code.
"""
import logging
import re

from PyQt5 import QtCore

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.common.settings import Settings
from openlp.core.lib.plugin import Plugin, PluginStatus, StringContent
from openlp.core.lib.ui import create_action
from openlp.core.state import State
from openlp.core.version import get_version

from .lib.control import StageControl
from .lib.controldialog import ControlDialog
from .lib.icons import icon
from .lib.managerdialog import ManagerDialog
from .lib.store import StageStore

log = logging.getLogger(__name__)

__version__ = '0.1.0'

# The 3.1.x releases this plugin was written for: 3.1.7 and later
SUPPORTED_SERIES = (3, 1)
FIRST_SUPPORTED_PATCH = 7

# Settings.value() raises KeyError for unknown keys, and State reads the status while the plugin is constructed
Settings.extend_default_settings({
    'stage_designer/status': PluginStatus.Active,
    'stage_designer/editor geometry': QtCore.QByteArray(),
    'stage_designer/code geometry': QtCore.QByteArray(),
    'shortcuts/toolsStageDesigner': [],
    'shortcuts/toolsStageControl': [],
})


def is_supported(version):
    """
    Whether the plugin supports an OpenLP version.

    :param version: The version, such as '3.1.7' or '3.1.8.dev2'.
    """
    match = re.match(r'(\d+)\.(\d+)\.(\d+)', version or '')
    if not match:
        return False
    major, minor, patch = (int(number) for number in match.groups())
    return (major, minor) == SUPPORTED_SERIES and patch >= FIRST_SUPPORTED_PATCH


class CloseGuard(QtCore.QObject):
    """
    Asks whether OpenLP's window can close, before OpenLP itself does.
    """
    def __init__(self, can_close):
        """
        :param can_close: Returns whether the window can close.
        """
        super().__init__()
        self.can_close = can_close

    def eventFilter(self, watched, event):
        """
        Stop the window from closing when the user wants to stay.
        """
        if event.type() == QtCore.QEvent.Type.Close and not self.can_close():
            event.ignore()
            return True
        return False


class StageDesignerPlugin(Plugin):
    """
    Makes stage views.
    """
    def __init__(self):
        """
        Create the plugin. Its windows are made when they are opened.
        """
        super().__init__('stage_designer', version=__version__)
        self.weight = -1
        self.store = StageStore()
        self.control = None
        self.manager_dialog = None
        self.control_dialog = None
        self.tools_actions = []
        self._is_connected = False
        self.close_guard = CloseGuard(self.can_close)
        self.icon_path = icon('stage')
        self.icon = self.icon_path
        # The State name must match the Registry key, which RegistryBase derives from the class name
        # (StageDesignerPlugin -> 'stage_designer_plugin')
        State().add_service('stage_designer', self.weight, is_plugin=True)
        State().update_pre_conditions('stage_designer', self.check_pre_conditions())

    def check_pre_conditions(self):
        """
        Whether this version of OpenLP is supported.
        """
        return is_supported(get_version()['version'])

    def initialise(self):
        """
        Update the pages of the stages, and show the menu.
        """
        super().initialise()
        if self.control is None:
            self.control = StageControl(self.store)
        self.store.refresh_pages()
        self.control.clear()
        self._connect(True)
        for action in self.tools_actions:
            action.setVisible(True)

    def finalise(self):
        """
        Close the windows and hide the menu.
        """
        super().finalise()
        self._connect(False)
        for action in self.tools_actions:
            action.setVisible(False)
        for dialog in (self.control_dialog, self.manager_dialog):
            if dialog:
                dialog.close()

    def _connect(self, is_on):
        """
        Follow what is live, for the previews of that, and ask about changes before OpenLP closes.
        """
        if is_on == self._is_connected:
            return
        self._is_connected = is_on
        for signal in (Registry().get('live_controller').slidecontroller_changed,
                       Registry().get('service_manager').servicemanager_changed):
            if is_on:
                signal.connect(self.on_live_changed)
            else:
                signal.disconnect(self.on_live_changed)
        if is_on:
            self.main_window.installEventFilter(self.close_guard)
        else:
            self.main_window.removeEventFilter(self.close_guard)

    def on_live_changed(self, *_):
        """
        Show it in the previews of what is live.
        """
        if self.manager_dialog:
            self.manager_dialog.on_live_changed()

    def can_close(self):
        """
        Let the user save the stages, before OpenLP closes.
        """
        return self.manager_dialog is None or self.manager_dialog.close_editors()

    def add_tools_menu_item(self, tools_menu):
        """
        Add the plugin's windows to the "Tools" menu.
        """
        for name, text, icon_name, slot in (
                ('toolsStageDesigner', translate('StageDesignerPlugin', 'Stage &Designer...'), 'stage',
                 self.show_manager),
                ('toolsStageControl', translate('StageDesignerPlugin', 'Stage &Control...'), 'control',
                 self.show_control)):
            action = create_action(tools_menu, name, text=text, icon=icon(icon_name), visible=False,
                                   can_shortcuts=True, triggers=slot)
            tools_menu.addAction(action)
            self.tools_actions.append(action)

    def show_manager(self, *_):
        """
        Open the window with all stages.
        """
        if self.manager_dialog is None:
            self.manager_dialog = ManagerDialog(self.main_window, self.store)
            self.manager_dialog.control_wanted.connect(self.show_control)
        self._show(self.manager_dialog)

    def show_control(self, *_):
        """
        Open the window for the message and the timer.
        """
        if self.control_dialog is None:
            self.control_dialog = ControlDialog(self.main_window, self.control)
        self._show(self.control_dialog)

    @staticmethod
    def _show(dialog):
        """
        Open a window, or bring it to the front.
        """
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    @staticmethod
    def about():
        """
        What Settings > Manage Plugins says about the plugin.
        """
        return translate('StageDesignerPlugin', '<strong>Stage Designer</strong><br />Makes stage views on a canvas: '
                         'for the band, the speaker or a stream. Choose <em>Tools &gt; Stage Designer</em>. Send a '
                         'message or a timer to the stage with <em>Tools &gt; Stage Control</em>.')

    def set_plugin_text_strings(self):
        """
        The names OpenLP shows for the plugin.
        """
        name = translate('StageDesignerPlugin', 'Stage Designer')
        self.text_strings[StringContent.Name] = {'singular': name, 'plural': name}
        self.text_strings[StringContent.VisibleName] = {'title': name}
