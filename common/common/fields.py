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
The widgets for the settings of a design. Each has ``set_value()``, and an ``edited`` signal for when the user, and not
the program, changes it.
"""
from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate

from .icons import icon


class NumberField(QtWidgets.QWidget):
    """
    A number, with a slider next to it.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, low, high, suffix='', slider_to=None, decimals=0):
        """
        :param slider_to: The end of the slider, when that is before the highest number.
        :param decimals: How many decimals the number can have. The slider only has whole numbers.
        """
        super().__init__()
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(low, slider_to or high)
        self.slider.setMinimumWidth(40)
        self.spin = QtWidgets.QDoubleSpinBox() if decimals else QtWidgets.QSpinBox()
        if decimals:
            self.spin.setDecimals(decimals)
        self.spin.setRange(low, high)
        self.spin.setSuffix(suffix)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.spin)
        self.slider.valueChanged.connect(self._on_slider)
        self.spin.valueChanged.connect(self._on_spin)

    def _on_slider(self, value):
        """
        The slider was moved.
        """
        # Not when the slider only follows a number after its end, or with decimals
        if value != min(round(self.spin.value()), self.slider.maximum()):
            self.spin.setValue(value)

    def _on_spin(self, value):
        """
        The number was changed, by the user or with the slider.
        """
        self.slider.setValue(round(value))
        self.edited.emit(value)

    def set_value(self, value):
        """
        Show a value, without telling that it was edited.
        """
        # Qt does not take 2.0 for a whole number
        whole = round(value)
        for widget, number in ((self.spin, value if isinstance(self.spin, QtWidgets.QDoubleSpinBox) else whole),
                               (self.slider, whole)):
            widget.blockSignals(True)
            widget.setValue(number)
            widget.blockSignals(False)


class PercentField(QtWidgets.QDoubleSpinBox):
    """
    A place or size on the screen, in pixels of the design, shown as a part of the screen.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self):
        """
        The size of the whole screen is set later, as it depends on the shape.
        """
        super().__init__()
        self.whole = 1920
        self.setRange(-400, 800)
        self.setDecimals(1)
        self.setSuffix(' %')
        self.valueChanged.connect(lambda value: self.edited.emit(round(value * self.whole / 100)))

    def set_value(self, value):
        """
        Show a number of pixels.
        """
        self.blockSignals(True)
        self.setValue(value * 100 / self.whole)
        self.blockSignals(False)


class CheckField(QtWidgets.QCheckBox):
    """
    On or off.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, text):
        """
        :param text: What is on or off.
        """
        super().__init__(text)
        self.clicked.connect(self.edited.emit)

    def set_value(self, value):
        """
        Show a value.
        """
        self.setChecked(value)


class ToggleField(QtWidgets.QToolButton):
    """
    On or off, as a button with an icon.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, icon_name, tooltip):
        """
        :param icon_name: The name of the icon.
        :param tooltip: What is on or off.
        """
        super().__init__()
        self.setIcon(icon(icon_name))
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.clicked.connect(self.edited.emit)

    def set_value(self, value):
        """
        Show a value.
        """
        self.setChecked(value)


class ChoiceField(QtWidgets.QComboBox):
    """
    One of some values.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, choices):
        """
        :param choices: (value, name) pairs.
        """
        super().__init__()
        for value, name in choices:
            self.addItem(name, value)
        self.activated.connect(lambda index: self.edited.emit(self.itemData(index)))

    def set_value(self, value):
        """
        Show a value.
        """
        self.setCurrentIndex(max(0, self.findData(value)))


class IconChoiceField(QtWidgets.QWidget):
    """
    One of some values, as buttons next to each other.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, choices):
        """
        :param choices: (value, icon, name) triples.
        """
        super().__init__()
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        group = QtWidgets.QButtonGroup(self)
        self.buttons = {}
        for value, icon_name, name in choices:
            button = ToggleField(icon_name, name)
            button.edited.connect(lambda _, value=value: self.edited.emit(value))
            group.addButton(button)
            layout.addWidget(button)
            self.buttons[value] = button
        layout.addStretch()

    def set_value(self, value):
        """
        Show a value.
        """
        self.buttons[value].setChecked(True)


class FontField(QtWidgets.QFontComboBox):
    """
    A font on this computer.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, tooltip=''):
        """
        With the fonts of this computer.

        :param tooltip: What to know about the fonts.
        """
        super().__init__()
        self.setMinimumWidth(60)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setToolTip(tooltip)
        self.activated.connect(lambda: self.edited.emit(self.currentFont().family()))

    def set_value(self, value):
        """
        Show the name of a font, also of one that this computer does not have.
        """
        self.blockSignals(True)
        self.setCurrentFont(QtGui.QFont(value))
        self.setEditText(value)
        self.blockSignals(False)


class ColorField(QtWidgets.QPushButton):
    """
    A colour: one of the design's own, which can be changed everywhere at once, or any other.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, get_colors):
        """
        :param get_colors: Returns the colours of the design, as dictionaries with an id, name and color.
        """
        super().__init__()
        self.get_colors = get_colors
        self.value = '#ffffff'
        self.setIconSize(QtCore.QSize(36, 14))
        menu = QtWidgets.QMenu(self)
        menu.aboutToShow.connect(self._fill_menu)
        self.setMenu(menu)

    @staticmethod
    def swatch(color):
        """
        An icon with a colour.
        """
        pixmap = QtGui.QPixmap(36, 14)
        pixmap.fill(QtGui.QColor(color))
        painter = QtGui.QPainter(pixmap)
        # Else a colour like that of the button cannot be seen
        painter.setPen(QtGui.QColor('#808080'))
        painter.drawRect(0, 0, 35, 13)
        painter.end()
        return QtGui.QIcon(pixmap)

    def plain_color(self):
        """The colour as #rrggbb."""
        for color in self.get_colors():
            if '@' + color['id'] == self.value:
                return color['color']
        return self.value if self.value.startswith('#') else '#ffffff'

    def _fill_menu(self):
        """
        Offer the colours that the design has now.
        """
        menu = self.menu()
        menu.clear()
        for color in self.get_colors():
            action = menu.addAction(self.swatch(color['color']), color['name'])
            action.triggered.connect(lambda _, value='@' + color['id']: self._choose(value))
        if self.get_colors():
            menu.addSeparator()
        menu.addAction(translate('Toolbox', 'Other Colour...'), self.choose_other)

    def choose_other(self):
        """
        Let the user choose any colour.
        """
        color = QtWidgets.QColorDialog.getColor(QtGui.QColor(self.plain_color()), self)
        if color.isValid():
            self._choose(color.name())

    def _choose(self, value):
        """
        Take a colour that the user chose.
        """
        self.set_value(value)
        self.edited.emit(value)

    def set_value(self, value):
        """
        Show a colour, by its name if it is one of the design.
        """
        self.value = value or '#ffffff'
        self.setIcon(self.swatch(self.plain_color()))
        names = [color['name'] for color in self.get_colors() if '@' + color['id'] == self.value]
        self.setText(names[0] if names else self.value)


class GroupField(QtWidgets.QGroupBox):
    """
    A group of settings that can be turned off together.
    """
    edited = QtCore.pyqtSignal(object)

    def __init__(self, title):
        """
        :param title: What is on or off.
        """
        super().__init__(title)
        self.setCheckable(True)
        self.clicked.connect(self.edited.emit)

    def set_value(self, value):
        """
        Show a value.
        """
        self.setChecked(value)
