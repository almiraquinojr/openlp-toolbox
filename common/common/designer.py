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
What the windows of the designers have in common: to make a new design, and to edit one on a canvas.
"""
import copy

from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.widgets.toolbar import OpenLPToolbar

from .history import History
from .icons import icon


def scrolling(widget):
    """
    The widget in an area that scrolls when the window is too low for it.
    """
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(widget)
    return area


def picture_list(width, height):
    """
    A list with pictures next to each other.
    """
    pictures = QtWidgets.QListWidget()
    pictures.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
    pictures.setMovement(QtWidgets.QListView.Movement.Static)
    pictures.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
    pictures.setIconSize(QtCore.QSize(width, height))
    pictures.setSpacing(8)
    return pictures


class NewDialog(QtWidgets.QDialog):
    """
    Asks for the name of a new design, and what to start from.
    """
    def __init__(self, parent, title, example):
        """
        :param parent: The window it is over.
        :param title: The title of the window.
        :param example: An example of a name.
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle(title)
        self.setWindowIcon(icon('new'))
        self.resize(790, 500)
        layout = QtWidgets.QVBoxLayout(self)
        # A subclass can put more in this row
        self.name_row = QtWidgets.QHBoxLayout()
        self.name_row.addWidget(QtWidgets.QLabel(translate('Toolbox', 'Name:')))
        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.setMaxLength(100)
        self.name_edit.setPlaceholderText(example)
        self.name_edit.textChanged.connect(self._update)
        self.name_row.addWidget(self.name_edit)
        layout.addLayout(self.name_row)
        layout.addWidget(QtWidgets.QLabel(translate('Toolbox', 'Start from:')))
        self.list = picture_list(224, 126)
        self.list.itemDoubleClicked.connect(lambda: self.name and self.accept())
        layout.addWidget(self.list, 1)
        buttons = QtWidgets.QDialogButtonBox.StandardButton
        self.button_box = QtWidgets.QDialogButtonBox(buttons.Ok | buttons.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        self._update()

    def add_choice(self, name):
        """
        Add something to start from, black until it has a picture.
        """
        empty = QtGui.QPixmap(224, 126)
        empty.fill(QtGui.QColor('black'))
        self.list.addItem(QtWidgets.QListWidgetItem(QtGui.QIcon(empty), name))
        if self.list.count() == 1:
            self.list.setCurrentRow(0)

    def show_picture(self, index, pixmap):
        """
        Show the picture of a choice.
        """
        shown = QtGui.QIcon(pixmap)
        # Else the picture is coloured when it is selected
        shown.addPixmap(pixmap, QtGui.QIcon.Mode.Selected)
        self.list.item(index).setIcon(shown)

    def _update(self):
        """
        A design needs a name.
        """
        self.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.name))

    @property
    def name(self):
        """
        The name that was entered.
        """
        return self.name_edit.text().strip()


class DesignerDialog(QtWidgets.QDialog):
    """
    Edits a copy of a design, which is saved at the end. The subclass makes the user interface, and has:

    * ``canvas``: a :class:`~.webview.Canvas`
    * ``show_design()``, to show the design on the canvas
    * ``show_all()``, to show all of a design after it was replaced by another one
    * ``save()``, which returns whether that worked. It ends with ``mark_saved()``
    * ``design_name``, for the title of the window
    """
    def __init__(self, parent, title, design, geometry_setting):
        """
        :param parent: The window it is over.
        :param title: The title of the window.
        :param dict design: The design, which is not changed itself.
        :param geometry_setting: The name of the setting with the size of the window.
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowMaximizeButtonHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.title = title
        self.geometry_setting = geometry_setting
        self.settings = Registry().get('settings')
        self.design = design
        self.saved = copy.deepcopy(design)
        self.history = History(design)
        self.setWindowTitle(title)

    # ---- User interface ----------------------------------------------------------------------------------------------

    def make_toolbar(self):
        """
        Create the toolbar, with undo and redo.
        """
        self.toolbar = OpenLPToolbar(self)
        self.toolbar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.add_tool('undo', translate('Toolbox', 'Undo'), self.undo, 'Ctrl+Z')
        self.add_tool('redo', translate('Toolbox', 'Redo'), self.redo, 'Ctrl+Y')
        self.toolbar.addSeparator()
        for keys, slot in (('Ctrl+Shift+Z', self.redo), ('Ctrl+S', self.save)):
            QtWidgets.QShortcut(QtGui.QKeySequence(keys), self, slot)
        return self.toolbar

    def add_tool(self, name, tooltip, slot, shortcut=None):
        """
        A button with only an icon.
        """
        action = self.toolbar.add_toolbar_action(name, icon=icon(name), tooltip=tooltip)
        if shortcut:
            action.setToolTip(f'{tooltip} ({QtGui.QKeySequence(shortcut).toString(QtGui.QKeySequence.NativeText)})')
            action.setShortcut(QtGui.QKeySequence(shortcut))
            # Not only in the toolbar, as OpenLP has it. A text box still gets its own keys first
            action.setShortcutContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        if slot:
            action.triggered.connect(lambda: slot())
        self.toolbar.widgetForAction(action).setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonIconOnly)
        return action

    def add_snap_tool(self, tooltip):
        """
        The button that turns snapping on the canvas on and off.
        """
        self.toolbar.addSeparator()
        snap = self.add_tool('snap', tooltip, None)
        snap.setCheckable(True)
        snap.setChecked(True)
        snap.toggled.connect(lambda on: self.canvas.set_snap(on))

    def make_button_box(self, apply_tooltip):
        """
        Create the buttons at the bottom.

        :param apply_tooltip: What the Apply button does.
        """
        buttons = QtWidgets.QDialogButtonBox.StandardButton
        self.button_box = QtWidgets.QDialogButtonBox()
        self.save_button = self.button_box.addButton(buttons.Save)
        self.apply_button = self.button_box.addButton(buttons.Apply)
        self.apply_button.setToolTip(apply_tooltip)
        self.button_box.addButton(buttons.Cancel)
        self.button_box.accepted.connect(self._on_save)
        self.button_box.rejected.connect(self.reject)
        self.apply_button.clicked.connect(self.save)
        for button in self.button_box.buttons():
            button.setAutoDefault(False)
        return self.button_box

    def restore_size(self):
        """
        Give the window the size it had the last time.
        """
        available = self.screen().availableGeometry() if self.screen() else QtCore.QRect(0, 0, 1280, 800)
        self.resize(min(1400, int(available.width() * .92)), min(860, int(available.height() * .9)))
        geometry = self.settings.value(self.geometry_setting)
        if geometry:
            self.restoreGeometry(geometry)

    # ---- Changes -----------------------------------------------------------------------------------------------------

    def changed(self, what=None):
        """
        Call this after each change of the design.

        :param what: What was changed, to undo changes of the same thing together.
        """
        self.history.add(self.design, what)
        self.show_design()
        self.update_actions()

    def update_actions(self):
        """
        Turn on what is possible now, and mark whether there are changes.
        """
        self.toolbar.actions['undo'].setEnabled(self.history.can_undo())
        self.toolbar.actions['redo'].setEnabled(self.history.can_redo())
        self.setWindowModified(self.is_changed())
        self.setWindowTitle(f'{self.title} - {self.design_name}[*]')

    def is_changed(self):
        """
        Whether there are changes that are not saved.
        """
        return self.design != self.saved

    def mark_saved(self):
        """
        The design is saved as it is now.
        """
        self.saved = copy.deepcopy(self.design)
        self.update_actions()

    def undo(self):
        """
        Take back the last change.
        """
        self._step(-1)

    def redo(self):
        """
        Do again what was taken back.
        """
        self._step(1)

    def _step(self, by):
        """
        Go back (-1) or forward (1) in the changes, if there are any.
        """
        if self.history.can_undo() if by < 0 else self.history.can_redo():
            self.design = self.history.step(by)
            self.show_all()

    # ---- Closing -----------------------------------------------------------------------------------------------------

    def _on_save(self):
        """
        Save, and close when that worked.
        """
        if self.save():
            self.accept()

    def reject(self):
        """
        Ask what to do with changes before closing.
        """
        if self.is_changed():
            buttons = QtWidgets.QMessageBox.StandardButton
            answer = QtWidgets.QMessageBox.question(self, self.title, translate('Toolbox', 'Save the changes?'),
                                                    buttons.Save | buttons.Discard | buttons.Cancel)
            if answer == buttons.Cancel or (answer == buttons.Save and not self.save()):
                return
        super().reject()

    def closeEvent(self, event):
        """
        Close as with the Cancel button, unless the user wants to stay.
        """
        # (QDialog closes when reject() leaves it open, unless the event is ignored)
        self.reject()
        event.setAccepted(not self.isVisible())

    def done(self, result):
        """
        Remember the size of the window.
        """
        self.settings.setValue(self.geometry_setting, self.saveGeometry())
        super().done(result)
