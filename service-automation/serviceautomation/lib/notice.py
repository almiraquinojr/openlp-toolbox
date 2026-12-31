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
The yellow notices above the service.
"""
from PyQt5 import QtCore, QtWidgets

from openlp.core.common.i18n import translate


class NoticeBar(QtWidgets.QFrame):
    """
    Tells the user something above the service. It is no window of its own, as that could end up on the screen the
    audience sees.
    """
    def __init__(self, service_manager, button_text, on_click, on_close=None):
        """
        It is hidden until there is something to tell.

        :param service_manager: OpenLP's service manager.
        :param button_text: What is on its button.
        :param on_click: Called when the user clicks that.
        :param on_close: Called when the user closes the notice. Without it, that is not possible.
        """
        super().__init__(service_manager)
        self.setObjectName('service_automation_notice')
        self.setStyleSheet('#service_automation_notice, #service_automation_notice QLabel, '
                           '#service_automation_notice QToolButton { background: #ffc83d; color: black; }')
        self.label = QtWidgets.QLabel(self)
        self.label.setWordWrap(True)
        # A title is no HTML
        self.label.setTextFormat(QtCore.Qt.PlainText)
        self.button = QtWidgets.QPushButton(button_text, self)
        self.button.setFocusPolicy(QtCore.Qt.NoFocus)
        self.button.clicked.connect(on_click)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(6, 4, 6, 4)
        row.addWidget(self.label, 1)
        row.addWidget(self.button)
        if on_close is not None:
            self.close_button = QtWidgets.QToolButton(self)
            self.close_button.setText('\u00d7')
            self.close_button.setToolTip(translate('ServiceAutomationPlugin', 'Close'))
            self.close_button.setAutoRaise(True)
            self.close_button.setFocusPolicy(QtCore.Qt.NoFocus)
            self.close_button.clicked.connect(on_close)
            row.addWidget(self.close_button)
        self.hide()
        self.layout_of_service = service_manager.layout
        self.layout_of_service.insertWidget(self.layout_of_service.indexOf(service_manager.service_manager_list), self)

    def remove(self):
        """
        Take it out of the service manager.
        """
        self.hide()
        self.layout_of_service.removeWidget(self)
        self.deleteLater()
