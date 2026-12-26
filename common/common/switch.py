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
Switches between two or more ways to do something: buttons next to each other, with the chosen one highlighted.
"""
from PyQt5 import QtCore, QtWidgets

STYLE = 'QToolButton {{ border: 1px solid {border}; padding: 0 10px; }}' \
    'QToolButton:hover {{ background-color: {hover}; }}' \
    'QToolButton:checked {{ background-color: palette(highlight); color: palette(highlighted-text); }}'


def _blend(palette, amount):
    """
    The window colour moved towards the text colour, which shows on both light and dark palettes.

    :param float amount: 0 for the window colour, 1 for the text colour
    """
    window, text = palette.color(palette.Window), palette.color(palette.WindowText)
    return '#' + ''.join('{:02x}'.format(round(w + (t - w) * amount))
                         for w, t in zip(window.getRgb()[:3], text.getRgb()[:3]))


def switch_style(palette):
    """
    The style sheet for the widget that has the buttons (QToolButton) of a switch.
    """
    return STYLE.format(border=_blend(palette, .35), hover=_blend(palette, .12))


class ModeSwitch(QtWidgets.QWidget):
    """
    The switch between OpenLP's own editor and that of a plugin.
    """
    # A mode the user clicked, also when it is the one in use
    chosen = QtCore.pyqtSignal(int)

    def __init__(self, parent, choices):
        """
        :param parent: The widget the switch is in.
        :param choices: (mode, text, tooltip) triples, of which the first is in use.
        """
        super().__init__(parent)
        self.setObjectName('editor_mode_switch')
        self.setStyleSheet(switch_style(self.palette()))
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.group = QtWidgets.QButtonGroup(self)
        for mode, text, tooltip in choices:
            button = QtWidgets.QToolButton(self)
            button.setText(text)
            button.setToolTip(tooltip)
            button.setCheckable(True)
            button.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
            button.clicked.connect(lambda _, mode=mode: self.chosen.emit(mode))
            self.group.addButton(button, mode)
            layout.addWidget(button)
        self.set_mode(choices[0][0])

    def button(self, mode):
        """
        The button of a mode.
        """
        return self.group.button(mode)

    def set_mode(self, mode):
        """
        Show which mode is in use.
        """
        self.button(mode).setChecked(True)
