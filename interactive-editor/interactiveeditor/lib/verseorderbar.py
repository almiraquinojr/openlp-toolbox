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
The verse order in the song editor: that of the song, and the templates with other orders.
"""
import functools
import uuid

from PyQt5 import QtCore, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib.ui import critical_error_message_box
from openlp.core.ui.icons import UiIcons

from .common.verseorders import MAX_NAME, VerseOrder
from .serviceorders import display_order, own_order_name

# How many letters of a name are always there. The rest shows when there is room
NAME_WIDTH = 12


class NameDialog(QtWidgets.QDialog):
    """
    Asks for the name of a template. It has to be another one than those the song has.
    """
    def __init__(self, parent, title, name, taken):
        """
        :param parent: The window it belongs to
        :param title: What the name is for
        :param name: The name it has now
        :param taken: The names that cannot be used
        """
        super().__init__(parent, QtCore.Qt.WindowSystemMenuHint | QtCore.Qt.WindowTitleHint |
                         QtCore.Qt.WindowCloseButtonHint)
        self.setWindowTitle(title)
        self.taken = {other.casefold() for other in taken}
        layout = QtWidgets.QVBoxLayout(self)
        self.name_edit = QtWidgets.QLineEdit(name, self)
        self.name_edit.setMaxLength(MAX_NAME)
        label = QtWidgets.QLabel(translate('InteractiveEditorPlugin', '&Name of the template:'), self)
        label.setBuddy(self.name_edit)
        self.warning_label = QtWidgets.QLabel(self)
        self.button_box = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel, parent=self)
        for widget in (label, self.name_edit, self.warning_label, self.button_box):
            layout.addWidget(widget)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self.name_edit.textChanged.connect(self.check)
        self.name_edit.selectAll()
        self.check()

    def name(self):
        """
        The name, without spaces that nobody sees.
        """
        return ' '.join(self.name_edit.text().split())

    def check(self):
        """
        Only accept a name that can be used.
        """
        is_taken = self.name().casefold() in self.taken
        self.warning_label.setText(
            translate('InteractiveEditorPlugin', 'This song already has an order with that name.') if is_taken else '')
        self.button_box.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(bool(self.name()) and not is_taken)


class VerseOrderBar(QtWidgets.QWidget):
    """
    Chooses between the song's own order and its templates, and edits the one that is chosen. The song's own order stays
    in OpenLP's field, which OpenLP checks and saves. A template has a field in its place.
    """
    # The parts of the lyrics were added to OpenLP's field
    own_order_edited = QtCore.pyqtSignal(str)

    def __init__(self, parent, own_edit, extract_order):
        """
        :param parent: The tab it is in
        :param own_edit: OpenLP's field with the verse order
        :param extract_order: OpenLP's function that reads an order: it returns a list such as ['v1', 'c1'], with an
            empty text for what is no verse
        """
        super().__init__(parent)
        self.own_edit = own_edit
        self.extract_order = extract_order
        # The templates, with the order as the user typed it. Nothing is saved before the song is
        self.orders = []
        self.sections = []
        self.combo_box = QtWidgets.QComboBox(self)
        self.combo_box.setObjectName('verse_order_combo_box')
        self.combo_box.setToolTip(translate(
            'InteractiveEditorPlugin', 'The song\'s own order, and templates with other orders. Choose one of them in '
            'the service: right-click the song there.'))
        self.combo_box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.combo_box.setMinimumContentsLength(NAME_WIDTH)
        self.template_edit = QtWidgets.QLineEdit(self)
        self.template_edit.setObjectName('verse_order_template_edit')
        # Icons, as the form has to fit on small screens
        self.new_button = self._add_button(UiIcons().new, translate(
            'InteractiveEditorPlugin', 'New template, from the order shown here.'), self.on_new)
        self.rename_button = self._add_button(UiIcons().edit, translate(
            'InteractiveEditorPlugin', 'Rename the template.'), self.on_rename)
        self.delete_button = self._add_button(UiIcons().delete, translate(
            'InteractiveEditorPlugin', 'Delete the template.'), self.on_delete)
        # A toolbar puts what does not fit in a menu at its end, for songs with many verses
        self.parts_bar = QtWidgets.QToolBar(self)
        self.remove_button = self._add_button(UiIcons().minus, translate(
            'InteractiveEditorPlugin', 'Remove the last part.'), self.on_remove_last)
        top, bottom = QtWidgets.QHBoxLayout(), QtWidgets.QHBoxLayout()
        top.addWidget(self.combo_box)
        top.addWidget(own_edit, 1)
        top.addWidget(self.template_edit, 1)
        for button in (self.new_button, self.rename_button, self.delete_button):
            top.addWidget(button)
        bottom.addWidget(QtWidgets.QLabel(translate('InteractiveEditorPlugin', 'Add part:'), self))
        bottom.addWidget(self.parts_bar, 1)
        bottom.addWidget(self.remove_button)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        layout.addLayout(bottom)
        self.combo_box.currentIndexChanged.connect(self.show_order)
        self.template_edit.textEdited.connect(self.on_template_edited)
        self.own_edit.textChanged.connect(self.update_buttons)
        self.set_orders([])

    def _add_button(self, icon, tooltip, on_clicked):
        """
        Make a button with an icon.

        :param icon: The icon
        :param tooltip: What it does
        :param on_clicked: Called when it is pressed
        """
        button = QtWidgets.QToolButton(self)
        button.setIcon(icon)
        button.setToolTip(tooltip)
        button.setAccessibleName(tooltip)
        button.clicked.connect(lambda: on_clicked())
        return button

    # ---- The templates -------------------------------------------------------------------------------------------

    def set_orders(self, orders, in_use=None):
        """
        Show the templates of a song, and its own order.

        :param orders: A list of VerseOrder, as they are saved
        :param in_use: The template to choose, or None for the song's own order, which it also is when the song does not
            have that template
        """
        self.orders = [order._replace(order=display_order(order.order)) for order in orders]
        ids = [order.id for order in orders]
        self._fill(ids.index(in_use.id) + 1 if in_use and in_use.id in ids else 0)

    def get_orders(self):
        """
        The templates as they are to be saved.
        """
        return [order._replace(order=' '.join(self.extract_order(order.order))) for order in self.orders]

    def _fill(self, index):
        """
        Fill the list.

        :param index: Which one to choose: 0 for the song's own order
        """
        self.combo_box.blockSignals(True)
        self.combo_box.clear()
        self.combo_box.addItems([own_order_name(), *(order.name for order in self.orders)])
        self.combo_box.setCurrentIndex(index)
        self.combo_box.blockSignals(False)
        self.show_order()

    def _current(self):
        """
        The position of the template that is chosen, or -1 for the song's own order.
        """
        return self.combo_box.currentIndex() - 1

    def show_order(self):
        """
        Show the order that is chosen.
        """
        is_template = self._current() >= 0
        if is_template:
            self.template_edit.setText(self.orders[self._current()].order)
        self.template_edit.setVisible(is_template)
        self.own_edit.setVisible(not is_template)
        self.rename_button.setEnabled(is_template)
        self.delete_button.setEnabled(is_template)
        self.update_buttons()

    def update_buttons(self):
        """
        Only offer to remove a part when there is one.
        """
        self.remove_button.setEnabled(bool(self._edit().text().strip()))

    def _edit(self):
        """
        The field in use.
        """
        return self.template_edit if self._current() >= 0 else self.own_edit

    def _set_text(self, text):
        """
        Change the order that is chosen.
        """
        self._edit().setText(text)
        if self._current() >= 0:
            self.on_template_edited(text)
        else:
            self.own_order_edited.emit(text)

    def on_template_edited(self, text):
        """
        Keep what was typed, in capitals as OpenLP does.
        """
        position = self.template_edit.cursorPosition()
        self.template_edit.setText(text.upper())
        self.template_edit.setCursorPosition(position)
        self.orders[self._current()] = self.orders[self._current()]._replace(order=text.upper())
        self.update_buttons()

    def _ask_name(self, title, name, but=None):
        """
        Ask for a name.

        :param but: The template that can keep its name
        :return: The name, or None when the user cancelled
        """
        dialog = NameDialog(self.window(), title, name, [
            own_order_name(), *(order.name for order in self.orders if order is not but)])
        is_accepted = dialog.exec()
        dialog.deleteLater()
        return dialog.name() if is_accepted else None

    def on_new(self):
        """
        Make a template from the order that is shown. Without any, that is the order of the lyrics.
        """
        name = self._ask_name(translate('InteractiveEditorPlugin', 'New Template'), '')
        if name:
            text = self._edit().text().strip() or display_order(' '.join(self.sections))
            self.orders.append(VerseOrder(uuid.uuid4().hex, name, text))
            self._fill(len(self.orders))
            self.template_edit.setFocus()

    def on_rename(self):
        """
        Give the template another name.
        """
        order = self.orders[self._current()]
        name = self._ask_name(translate('InteractiveEditorPlugin', 'Rename Template'), order.name, but=order)
        if name:
            self.orders[self._current()] = order._replace(name=name)
            self._fill(self.combo_box.currentIndex())

    def on_delete(self):
        """
        Delete the template. Cancelling the song's edit brings it back, so there is no question.
        """
        del self.orders[self._current()]
        self._fill(0)

    # ---- The parts of the lyrics ---------------------------------------------------------------------------------

    def set_sections(self, sections):
        """
        Offer the parts of the lyrics.

        :param sections: Their names as they are saved, such as ['v1', 'c1']
        """
        sections = list(dict.fromkeys(sections))
        if sections == self.sections:
            return
        self.sections = sections
        self.parts_bar.clear()
        for section in sections:
            part = display_order(section)
            action = self.parts_bar.addAction(part, functools.partial(self.add_part, part))
            # Look like a button, also when the mouse is somewhere else
            self.parts_bar.widgetForAction(action).setAutoRaise(False)

    def add_part(self, part, _checked=False):
        """
        Add a part at the end of the order that is chosen.

        :param part: Its name as it is shown, such as 'V1'
        """
        self._set_text(f'{self._edit().text().strip()} {part}'.strip())

    def on_remove_last(self):
        """
        Take the last part away.
        """
        self._set_text(' '.join(self._edit().text().split()[:-1]))

    def validate(self, sections):
        """
        Check that the templates can be saved. When one cannot, show it and tell the user why.

        :param sections: The parts of the lyrics that is about to be saved
        """
        for index, order in enumerate(self.orders):
            parts = self.extract_order(order.order)
            unknown = [typed for typed, part in zip(order.order.split(), parts) if part not in sections]
            if parts and not unknown:
                continue
            self.combo_box.setCurrentIndex(index + 1)
            if unknown:
                message = translate('InteractiveEditorPlugin', 'The verse order "{name}" has {parts}, which is not in '
                                    'the lyrics.').format(name=order.name, parts=', '.join(dict.fromkeys(unknown)))
            else:
                message = translate('InteractiveEditorPlugin', 'The verse order "{name}" is empty. Add a part of the '
                                    'lyrics, or delete it.').format(name=order.name)
            critical_error_message_box(message=message)
            self.template_edit.setFocus()
            return False
        return True
