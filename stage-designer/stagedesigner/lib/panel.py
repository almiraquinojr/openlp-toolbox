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
The settings of the whole stage, which are next to the canvas when no block is selected.
"""
from PyQt5 import QtCore, QtWidgets

from openlp.core.common.i18n import translate

from .common.design import new_id
from .common.fields import CheckField, ColorField, NumberField
from .common.icons import icon


def tr(text):
    """
    Translate a text of the plugin.
    """
    return translate('StageDesignerPlugin', text)


class StagePanel(QtWidgets.QWidget):
    """
    The settings of the whole stage.
    """
    # The name of the setting in the design, and its value
    edited = QtCore.pyqtSignal(str, object)

    def __init__(self, get_colors):
        """
        :param get_colors: Returns the colours of the stage, as in the design.
        """
        super().__init__()
        self.colors = []
        self.background = {}
        layout = QtWidgets.QVBoxLayout(self)
        group = QtWidgets.QGroupBox(tr('Background'))
        form = QtWidgets.QFormLayout(group)
        self.color = ColorField(get_colors)
        self.color.edited.connect(lambda value: self._edit_background('color', value))
        form.addRow(tr('Colour:'), self.color)
        self.opacity = NumberField(0, 100, ' %')
        self.opacity.setToolTip(tr('0 % is transparent, for a stream in OBS.'))
        self.opacity.edited.connect(lambda value: self._edit_background('opacity', value))
        form.addRow(tr('Opacity:'), self.opacity)
        layout.addWidget(group)
        group = QtWidgets.QGroupBox(tr('Behaviour'))
        form = QtWidgets.QFormLayout(group)
        self.hide = CheckField(tr('Hide when the screen is hidden'))
        self.hide.setToolTip(tr('When the screen is black, or shows the theme or the desktop.'))
        self.hide.edited.connect(lambda value: self.edited.emit('hide_when_blank', value))
        form.addRow(self.hide)
        self.fade = NumberField(0, 3000, ' ms', 1000)
        self.fade.edited.connect(lambda value: self.edited.emit('fade', value))
        form.addRow(tr('Fade:'), self.fade)
        layout.addWidget(group)
        group = QtWidgets.QGroupBox(tr('Colours of This Stage'))
        group.setToolTip(tr('Changing one of these changes all blocks that use it.'))
        box = QtWidgets.QVBoxLayout(group)
        self.color_rows = QtWidgets.QVBoxLayout()
        box.addLayout(self.color_rows)
        button = QtWidgets.QPushButton(icon('add'), tr('Add Colour'))
        button.setAutoDefault(False)
        button.clicked.connect(self._add_color)
        box.addWidget(button)
        layout.addWidget(group)
        note = QtWidgets.QLabel(tr('Select a block to change how it looks.'))
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

    def _edit_background(self, name, value):
        """
        Change one setting of the background.
        """
        self.background = dict(self.background, **{name: value})
        self.edited.emit('background', self.background)

    def load(self, design):
        """
        Show the settings of a design.
        """
        self.background = design['background']
        self.color.set_value(self.background['color'])
        self.opacity.set_value(self.background['opacity'])
        self.hide.set_value(design['hide_when_blank'])
        self.fade.set_value(design['fade'])
        if design['colors'] != self.colors:
            self.colors = [dict(color) for color in design['colors']]
            self._show_colors()

    def _show_colors(self):
        """
        Make a row for each colour.
        """
        while self.color_rows.count():
            self.color_rows.takeAt(0).widget().deleteLater()
        for index, color in enumerate(self.colors):
            row = QtWidgets.QWidget()
            layout = QtWidgets.QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            name = QtWidgets.QLineEdit(color['name'])
            name.setMaxLength(40)
            name.editingFinished.connect(lambda index=index, name=name: self._change(index, 'name', name.text()))
            layout.addWidget(name, 1)
            button = ColorField(lambda: [])
            button.set_value(color['color'])
            button.edited.connect(lambda value, index=index: self._change(index, 'color', value))
            layout.addWidget(button)
            remove = QtWidgets.QToolButton()
            remove.setIcon(icon('delete'))
            remove.setToolTip(tr('Remove'))
            remove.clicked.connect(lambda _, index=index: self._remove(index))
            layout.addWidget(remove)
            self.color_rows.addWidget(row)

    def _change(self, index, name, value):
        """
        Change the name or the value of a colour.
        """
        if index < len(self.colors) and value and self.colors[index][name] != value:
            self.colors[index][name] = value
            self.edited.emit('colors', [dict(color) for color in self.colors])

    def _add_color(self):
        """
        Add a colour.
        """
        self.colors.append({'id': new_id(), 'name': tr('Colour') + f' {len(self.colors) + 1}', 'color': '#2a82da'})
        self._show_colors()
        self.edited.emit('colors', [dict(color) for color in self.colors])

    def _remove(self, index):
        """
        Remove a colour.
        """
        self.colors.pop(index)
        # Not at once, as this is called by a button in the row
        QtCore.QTimer.singleShot(0, self._show_colors)
        self.edited.emit('colors', [dict(color) for color in self.colors])
