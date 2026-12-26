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
The window for the message and the timer on the stages.
"""
from PyQt5 import QtCore, QtWidgets

from .control import DOWN, UP
from .common.icons import icon
from .panel import tr


def as_time(seconds):
    """
    Such as 4:05, 1:04:05, or -0:10 after the end.
    """
    minutes, rest = divmod(abs(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    text = f'{hours}:{minutes:02}:{rest:02}' if hours else f'{minutes}:{rest:02}'
    return '-' + text if seconds < 0 else text


class ControlDialog(QtWidgets.QDialog):
    """
    Stays open next to OpenLP's own window.
    """
    def __init__(self, parent, control):
        """
        :param StageControl control: What the screens show.
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.control = control
        self.setObjectName('stage_control')
        self.setWindowTitle(tr('Stage Control'))
        self.setWindowIcon(icon('control'))
        layout = QtWidgets.QVBoxLayout(self)
        group = QtWidgets.QGroupBox(tr('Message to the Stage'))
        box = QtWidgets.QVBoxLayout(group)
        self.message_edit = QtWidgets.QPlainTextEdit(control.message)
        self.message_edit.setFixedHeight(64)
        self.message_edit.setTabChangesFocus(True)
        box.addWidget(self.message_edit)
        row = QtWidgets.QHBoxLayout()
        self.show_button = self._button(row, 'live', tr('Show'), lambda: control.set_message(
            self.message_edit.toPlainText()))
        self.hide_button = self._button(row, 'close', tr('Hide'), lambda: control.set_message(''))
        self.message_label = QtWidgets.QLabel()
        row.addWidget(self.message_label, 1)
        box.addLayout(row)
        layout.addWidget(group)
        group = QtWidgets.QGroupBox(tr('Timer'))
        box = QtWidgets.QVBoxLayout(group)
        self.time_label = QtWidgets.QLabel()
        self.time_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        font = self.time_label.font()
        font.setPointSize(font.pointSize() * 3)
        font.setBold(True)
        self.time_label.setFont(font)
        box.addWidget(self.time_label)
        row = QtWidgets.QHBoxLayout()
        self.mode_box = QtWidgets.QComboBox()
        self.mode_box.addItem(tr('Count Down'), DOWN)
        self.mode_box.addItem(tr('Count Up'), UP)
        self.mode_box.setCurrentIndex(self.mode_box.findData(control.mode))
        self.mode_box.activated.connect(self._on_set)
        row.addWidget(self.mode_box)
        self.minutes_spin = QtWidgets.QSpinBox()
        self.minutes_spin.setRange(0, 600)
        self.minutes_spin.setSuffix(' ' + tr('min'))
        self.seconds_spin = QtWidgets.QSpinBox()
        self.seconds_spin.setRange(0, 59)
        self.seconds_spin.setSuffix(' ' + tr('s'))
        duration = control.duration or 300
        self.minutes_spin.setValue(duration // 60)
        self.seconds_spin.setValue(duration % 60)
        for spin in (self.minutes_spin, self.seconds_spin):
            row.addWidget(spin)
        self.set_button = self._button(row, 'timer', tr('Set'), self._on_set)
        box.addLayout(row)
        row = QtWidgets.QHBoxLayout()
        self.start_button = self._button(row, 'play', tr('Start'), self._on_start)
        self.reset_button = self._button(row, 'reset', tr('Reset'), control.reset)
        self.less_button = self._button(row, 'minus', tr('1 min'), lambda: control.add_time(-60))
        self.more_button = self._button(row, 'add', tr('1 min'), lambda: control.add_time(60))
        box.addLayout(row)
        layout.addWidget(group)
        note = QtWidgets.QLabel(tr('Stages with a Message or Timer block show these.'))
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        self.clock = QtCore.QTimer(self)
        self.clock.timeout.connect(self._show_time)
        self.clock.start(200)
        control.changed.connect(self.show_state)
        self.show_state()

    @staticmethod
    def _button(row, icon_name, text, slot):
        """
        Add a button to a row.
        """
        button = QtWidgets.QPushButton(icon(icon_name), text)
        button.setAutoDefault(False)
        button.clicked.connect(lambda: slot())
        row.addWidget(button)
        return button

    def _on_set(self):
        """
        Set the timer to what was entered.
        """
        self.control.set_timer(self.mode_box.currentData(), self.minutes_spin.value() * 60 + self.seconds_spin.value())

    def _on_start(self):
        """
        Start or pause the timer. One that was not set yet gets what was entered.
        """
        if self.control.running:
            self.control.pause()
            return
        if not self.control.duration and self.control.mode == DOWN and not self.control.elapsed:
            self._on_set()
        self.control.start()

    def show_state(self):
        """
        Show what the screens show.
        """
        control = self.control
        self.message_label.setText(tr('On the stage now') if control.message else '')
        self.hide_button.setEnabled(bool(control.message))
        self.start_button.setText(tr('Pause') if control.running else tr('Start'))
        self.start_button.setIcon(icon('pause' if control.running else 'play'))
        is_down = self.mode_box.currentData() == DOWN
        for widget in (self.minutes_spin, self.seconds_spin, self.less_button, self.more_button):
            widget.setEnabled(is_down)
        self._show_time()

    def _show_time(self):
        """
        Show what the timer says now.
        """
        self.time_label.setText(as_time(self.control.seconds()))
