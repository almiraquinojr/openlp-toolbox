# -*- coding: utf-8 -*-

##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008-2024 OpenLP Developers                              #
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
The settings tab for the SongSync community plugin.
"""
import html
import socket

import qtawesome as qta
from PyQt5 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib.settingstab import SettingsTab
from openlp.core.threading import ThreadWorker, run_thread

from .sync import CHECK_TIMEOUT, SERVER_ONLINE, SERVER_TOKEN_REJECTED, SyncClient, SyncError, \
    is_unencrypted_internet_url

# The server status shown next to the server settings.
STATUS_NOT_SET, STATUS_CHECKING, STATUS_ONLINE, STATUS_TOKEN_REJECTED, STATUS_OFFLINE = \
    'not set', 'checking', SERVER_ONLINE, SERVER_TOKEN_REJECTED, 'offline'
STATUS_ICONS = {
    STATUS_NOT_SET: ('mdi.circle-outline', '#9e9e9e'),
    STATUS_CHECKING: ('mdi.dots-horizontal-circle', '#9e9e9e'),
    STATUS_ONLINE: ('mdi.check-circle', '#4caf50'),
    STATUS_TOKEN_REJECTED: ('mdi.key-remove', '#f0b400'),
    STATUS_OFFLINE: ('mdi.close-circle', '#e53935'),
}
STATUS_ICON_SIZE = 16
# How long to wait after the URL or token is edited before checking again.
EDIT_DELAY_MS = 800


class CheckWorker(ThreadWorker):
    """
    Checks the server on a thread of its own.
    """
    # The check's number, the status and its details
    checked = QtCore.pyqtSignal(int, str, str)

    def __init__(self, number, client):
        """
        :param int number: The number of the check, to tell its answer from those of others.
        :param SyncClient client: The client for the server to check.
        """
        super().__init__(None)
        self.number = number
        self.client = client

    def start(self):
        """
        Check the server, and emit what was found.
        """
        try:
            status, details = self.client.check_status(), ''
        except SyncError as error:
            status, details = STATUS_OFFLINE, str(error)
        except Exception as error:
            self.log_exception('Checking the SongSync server failed')
            status, details = STATUS_OFFLINE, str(error)
        self.checked.emit(self.number, status, details)
        self.quit.emit()


class SongSyncTab(SettingsTab):
    """
    Lets the user set this computer's name, the sync server URL and the API token, and turn the checks when OpenLP
    starts and closes on or off, and shows whether the server is up and accepts the token.
    """
    def setup_ui(self):
        """
        Add the settings of the server with its status, and those of the automatic checks.
        """
        self.setObjectName('SongSyncTab')
        super(SongSyncTab, self).setup_ui()
        self.server_group_box = QtWidgets.QGroupBox(self.left_column)
        self.server_group_box.setObjectName('server_group_box')
        self.server_layout = QtWidgets.QFormLayout(self.server_group_box)
        self.instance_name_label = QtWidgets.QLabel(self.server_group_box)
        self.instance_name_edit = QtWidgets.QLineEdit(self.server_group_box)
        self.instance_name_edit.setObjectName('instance_name_edit')
        self.instance_name_edit.setMaxLength(100)
        self.server_layout.addRow(self.instance_name_label, self.instance_name_edit)
        self.instance_name_hint = QtWidgets.QLabel(self.server_group_box)
        self.instance_name_hint.setObjectName('instance_name_hint')
        self.instance_name_hint.setWordWrap(True)
        self.server_layout.addRow('', self.instance_name_hint)
        self.server_url_label = QtWidgets.QLabel(self.server_group_box)
        self.server_url_edit = QtWidgets.QLineEdit(self.server_group_box)
        self.server_url_edit.setObjectName('server_url_edit')
        self.server_layout.addRow(self.server_url_label, self.server_url_edit)
        self.unencrypted_warning = QtWidgets.QLabel(self.server_group_box)
        self.unencrypted_warning.setObjectName('unencrypted_warning')
        self.unencrypted_warning.setWordWrap(True)
        self.unencrypted_warning.setStyleSheet('color: #e53935;')
        self.unencrypted_warning.setVisible(False)
        self.server_layout.addRow('', self.unencrypted_warning)
        self.api_token_label = QtWidgets.QLabel(self.server_group_box)
        self.api_token_edit = QtWidgets.QLineEdit(self.server_group_box)
        self.api_token_edit.setObjectName('api_token_edit')
        self.api_token_edit.setEchoMode(QtWidgets.QLineEdit.Password)
        self.server_layout.addRow(self.api_token_label, self.api_token_edit)
        self.status_label = QtWidgets.QLabel(self.server_group_box)
        self.status_layout = QtWidgets.QHBoxLayout()
        self.status_icon = QtWidgets.QLabel(self.server_group_box)
        self.status_icon.setObjectName('status_icon')
        self.status_icon.setFixedSize(STATUS_ICON_SIZE, STATUS_ICON_SIZE)
        self.status_layout.addWidget(self.status_icon)
        self.status_text = QtWidgets.QLabel(self.server_group_box)
        self.status_text.setObjectName('status_text')
        self.status_layout.addWidget(self.status_text, 1)
        self.check_button = QtWidgets.QPushButton(self.server_group_box)
        self.check_button.setObjectName('check_button')
        self.status_layout.addWidget(self.check_button)
        self.server_layout.addRow(self.status_label, self.status_layout)
        self.last_sync_label = QtWidgets.QLabel(self.server_group_box)
        self.last_sync_value = QtWidgets.QLabel(self.server_group_box)
        self.last_sync_value.setObjectName('last_sync_value')
        self.server_layout.addRow(self.last_sync_label, self.last_sync_value)
        self.left_layout.addWidget(self.server_group_box)
        self.auto_group_box = QtWidgets.QGroupBox(self.left_column)
        self.auto_group_box.setObjectName('auto_group_box')
        self.auto_layout = QtWidgets.QVBoxLayout(self.auto_group_box)
        self.check_on_start_check_box = QtWidgets.QCheckBox(self.auto_group_box)
        self.check_on_start_check_box.setObjectName('check_on_start_check_box')
        self.auto_layout.addWidget(self.check_on_start_check_box)
        self.check_on_close_check_box = QtWidgets.QCheckBox(self.auto_group_box)
        self.check_on_close_check_box.setObjectName('check_on_close_check_box')
        self.auto_layout.addWidget(self.check_on_close_check_box)
        self.left_layout.addWidget(self.auto_group_box)
        self.left_layout.addStretch()
        self.right_layout.addStretch()
        self.status = None
        self._check_number = 0
        self.check_timer = QtCore.QTimer(self)
        self.check_timer.setSingleShot(True)
        self.check_timer.setInterval(EDIT_DELAY_MS)
        self.check_timer.timeout.connect(self.check_server)
        self.server_url_edit.textEdited.connect(self.check_timer.start)
        self.server_url_edit.textChanged.connect(self.update_unencrypted_warning)
        self.api_token_edit.textEdited.connect(self.check_timer.start)
        self.check_button.clicked.connect(self.check_server)

    def retranslate_ui(self):
        """
        Fill in the texts.
        """
        self.server_group_box.setTitle(translate('SongSyncPlugin.SongSyncTab', 'Sync Server'))
        self.instance_name_label.setText(translate('SongSyncPlugin.SongSyncTab', 'This computer:'))
        self.instance_name_edit.setPlaceholderText(socket.gethostname())
        self.instance_name_hint.setText(translate('SongSyncPlugin.SongSyncTab',
                                                  'A name such as Church, Home or Office. The server and other '
                                                  'computers show it next to the songs this computer sends.'))
        self.server_url_label.setText(translate('SongSyncPlugin.SongSyncTab', 'Server URL:'))
        self.server_url_edit.setPlaceholderText('https://songs.example.org')
        self.unencrypted_warning.setText(translate('SongSyncPlugin.SongSyncTab',
                                                   'This address is not encrypted (http://): the API token and the '
                                                   'songs can be read on their way over the internet. Use an '
                                                   'https:// address for a server outside your network.'))
        self.api_token_label.setText(translate('SongSyncPlugin.SongSyncTab', 'API token:'))
        self.status_label.setText(translate('SongSyncPlugin.SongSyncTab', 'Status:'))
        self.check_button.setText(translate('SongSyncPlugin.SongSyncTab', 'Check'))
        self.last_sync_label.setText(translate('SongSyncPlugin.SongSyncTab', 'Last sync:'))
        self.auto_group_box.setTitle(translate('SongSyncPlugin.SongSyncTab', 'Automatic Checks'))
        self.check_on_start_check_box.setText(translate('SongSyncPlugin.SongSyncTab',
                                                        'When OpenLP starts, offer to sync changes from the server'))
        self.check_on_close_check_box.setText(translate('SongSyncPlugin.SongSyncTab',
                                                        'When OpenLP closes, offer to sync changes from here or the '
                                                        'server'))

    def load(self):
        """
        Show what is in the settings.
        """
        self.instance_name_edit.setText(self.settings.value('songsync/instance name'))
        self.server_url_edit.setText(self.settings.value('songsync/server url'))
        self.api_token_edit.setText(self.settings.value('songsync/api token'))
        last_sync = self.settings.value('songsync/last sync')
        self.last_sync_value.setText(last_sync or translate('SongSyncPlugin.SongSyncTab', 'Never'))
        self.check_on_start_check_box.setChecked(self.settings.value('songsync/check on start'))
        self.check_on_close_check_box.setChecked(self.settings.value('songsync/check on close'))

    def update_unencrypted_warning(self):
        """Show the warning while the URL is plain http:// to a server outside the local network."""
        self.unencrypted_warning.setVisible(is_unencrypted_internet_url(self.server_url_edit.text()))

    def tab_visible(self):
        """
        The page is shown: check the server.
        """
        self.check_server()

    def check_server(self):
        """
        Check the server named in the form, as it stands and before it is saved, in a thread of its own so the
        settings stay usable while a server out of reach times out. Only the latest check's answer is shown.
        """
        self.check_timer.stop()
        self._check_number += 1
        server_url = self.server_url_edit.text().strip()
        if not server_url:
            self.show_status(STATUS_NOT_SET)
            return
        self.show_status(STATUS_CHECKING)
        from ..songsyncplugin import __version__
        client = SyncClient(server_url, self.api_token_edit.text(), __version__, timeout=CHECK_TIMEOUT)
        worker = CheckWorker(self._check_number, client)
        worker.checked.connect(self.on_status_checked)
        # An older check can still be running, and OpenLP refuses a second thread with the same name
        run_thread(worker, f'songsync-check-{self._check_number}')

    def on_status_checked(self, number, status, details):
        """
        Show the answer of a check, unless a newer one was started since.

        :param number: The number of the check.
        :param status: One of the statuses above.
        :param details: What went wrong, if anything.
        """
        if number == self._check_number:
            self.show_status(status, details)

    def show_status(self, status, details=''):
        """
        Show a status with its icon.

        :param status: One of the statuses above.
        :param details: What went wrong, for the tooltip.
        """
        self.status = status
        name, color = STATUS_ICONS[status]
        self.status_icon.setPixmap(qta.icon(name, color=color).pixmap(STATUS_ICON_SIZE, STATUS_ICON_SIZE))
        self.status_text.setText({
            STATUS_NOT_SET: translate('SongSyncPlugin.SongSyncTab', 'No server URL set'),
            STATUS_CHECKING: translate('SongSyncPlugin.SongSyncTab', 'Checking\u2026'),
            STATUS_ONLINE: translate('SongSyncPlugin.SongSyncTab', 'Connected'),
            STATUS_TOKEN_REJECTED: translate('SongSyncPlugin.SongSyncTab', 'Server is up, API token rejected'),
            STATUS_OFFLINE: translate('SongSyncPlugin.SongSyncTab', 'Server not reachable'),
        }[status])
        # Rich text, so Qt wraps a long error instead of showing it on one line wider than the screen.
        tooltip = f'<p>{html.escape(details)}</p>' if details else ''
        self.status_text.setToolTip(tooltip)
        self.status_icon.setToolTip(tooltip)
        self.check_button.setEnabled(status != STATUS_CHECKING)

    def save(self):
        """
        Save what was entered.
        """
        self.settings.setValue('songsync/instance name', self.instance_name_edit.text().strip())
        self.settings.setValue('songsync/server url', self.server_url_edit.text().strip())
        self.settings.setValue('songsync/api token', self.api_token_edit.text().strip())
        self.settings.setValue('songsync/check on start', self.check_on_start_check_box.isChecked())
        self.settings.setValue('songsync/check on close', self.check_on_close_check_box.isChecked())
