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
The window in which the user chooses what each item of the service does by itself.
"""
from datetime import datetime

import qtawesome as qta
from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.lib.ui import create_button_box

from .actions import KINDS, MAX_WAIT_MINUTES, START, STOP, SWITCHES, ItemAction, Kind, count_text, get_actions, \
    kind_text, set_actions, switch_text
from .actionsitem import ICON, is_actions_item
from .clock import next_moment, propose_time, show_time
from .ending import MAX_SECONDS, Action, actions_for, ensure_ending, get_ending, get_start, has_own_end, set_start
from .obs import ObsState
from .obsdialog import ObsDialog
from .runner import wait_text
from .templates import delete_template, load_templates, save_template

ICONS = {Kind.Scene: 'mdi.video', Kind.Recording: 'mdi.record', Kind.Stream: 'mdi.access-point',
         Kind.Alert: 'mdi.bullhorn', Kind.Web: 'mdi.link-variant', Kind.Wait: 'mdi.timer-sand'}
SUMMARY_ROLE = QtCore.Qt.UserRole
# Whether the item only does actions
ACTIONS_ITEM_ROLE = QtCore.Qt.UserRole + 1
CIRCLE = 26
STEP_INDENT = 38


def action_text(action):
    """
    What an :class:`~.ending.Action` is called in the window.
    """
    return {
        Action.Nothing: translate('ServiceAutomationPlugin', 'Do nothing'),
        Action.Next: translate('ServiceAutomationPlugin', 'Go to the next item'),
        Action.Item: translate('ServiceAutomationPlugin', 'Go to another item'),
        Action.Again: translate('ServiceAutomationPlugin', 'Play it again'),
        Action.Blank: translate('ServiceAutomationPlugin', 'Blank the screen'),
        Action.Theme: translate('ServiceAutomationPlugin', 'Show only the theme'),
    }[action]


def end_text(action, target=None, items=()):
    """
    A few words on what happens when an item ends, or None when nothing does.

    :param action: The ``Action``.
    :param target: The ``ServiceItem`` to go to, for ``Action.Item``. None when it was removed.
    :param items: All ``ServiceItem`` objects of the service.
    """
    if action == Action.Item:
        for number, item in enumerate(items, start=1):
            if item is target:
                return f'{number}. {item.get_display_title()}'
        return translate('ServiceAutomationPlugin', 'an item that was removed')
    return {
        Action.Next: translate('ServiceAutomationPlugin', 'next'),
        Action.Again: translate('ServiceAutomationPlugin', 'again'),
        Action.Blank: translate('ServiceAutomationPlugin', 'blank'),
        Action.Theme: translate('ServiceAutomationPlugin', 'theme'),
    }.get(action)


def menu_text(name):
    """
    A name as it has to be in a menu, where & is not shown.
    """
    return name.replace('&', '&&')


def find_target(ending, items):
    """
    :return: The ``ServiceItem`` that an ``Ending`` goes to, or None.
    """
    return next((item for item in items if get_ending(item) and get_ending(item).id == ending.target), None)


class Choices:
    """
    What is chosen for one item in the window. The item itself only changes with save().
    """
    def __init__(self, item, items, default_seconds):
        """
        :param item: The ``ServiceItem``.
        :param items: All of the service.
        :param default_seconds: How long to show the last slide, when nothing was chosen before.
        """
        self.item = item
        self.is_actions_item = is_actions_item(item)
        # Of an item that only does actions
        self.name = item.title
        self.starts = get_start(item) is not None
        self.time = get_start(item) or propose_time(datetime.now())
        self.actions = [ItemAction(action.kind, action.value) for action in get_actions(item)]
        # Empty when OpenLP is not told when the item ends
        self.possible = actions_for(item)
        ending = get_ending(item)
        if ending is None or ending.action == Action.Nothing or ending.action not in self.possible:
            self.action, self.target = Action.Nothing, None
            self.seconds = 0 if has_own_end(item) else default_seconds
        else:
            self.action, self.seconds = ending.action, ending.seconds
            self.target = find_target(ending, items) if ending.action == Action.Item else None
        # So that the user can still choose that, and does not get another item instead
        self.has_lost_target = self.action == Action.Item and self.target is None
        self.before = self.key()

    def key(self):
        """
        Is equal when the same is chosen.
        """
        is_ending = self.action != Action.Nothing
        return (self.time if self.starts else None, [action.to_dict() for action in self.filled_actions()], self.action,
                id(self.target) if self.action == Action.Item else None, self.seconds if is_ending else None,
                self.title() if self.is_actions_item else None)

    def title(self):
        """
        What the item is called with what is in the window.
        """
        if self.is_actions_item:
            return self.name.strip() or translate('ServiceAutomationPlugin', 'Actions')
        return self.item.get_display_title()

    def filled_actions(self):
        """
        The actions without those that the user added, but left empty.
        """
        return [action for action in self.actions if action.value.strip()]

    def has_changed(self):
        """
        Whether there is something to save.
        """
        return self.key() != self.before

    def save(self):
        """
        Keep it in the item.
        """
        set_start(self.item, self.time if self.starts else None)
        set_actions(self.item, self.filled_actions())
        if self.is_actions_item:
            self.item.title = self.title()
        if self.possible:
            ending = ensure_ending(self.item)
            ending.action, ending.seconds = self.action, self.seconds
            if self.action != Action.Item:
                ending.target = None
            elif self.target is not None:
                ending.target = ensure_ending(self.target).id

    def summary(self, items):
        """
        All of it in one line, for the list.
        """
        end = end_text(self.action, self.target, items)
        parts = [show_time(self.time) if self.starts else None, count_text(self.filled_actions())]
        text = ' \u2022 '.join(part for part in parts if part)
        if end:
            text = f'{text} \u2192 {end}'.lstrip()
        return text or (translate('ServiceAutomationPlugin', 'No actions yet') if self.is_actions_item else
                        translate('ServiceAutomationPlugin', 'Nothing by itself'))


class ItemDelegate(QtWidgets.QStyledItemDelegate):
    """
    Draws an item of the service with its summary below it.
    """
    MARGIN = 7

    def sizeHint(self, option, index):
        """
        Two lines.
        """
        return QtCore.QSize(0, 2 * self.parent().fontMetrics().height() + 2 * self.MARGIN)

    def paint(self, painter, option, index):
        """
        The summary is a bit fainter, unless it is selected.
        """
        is_selected = bool(option.state & QtWidgets.QStyle.State_Selected)
        palette = option.palette
        painter.save()
        if is_selected:
            painter.fillRect(option.rect, palette.highlight())
        rect = option.rect.adjusted(10, self.MARGIN, -8, -self.MARGIN)
        painter.setFont(self.parent().font())
        metrics = painter.fontMetrics()
        color = palette.color(QtGui.QPalette.HighlightedText if is_selected else QtGui.QPalette.Text)
        painter.setPen(color)
        first_line = QtCore.QRect(rect)
        if index.data(ACTIONS_ITEM_ROLE):
            size = metrics.height()
            qta.icon(ICON, color=color).paint(painter, QtCore.QRect(rect.x() - 3, rect.y(), size, size))
            first_line.setLeft(rect.x() + size - 1)
        painter.drawText(first_line, QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop,
                         metrics.elidedText(index.data(), QtCore.Qt.ElideRight, first_line.width()))
        if not is_selected:
            painter.setOpacity(.7)
        painter.drawText(rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignBottom,
                         metrics.elidedText(index.data(SUMMARY_ROLE), QtCore.Qt.ElideRight, rect.width()))
        painter.restore()


class Step(QtWidgets.QWidget):
    """
    A moment of the item, with a line to the one after it. Its circle is coloured when something was chosen for it.
    """
    def __init__(self, parent, icon, title, is_last=False):
        """
        :param parent: The parent widget.
        :param icon: The name of its icon in qtawesome.
        :param title: What the moment is called.
        :param is_last: Whether there is none after it.
        """
        super().__init__(parent)
        self.icon = qta.icon(icon, color='white')
        self.is_last = is_last
        self.is_used = False
        self.content = QtWidgets.QVBoxLayout(self)
        self.content.setContentsMargins(STEP_INDENT, 3, 0, 14)
        self.content.setSpacing(7)
        self.title_label = QtWidgets.QLabel(title, self)
        font = self.title_label.font()
        font.setBold(True)
        self.title_label.setFont(font)
        self.content.addWidget(self.title_label)

    def set_used(self, is_used):
        """
        :param is_used: Whether something was chosen.
        """
        self.is_used = is_used
        self.update()

    def paintEvent(self, event):
        """
        Draw the circle and the line.
        """
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        grey = QtGui.QColor(128, 128, 128)
        if not self.is_last:
            painter.fillRect(CIRCLE // 2 - 1, CIRCLE + 4, 2, self.height() - CIRCLE - 6, grey)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(self.palette().highlight() if self.is_used else grey)
        painter.drawEllipse(0, 0, CIRCLE, CIRCLE)
        self.icon.paint(painter, QtCore.QRect(5, 5, CIRCLE - 10, CIRCLE - 10))


class ActionRow(QtWidgets.QFrame):
    """
    One action, which the user can change, move or remove.
    """
    changed = QtCore.pyqtSignal()
    removed = QtCore.pyqtSignal(object)
    # With -1 for up and 1 for down
    moved = QtCore.pyqtSignal(object, int)

    def __init__(self, parent, action, obs):
        """
        :param parent: The parent widget.
        :param action: The ``ItemAction``, which it changes.
        :param obs: The ``ObsClient``, for the names of the scenes.
        """
        super().__init__(parent)
        self.action = action
        self.obs = obs
        self.setFrameShape(QtWidgets.QFrame.StyledPanel)
        icon = QtWidgets.QLabel(self)
        icon.setPixmap(qta.icon(ICONS[action.kind], color=self.palette().color(QtGui.QPalette.Text)).pixmap(
            self.fontMetrics().height(), self.fontMetrics().height()))
        text = kind_text(action.kind)
        label = QtWidgets.QLabel(text, self)
        label.setMinimumWidth(max(label.fontMetrics().horizontalAdvance(kind_text(kind)) for kind in KINDS) + 8)
        if action.kind == Kind.Scene:
            # Can be typed too, for when OBS is not running
            self.editor = QtWidgets.QComboBox(self)
            self.editor.setEditable(True)
            self.editor.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
            self.editor.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
            self.editor.lineEdit().setPlaceholderText(translate('ServiceAutomationPlugin', 'Name of the scene'))
            self.show_scenes()
            self.editor.editTextChanged.connect(self.on_value)
        elif action.kind in SWITCHES:
            self.editor = QtWidgets.QComboBox(self)
            for value in (START, STOP):
                self.editor.addItem(switch_text(value), value)
            self.editor.setCurrentIndex(self.editor.findData(action.value))
            self.editor.currentIndexChanged.connect(lambda _: self.on_value(self.editor.currentData()))
        elif action.kind == Kind.Wait:
            self.add_wait()
        else:
            self.editor = QtWidgets.QLineEdit(action.value, self)
            # Show the beginning of a long text
            self.editor.setCursorPosition(0)
            self.editor.setPlaceholderText(
                translate('ServiceAutomationPlugin', 'Text on the screen') if action.kind == Kind.Alert else
                'http://')
            self.editor.textChanged.connect(self.on_value)
            if action.kind == Kind.Web:
                self.editor.editingFinished.connect(self.complete_address)
        self.editor.setAccessibleName(text)
        self.move_buttons = {}
        for step, arrow, tip in ((-1, QtCore.Qt.UpArrow, translate('ServiceAutomationPlugin', 'Move up')),
                                 (1, QtCore.Qt.DownArrow, translate('ServiceAutomationPlugin', 'Move down'))):
            button = self.move_buttons[step] = QtWidgets.QToolButton(self)
            button.setArrowType(arrow)
            button.setAutoRaise(True)
            button.setToolTip(tip)
            button.clicked.connect(lambda _, step=step: self.moved.emit(self.action, step))
        self.remove_button = QtWidgets.QToolButton(self)
        self.remove_button.setText('\u00d7')
        self.remove_button.setAutoRaise(True)
        self.remove_button.setToolTip(translate('ServiceAutomationPlugin', 'Remove'))
        self.remove_button.clicked.connect(lambda: self.removed.emit(self.action))
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 4, 4, 4)
        row.addWidget(icon)
        row.addWidget(label)
        row.addWidget(self.editor, 1)
        for button in self.move_buttons.values():
            row.addWidget(button)
        row.addWidget(self.remove_button)

    def add_wait(self):
        """
        Have minutes and seconds.
        """
        self.editor = QtWidgets.QWidget(self)
        minutes, seconds = divmod(int(self.action.value or 0), 60)
        self.minutes_spin_box = QtWidgets.QSpinBox(self.editor)
        self.minutes_spin_box.setRange(0, MAX_WAIT_MINUTES)
        self.minutes_spin_box.setSuffix(translate('ServiceAutomationPlugin', ' min'))
        self.minutes_spin_box.setValue(minutes)
        self.seconds_spin_box = QtWidgets.QSpinBox(self.editor)
        self.seconds_spin_box.setRange(0, 59)
        self.seconds_spin_box.setSuffix(translate('ServiceAutomationPlugin', ' s'))
        self.seconds_spin_box.setValue(seconds)
        self.editor.setFocusProxy(self.minutes_spin_box)
        row = QtWidgets.QHBoxLayout(self.editor)
        row.setContentsMargins(0, 0, 0, 0)
        for spin_box in (self.minutes_spin_box, self.seconds_spin_box):
            row.addWidget(spin_box)
            # No time at all is as good as no wait
            spin_box.valueChanged.connect(lambda: self.on_value(
                str(60 * self.minutes_spin_box.value() + self.seconds_spin_box.value()).lstrip('0')))
        row.addStretch()

    def on_value(self, value):
        """
        The user changed it.
        """
        self.action.value = value
        self.changed.emit()

    def show_scenes(self):
        """
        Offer the scenes of OBS, which can have changed.
        """
        if self.action.kind == Kind.Scene:
            with QtCore.QSignalBlocker(self.editor):
                self.editor.clear()
                self.editor.addItems(self.obs.scenes)
                self.editor.setEditText(self.action.value)

    def complete_address(self):
        """
        An address can be typed without its beginning.
        """
        text = self.editor.text().strip()
        self.editor.setText(f'http://{text}' if text and '://' not in text else text)


class AutomationDialog(QtWidgets.QDialog):
    """
    Has all items of the service on the left, and on the right when the selected one starts, what it does when it goes
    live, and what happens when it ends.
    """
    def __init__(self, parent, items, position, default_seconds, runner):
        """
        :param parent: The parent window.
        :param items: All ``ServiceItem`` objects of the service.
        :param position: Which of them to begin with.
        :param default_seconds: How long to show the last slide, when nothing was chosen before.
        :param runner: The ``ActionRunner``.
        """
        super().__init__(parent, QtCore.Qt.WindowSystemMenuHint | QtCore.Qt.WindowTitleHint |
                         QtCore.Qt.WindowCloseButtonHint)
        self.items = items
        self.runner = runner
        self.choices = [Choices(item, items, default_seconds) for item in items]
        self.chosen = None
        self.test_failure = ''
        # While an item is shown, the widgets change without the user
        self.is_showing = False
        self.rows = []
        self.setObjectName('automation_dialog')
        self.setWindowTitle(translate('ServiceAutomationPlugin', 'Service Automation'))
        # The size of the text differs a lot between computers
        line = self.fontMetrics().height()
        screen = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.resize(min(52 * line, screen.width() * 9 // 10), min(35 * line, screen.height() * 9 // 10))
        self.item_list = QtWidgets.QListWidget(self)
        # Lists can have a font of their own, which is far smaller on some screens. Qt only draws with this one when its
        # family and size are set, and not inherited.
        font = self.font()
        font.setFamily(font.family())
        font.setPointSizeF(font.pointSizeF())
        self.item_list.setFont(font)
        self.item_list.setItemDelegate(ItemDelegate(self.item_list))
        self.item_list.setFixedWidth(min(16 * line, self.width() // 3))
        self.item_list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        for choices in self.choices:
            self.item_list.addItem('')
            self.item_list.item(self.item_list.count() - 1).setData(ACTIONS_ITEM_ROLE, choices.is_actions_item)
        steps = QtWidgets.QWidget(self)
        self.steps_layout = QtWidgets.QVBoxLayout(steps)
        self.add_name(steps)
        self.add_start(steps)
        self.add_actions(steps)
        self.add_end(steps)
        self.steps_layout.addStretch()
        self.scroll_area = QtWidgets.QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll_area.setWidget(steps)
        columns = QtWidgets.QHBoxLayout()
        columns.addWidget(self.item_list)
        columns.addWidget(self.scroll_area, 1)
        self.obs_dot = QtWidgets.QLabel('\u25cf', self)
        self.obs_label = QtWidgets.QLabel(self)
        self.obs_button = QtWidgets.QPushButton(translate('ServiceAutomationPlugin', 'Set Up OBS...'), self)
        self.obs_button.setAutoDefault(False)
        self.obs_button.clicked.connect(self.on_set_up_obs)
        self.button_box = create_button_box(self, 'button_box', ['cancel', 'ok'])
        bottom = QtWidgets.QHBoxLayout()
        bottom.addWidget(self.obs_dot)
        bottom.addWidget(self.obs_label)
        bottom.addWidget(self.obs_button)
        bottom.addWidget(self.button_box, 1)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(columns, 1)
        layout.addLayout(bottom)
        for number in range(len(items)):
            self.show_summary(number)
        self.item_list.currentRowChanged.connect(self.show_item)
        self.item_list.setCurrentRow(position)
        self.runner.obs.changed.connect(self.show_obs)
        self.runner.failed.connect(self.on_test_failed)
        self.runner.test_sequence.changed.connect(self.show_test)
        self.finished.connect(self.runner.test_sequence.stop)
        self.show_obs()

    @property
    def position(self):
        """
        Which item is selected.
        """
        return self.item_list.currentRow()

    def add_name(self, parent):
        """
        Add the name of an item that only does actions. Others have one already.
        """
        self.name_label = QtWidgets.QLabel(translate('ServiceAutomationPlugin', 'Name:'), parent)
        self.name_edit = QtWidgets.QLineEdit(parent)
        self.name_label.setBuddy(self.name_edit)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.name_label)
        row.addWidget(self.name_edit, 1)
        self.steps_layout.addLayout(row)
        self.steps_layout.addSpacing(6)
        self.name_edit.textChanged.connect(self.on_name)

    def add_start(self, parent):
        """
        Add the step about when the item starts.
        """
        self.start_step = Step(parent, 'mdi.clock-outline', '')
        self.steps_layout.addWidget(self.start_step)
        self.check_box = QtWidgets.QCheckBox(translate('ServiceAutomationPlugin', 'By itself at'), self.start_step)
        self.time_edit = QtWidgets.QTimeEdit(self.start_step)
        self.time_edit.setDisplayFormat(QtCore.QLocale.system().timeFormat(QtCore.QLocale.ShortFormat))
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.check_box)
        row.addWidget(self.time_edit)
        row.addStretch()
        self.start_step.content.addLayout(row)
        self.hint_label = QtWidgets.QLabel(self.start_step)
        self.hint_label.setWordWrap(True)
        self.start_step.content.addWidget(self.hint_label)
        self.check_box.toggled.connect(self.on_start)
        self.time_edit.timeChanged.connect(self.on_start)

    def add_actions(self, parent):
        """
        Add the step about what the item does when it goes live.
        """
        self.actions_step = Step(parent, 'mdi.flash', '')
        self.steps_layout.addWidget(self.actions_step)
        self.no_actions_label = QtWidgets.QLabel(self.actions_step)
        self.no_actions_label.setWordWrap(True)
        self.actions_step.content.addWidget(self.no_actions_label)
        self.rows_layout = QtWidgets.QVBoxLayout()
        self.rows_layout.setSpacing(5)
        self.actions_step.content.addLayout(self.rows_layout)
        self.scene_label = QtWidgets.QLabel(self.actions_step)
        self.scene_label.setWordWrap(True)
        self.scene_label.setTextFormat(QtCore.Qt.PlainText)
        self.actions_step.content.addWidget(self.scene_label)
        self.add_button = QtWidgets.QPushButton(translate('ServiceAutomationPlugin', 'Add Action'), self.actions_step)
        self.add_button.setAutoDefault(False)
        self.add_menu = QtWidgets.QMenu(self.add_button)
        self.add_menu_actions = {}
        color = self.palette().color(QtGui.QPalette.Text)
        for kind in KINDS:
            self.add_menu_actions[kind] = self.add_menu.addAction(
                qta.icon(ICONS[kind], color=color), kind_text(kind), lambda kind=kind: self.on_add(kind))
        self.add_button.setMenu(self.add_menu)
        self.templates_button = QtWidgets.QPushButton(translate('ServiceAutomationPlugin', 'Templates'),
                                                      self.actions_step)
        self.templates_button.setToolTip(translate(
            'ServiceAutomationPlugin', 'Save these actions to use them again, or add those of a template.'))
        self.templates_button.setAutoDefault(False)
        self.templates_menu = QtWidgets.QMenu(self.templates_button)
        self.templates_menu.aboutToShow.connect(self.show_templates)
        self.templates_button.setMenu(self.templates_menu)
        self.test_button = QtWidgets.QPushButton(translate('ServiceAutomationPlugin', 'Test Now'), self.actions_step)
        self.test_button.setToolTip(translate(
            'ServiceAutomationPlugin', 'Do these actions now, without showing the item. Waits are short.'))
        self.test_button.setAutoDefault(False)
        self.test_button.clicked.connect(self.on_test)
        self.test_label = QtWidgets.QLabel(self.actions_step)
        self.test_label.setTextFormat(QtCore.Qt.PlainText)
        self.test_label.setWordWrap(True)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.add_button)
        row.addWidget(self.templates_button)
        row.addWidget(self.test_button)
        row.addWidget(self.test_label, 1)
        self.actions_step.content.addLayout(row)

    def add_end(self, parent):
        """
        Add the step about what happens when the item ends.
        """
        self.end_step = Step(parent, 'mdi.flag', '', is_last=True)
        self.steps_layout.addWidget(self.end_step)
        self.no_end_label = QtWidgets.QLabel(translate(
            'ServiceAutomationPlugin', 'Nothing can be chosen here, as OpenLP is not told when a presentation ends.'
        ), self.end_step)
        self.no_end_label.setWordWrap(True)
        self.end_step.content.addWidget(self.no_end_label)
        self.end_combo_box = QtWidgets.QComboBox(self.end_step)
        self.item_combo_box = QtWidgets.QComboBox(self.end_step)
        self.item_combo_box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.end_combo_box, 1)
        row.addWidget(self.item_combo_box, 1)
        self.end_step.content.addLayout(row)
        self.seconds_label = QtWidgets.QLabel(self.end_step)
        self.seconds_spin_box = QtWidgets.QSpinBox(self.end_step)
        self.seconds_spin_box.setSuffix(translate('ServiceAutomationPlugin', ' s'))
        self.seconds_label.setBuddy(self.seconds_spin_box)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.seconds_label)
        row.addWidget(self.seconds_spin_box)
        row.addStretch()
        self.end_step.content.addLayout(row)
        self.end_combo_box.currentIndexChanged.connect(self.on_end)
        self.item_combo_box.currentIndexChanged.connect(self.on_end)
        self.seconds_spin_box.valueChanged.connect(self.on_end)

    def show_item(self, position):
        """
        Show what is chosen for an item.
        """
        self.is_showing = True
        chosen = self.chosen = self.choices[position]
        self.show_titles()
        self.check_box.setChecked(chosen.starts)
        self.time_edit.setTime(QtCore.QTime.fromString(chosen.time, 'HH:mm'))
        self.end_combo_box.clear()
        for action in chosen.possible:
            self.end_combo_box.addItem(action_text(action), action)
        self.item_combo_box.clear()
        for number, choices in enumerate(self.choices, start=1):
            if choices is not chosen:
                self.item_combo_box.addItem(f'{number}. {choices.title()}', choices.item)
        if chosen.has_lost_target:
            self.item_combo_box.addItem(translate('ServiceAutomationPlugin', 'Removed Item'), None)
        if chosen.action == Action.Item:
            self.item_combo_box.setCurrentIndex(next(
                index for index in range(self.item_combo_box.count())
                if self.item_combo_box.itemData(index) is chosen.target))
        if not self.item_combo_box.count():
            # Nowhere to go to
            self.end_combo_box.removeItem(self.end_combo_box.findData(Action.Item))
        self.end_combo_box.setCurrentIndex(max(self.end_combo_box.findData(chosen.action), 0))
        ends_itself = has_own_end(chosen.item)
        self.seconds_label.setText(
            translate('ServiceAutomationPlugin', 'Wait after the end:') if ends_itself else
            translate('ServiceAutomationPlugin', 'After the last slide was shown for'))
        self.seconds_spin_box.setRange(0 if ends_itself else 1, MAX_SECONDS)
        self.seconds_spin_box.setValue(chosen.seconds)
        self.is_showing = False
        self.runner.test_sequence.stop()
        self.test_failure = ''
        self.show_test()
        self.show_rows()
        self.show_state()

    def show_titles(self):
        """
        Name the steps. An item that only does actions does not go live.
        """
        is_only_actions = self.chosen.is_actions_item
        self.name_label.setVisible(is_only_actions)
        self.name_edit.setVisible(is_only_actions)
        self.name_edit.setText(self.chosen.name if is_only_actions else '')
        if is_only_actions:
            titles = (translate('ServiceAutomationPlugin', 'Runs'),
                      translate('ServiceAutomationPlugin', 'What it does'),
                      translate('ServiceAutomationPlugin', 'When everything is done'))
            text = translate('ServiceAutomationPlugin',
                             'Nothing yet. What is live stays live while it does its actions.')
        else:
            titles = (translate('ServiceAutomationPlugin', 'Starts'),
                      translate('ServiceAutomationPlugin', 'When it goes live'),
                      translate('ServiceAutomationPlugin', 'When it ends'))
            text = translate('ServiceAutomationPlugin',
                             'Only the item is shown. Add an action to switch the camera in OBS, for example.')
        for step, title in zip((self.start_step, self.actions_step, self.end_step), titles):
            step.title_label.setText(title)
        self.no_actions_label.setText(text)

    def on_name(self, name):
        """
        The user changed the name.
        """
        if not self.is_showing:
            self.chosen.name = name
            self.show_summary(self.position)

    def show_rows(self):
        """
        Show the actions of the item.
        """
        for row in self.rows:
            self.rows_layout.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows = []
        for action in self.chosen.actions:
            row = ActionRow(self.actions_step, action, self.runner.obs)
            row.changed.connect(self.show_state)
            row.removed.connect(self.on_remove)
            row.moved.connect(self.on_move)
            row.move_buttons[-1].setEnabled(action is not self.chosen.actions[0])
            row.move_buttons[1].setEnabled(action is not self.chosen.actions[-1])
            self.rows_layout.addWidget(row)
            self.rows.append(row)

    def show_state(self):
        """
        Show what follows from what is chosen.
        """
        chosen = self.chosen
        self.start_step.set_used(chosen.starts)
        self.time_edit.setEnabled(chosen.starts)
        self.show_hint()
        self.actions_step.set_used(bool(chosen.actions))
        self.no_actions_label.setHidden(bool(chosen.actions))
        self.test_button.setVisible(bool(chosen.actions))
        self.show_unknown_scenes()
        has_end = chosen.action != Action.Nothing
        self.end_step.set_used(has_end)
        self.no_end_label.setHidden(bool(chosen.possible))
        self.end_combo_box.setVisible(bool(chosen.possible))
        self.item_combo_box.setVisible(chosen.action == Action.Item)
        # The actions can have waits of their own
        has_seconds = has_end and not chosen.is_actions_item
        self.seconds_label.setVisible(has_seconds)
        self.seconds_spin_box.setVisible(has_seconds)
        self.show_summary(self.position)

    def show_hint(self):
        """
        Say how long it takes, so that a time that is over for today stands out.
        """
        if not self.chosen.starts:
            self.hint_label.setText(translate('ServiceAutomationPlugin', 'Only when you run it.')
                                    if self.chosen.is_actions_item else
                                    translate('ServiceAutomationPlugin', 'Only when you show it.'))
            return
        now = datetime.now()
        minutes = int((next_moment(self.chosen.time, now) - now).total_seconds()) // 60
        self.hint_label.setText(translate(
            'ServiceAutomationPlugin', 'That is in {hours} h {minutes} min. OpenLP has to be open with this service.'
        ).format(hours=minutes // 60, minutes=minutes % 60))

    def show_unknown_scenes(self):
        """
        Warn about scenes that were renamed or removed in OBS.
        """
        obs = self.runner.obs
        names = [action.value for action in self.chosen.actions
                 if action.kind == Kind.Scene and action.value and action.value not in obs.scenes]
        is_wrong = obs.state == ObsState.Connected and bool(names)
        if is_wrong:
            self.scene_label.setText(translate('ServiceAutomationPlugin', 'OBS has no scene "{name}"').format(
                name=names[0]))
        self.scene_label.setVisible(is_wrong)

    def show_summary(self, position):
        """
        Show in the list what is chosen for an item.
        """
        self.item_list.item(position).setText(f'{position + 1}. {self.choices[position].title()}')
        summary = self.choices[position].summary(self.items)
        self.item_list.item(position).setData(SUMMARY_ROLE, summary)
        self.item_list.item(position).setToolTip(summary)

    def show_obs(self):
        """
        Show how it is with the connection, and the scenes.
        """
        text, color = {
            ObsState.NotSetUp: (translate('ServiceAutomationPlugin', 'OBS is not set up'), '#808080'),
            ObsState.Connecting: (translate('ServiceAutomationPlugin', 'Connecting to OBS...'), '#808080'),
            ObsState.Connected: (translate('ServiceAutomationPlugin', 'OBS is connected'), '#46c46a'),
            ObsState.WrongPassword: (translate('ServiceAutomationPlugin', 'OBS did not accept the password'),
                                     '#f0a020'),
            ObsState.Unreachable: (translate('ServiceAutomationPlugin', 'OBS does not answer'), '#f0a020'),
        }[self.runner.obs.state]
        self.obs_label.setText(text)
        self.obs_dot.setStyleSheet(f'color: {color}')
        for row in self.rows:
            row.show_scenes()
        self.show_unknown_scenes()

    def on_start(self):
        """
        The user chose whether the item starts by itself, or when.
        """
        if not self.is_showing:
            self.chosen.starts = self.check_box.isChecked()
            self.chosen.time = self.time_edit.time().toString('HH:mm')
            self.show_state()

    def on_add(self, kind):
        """
        The user wants another action.
        """
        obs = self.runner.obs
        value = {Kind.Scene: obs.current_scene, Kind.Recording: START, Kind.Stream: START,
                 Kind.Wait: '10'}.get(kind, '')
        self.chosen.actions.append(ItemAction(kind, value))
        self.show_rows()
        self.show_state()
        self.rows[-1].editor.setFocus()

    def show_templates(self):
        """
        Fill the menu of the templates.
        """
        menu = self.templates_menu
        menu.clear()
        templates = load_templates(self.runner.settings)
        for name, actions in templates.items():
            menu.addAction(menu_text(name), lambda name=name, actions=actions: self.on_template(name, actions))
        menu.addSeparator()
        action = menu.addAction(translate('ServiceAutomationPlugin', '&Save as Template...'), self.on_save_template)
        action.setEnabled(bool(self.chosen.filled_actions()))
        delete_menu = menu.addMenu(translate('ServiceAutomationPlugin', '&Delete Template'))
        delete_menu.setEnabled(bool(templates))
        for name in templates:
            delete_menu.addAction(menu_text(name), lambda name=name: self.on_delete_template(name))

    def on_template(self, name, actions):
        """
        The user wants the actions of a template, after those that there are.
        """
        self.chosen.actions += [ItemAction(action.kind, action.value) for action in actions]
        if self.chosen.is_actions_item and self.chosen.name == self.chosen.item.title and \
                len(self.chosen.actions) == len(actions):
            # A new item, which has no name of its own yet
            self.name_edit.setText(name)
        self.show_rows()
        self.show_state()

    def on_save_template(self):
        """
        Keep the actions as they are in the window. That is not part of the service, so it does not wait for OK.
        """
        title = translate('ServiceAutomationPlugin', 'Save as Template')
        name, is_ok = QtWidgets.QInputDialog.getText(
            self, title,
            translate('ServiceAutomationPlugin', 'Name (it is kept on this computer, for every service):'),
            text=self.chosen.title())
        name = name.strip()
        if not is_ok or not name:
            return
        if name in load_templates(self.runner.settings) and not self.confirm(
                title, translate('ServiceAutomationPlugin', 'There is a template "{name}" already. Replace it?').format(
                    name=name)):
            return
        save_template(self.runner.settings, name, self.chosen.filled_actions())

    def on_delete_template(self, name):
        """
        The user does not need a template anymore. Items that were made with it keep their actions.
        """
        question = translate('ServiceAutomationPlugin',
                             'Delete the template "{name}"? Items made with it keep their actions.')
        if self.confirm(translate('ServiceAutomationPlugin', 'Delete Template'), question.format(name=name)):
            delete_template(self.runner.settings, name)

    def confirm(self, title, question):
        """
        :return: Whether the user says yes.
        """
        return QtWidgets.QMessageBox.question(
            self, title, question, QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No) == QtWidgets.QMessageBox.Yes

    def on_remove(self, action):
        """
        The user does not want an action anymore.
        """
        self.chosen.actions = [other for other in self.chosen.actions if other is not action]
        self.show_rows()
        self.show_state()

    def on_move(self, action, step):
        """
        The user wants an action to be done earlier or later.

        :param action: The ``ItemAction``.
        :param step: -1 for earlier, 1 for later.
        """
        actions = self.chosen.actions
        position = next(position for position, other in enumerate(actions) if other is action)
        actions.insert(position + step, actions.pop(position))
        self.show_rows()
        self.show_state()

    def show_test(self):
        """
        Show what the actions that are tried wait for, or what did not work.
        """
        self.test_label.setText(wait_text(self.runner.test_sequence) or self.test_failure)

    def on_test_failed(self, text):
        """
        An action did not work.
        """
        self.test_failure = text
        self.show_test()

    def on_test(self):
        """
        Do the actions as they are in the window.
        """
        self.test_failure = ''
        self.show_test()
        actions = [ItemAction(action.kind, action.value) for action in self.chosen.filled_actions()]
        if self.runner.goes_on_air(actions):
            question = translate('ServiceAutomationPlugin', 'This really starts the stream in OBS. Go on air?')
        elif self.runner.obs.is_streaming and ItemAction(Kind.Stream, STOP) in actions:
            question = translate('ServiceAutomationPlugin', 'OBS is on air, and this ends the stream. Do that?')
        else:
            question = None
        if question is None or self.confirm(translate('ServiceAutomationPlugin', 'Test Now'), question):
            self.runner.test(actions)

    def on_end(self):
        """
        The user chose what happens when the item ends.
        """
        if not self.is_showing:
            self.chosen.action = self.end_combo_box.currentData()
            self.chosen.target = self.item_combo_box.currentData() if self.chosen.action == Action.Item else None
            self.chosen.seconds = self.seconds_spin_box.value()
            self.show_state()

    def on_set_up_obs(self):
        """
        Let the user say where OBS is. That is not part of the service, so it is kept when this window is cancelled.
        """
        dialog = ObsDialog(self, self.runner.settings)
        if dialog.exec():
            self.runner.connect_obs()
        dialog.deleteLater()

    def has_changed(self):
        """
        Whether the user chose something else for any item.
        """
        return any(choices.has_changed() for choices in self.choices)

    def accept(self):
        """
        Keep the choices of all items.
        """
        for choices in self.choices:
            if choices.has_changed():
                choices.save()
        super().accept()
