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
Theme Designer community plugin.

OpenLP 3.1.x loads it from ``<data folder>/contrib/plugins/themedesigner/``, so it works with an official build
without rebuilding OpenLP. It uses relative imports so the folder can live anywhere the loader finds it.

It adds a canvas to OpenLP's own wizard for themes, with a switch between them. The themes are normal themes of OpenLP,
saved with its own code.
"""
import logging

from PyQt5 import QtCore

from openlp.core.common.i18n import translate
from openlp.core.common.settings import Settings
from openlp.core.lib.plugin import Plugin, PluginStatus, StringContent
from openlp.core.state import State
from openlp.core.version import get_version

from .lib import screen
from .lib.common.icons import icon
from .lib.common.version import is_supported
from .lib.editordialog import NewThemeDialog, ThemeEditor
from .lib.session import MODE_SETTING, WizardGuest

log = logging.getLogger(__name__)

__version__ = '0.1.0'

# Settings.value() raises KeyError for unknown keys, and State reads the status while the plugin is constructed
Settings.extend_default_settings({
    'theme_designer/status': PluginStatus.Active,
    # Whether themes open on the canvas, which is what was used last
    MODE_SETTING: False,
    'theme_designer/editor geometry': QtCore.QByteArray(),
})


class ThemeDesignerPlugin(Plugin):
    """
    Makes themes.
    """
    def __init__(self):
        """
        Create the plugin.
        """
        super().__init__('theme_designer', version=__version__)
        self.weight = -1
        self.guest = WizardGuest(ThemeEditor, NewThemeDialog)
        self.icon_path = icon('theme')
        self.icon = self.icon_path
        # The State name must match the Registry key, which RegistryBase derives from the class name
        # (ThemeDesignerPlugin -> 'theme_designer_plugin')
        State().add_service('theme_designer', self.weight, is_plugin=True)
        State().update_pre_conditions('theme_designer', self.check_pre_conditions())

    def check_pre_conditions(self):
        """
        Whether this version of OpenLP is supported.
        """
        return is_supported(get_version()['version'])

    def initialise(self):
        """
        Put the canvas next to OpenLP's own wizard.
        """
        super().initialise()
        self.guest.install()
        screen.install()
        screen.refresh(True)

    def app_startup(self):
        """
        Do so now if OpenLP did not have its wizard yet.
        """
        super().app_startup()
        self.guest.install()

    def finalise(self):
        """
        Leave OpenLP with its wizard alone.
        """
        super().finalise()
        self.guest.remove()
        screen.refresh(False)

    @staticmethod
    def about():
        """
        What Settings > Manage Plugins says about the plugin.
        """
        return translate('ThemeDesignerPlugin', '<strong>Theme Designer</strong><br />Makes and edits themes on a '
                         'canvas, and shows them as they will be on the screen. Adds areas of '
                         'your own to them, such as the Bible reference or a clock. Make or edit a theme, and choose '
                         '<em>Canvas</em> at the top right of the wizard.')

    def set_plugin_text_strings(self):
        """
        The names OpenLP shows for the plugin.
        """
        name = translate('ThemeDesignerPlugin', 'Theme Designer')
        self.text_strings[StringContent.Name] = {'singular': name, 'plural': name}
        self.text_strings[StringContent.VisibleName] = {'title': name}
