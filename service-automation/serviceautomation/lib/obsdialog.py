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
The window in which the user says where OBS is.
"""
from PyQt5 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib.ui import create_button_box

PASSWORD_SETTING = 'service_automation/obs password'


def get_password(settings):
    """
    The password for OBS. OpenLP's own way of reading fails for one that begins with {.

    :param settings: OpenLP's ``Settings``.
    """
    return str(QtCore.QSettings.value(settings, PASSWORD_SETTING, '') or '')


class ObsDialog(QtWidgets.QDialog):
    """
    Keeps it in OpenLP's settings, as it is about this computer and not about the service.
    """
    def __init__(self, parent, settings):
        """
        :param parent: The parent window.
        :param settings: OpenLP's ``Settings``.
        """
        super().__init__(parent)
        self.settings = settings
        self.setObjectName('obs_dialog')
        self.setWindowTitle(translate('ServiceAutomationPlugin', 'Set Up OBS'))
        self.use_check_box = QtWidgets.QCheckBox(translate('ServiceAutomationPlugin', 'Connect to OBS'), self)
        # Who opens this for the first time wants to
        self.use_check_box.setChecked(True)
        help_label = QtWidgets.QLabel(translate(
            'ServiceAutomationPlugin', 'In OBS, choose Tools > WebSocket Server Settings and turn the server on. '
            'Show Connect Info has the password.'), self)
        help_label.setWordWrap(True)
        self.address_edit = QtWidgets.QLineEdit(settings.value('service_automation/obs address'), self)
        self.address_edit.setToolTip(translate(
            'ServiceAutomationPlugin', 'localhost is this computer. For another one, its address in your network.'))
        self.port_spin_box = QtWidgets.QSpinBox(self)
        self.port_spin_box.setRange(1, 65535)
        self.port_spin_box.setValue(settings.value('service_automation/obs port'))
        self.password_edit = QtWidgets.QLineEdit(get_password(settings), self)
        self.password_edit.setEchoMode(QtWidgets.QLineEdit.Password)
        form = QtWidgets.QFormLayout()
        form.addRow(translate('ServiceAutomationPlugin', 'Address:'), self.address_edit)
        form.addRow(translate('ServiceAutomationPlugin', 'Port:'), self.port_spin_box)
        form.addRow(translate('ServiceAutomationPlugin', 'Password:'), self.password_edit)
        self.button_box = create_button_box(self, 'button_box', ['cancel', 'ok'])
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(self.use_check_box)
        layout.addWidget(help_label)
        layout.addLayout(form)
        layout.addWidget(self.button_box)
        self.setMinimumWidth(380)
        for widget in (self.address_edit, self.port_spin_box, self.password_edit):
            self.use_check_box.toggled.connect(widget.setEnabled)

    def accept(self):
        """
        Keep it.
        """
        self.settings.setValue('service_automation/use obs', self.use_check_box.isChecked())
        self.settings.setValue('service_automation/obs address', self.address_edit.text().strip() or 'localhost')
        self.settings.setValue('service_automation/obs port', self.port_spin_box.value())
        self.settings.setValue(PASSWORD_SETTING, self.password_edit.text())
        super().accept()
