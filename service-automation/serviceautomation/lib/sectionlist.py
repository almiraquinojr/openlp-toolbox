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
The sections in the list of the service: drawing and folding them, their menu, and moving them and their items.

A heading is drawn above the row of the first item of its section, as a part of that row. The rows stay OpenLP's own.
"""
import qtawesome as qta
from PyQt5 import QtCore, QtGui, QtWidgets, sip

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.lib.ui import create_widget_action
from openlp.core.ui.servicemanager import ServiceManagerList

from .rowmarks import draw_row, drawing_font
from .sections import COLOURS, Keeper, Order, Section, get_heading, keepers, next_colour, section_at

ICON = 'mdi.format-list-text'
# What is dragged when it is a section. OpenLP has a text for its items.
SECTION_MIME = 'application/x-openlp-toolbox-section'
ITEM_TEXT = 'ServiceManager'
STRIPE = 5
LINE = 3
# Of what is dragged, in its old place
DRAGGED_OPACITY = .45
# How close to the edge of the list a drag scrolls it
SCROLL_EDGE = 14
# The attribute of OpenLP's list with the SectionList that draws in it
VIEW = 'section_list'


def colour_name(name):
    """
    :return: What the user calls a colour.
    """
    return {
        'grey': translate('ServiceAutomationPlugin', 'Grey'),
        'red': translate('ServiceAutomationPlugin', 'Red'),
        'orange': translate('ServiceAutomationPlugin', 'Orange'),
        'yellow': translate('ServiceAutomationPlugin', 'Yellow'),
        'green': translate('ServiceAutomationPlugin', 'Green'),
        'teal': translate('ServiceAutomationPlugin', 'Teal'),
        'purple': translate('ServiceAutomationPlugin', 'Purple'),
        'pink': translate('ServiceAutomationPlugin', 'Pink')
    }[name]


def draw_in_the_list():
    """
    Let a ``SectionList`` draw at the left of OpenLP's rows. This has to happen before the list is on the screen for the
    first time: PyQt remembers when a class does not have a method, and does not look again.
    """
    if hasattr(ServiceManagerList.drawBranches, VIEW):
        return

    def draw_branches(self, painter, rect, index):
        view = getattr(self, VIEW, None)
        if view is not None:
            rect = view.draw_left(painter, rect, index)
        if rect.height() > 0:
            QtWidgets.QTreeWidget.drawBranches(self, painter, rect, index)

    setattr(draw_branches, VIEW, True)
    ServiceManagerList.drawBranches = draw_branches


class SectionDelegate(QtWidgets.QStyledItemDelegate):
    """
    Draws the rows of the service, some of them with a heading above it.
    """
    def __init__(self, view, parent):
        """
        :param view: The ``SectionList``.
        :param parent: OpenLP's list.
        """
        super().__init__(parent)
        self.view = view

    def sizeHint(self, option, index):
        """
        How high a row is. The rows of a folded section have no height, as Qt cannot select a hidden one, and OpenLP
        selects the item that it goes to.
        """
        size = super().sizeHint(option, index)
        marks = self.view.marks_at(index)
        # The second line
        extra = option.fontMetrics.height() if marks is not None and marks.is_busy else 0
        height = 0 if self.view.is_folded_away(index) else size.height() + extra
        return QtCore.QSize(size.width(), height + self.view.heading_height(index))

    def paint(self, painter, option, index):
        """
        Draw a row.
        """
        heading_height = self.view.heading_height(index)
        painter.save()
        if self.view.is_dragged(index):
            painter.setOpacity(DRAGGED_OPACITY)
        if heading_height:
            self.view.draw_heading(painter, option, index.row())
        if not self.view.is_folded_away(index):
            row = QtWidgets.QStyleOptionViewItem(option)
            row.rect = option.rect.adjusted(0, heading_height, 0, 0)
            marks = self.view.marks_at(index)
            if marks is None:
                super().paint(painter, row, index)
            else:
                self.initStyleOption(row, index)
                draw_row(painter, row, marks)
        painter.restore()


class SectionList(QtCore.QObject, RegistryProperties):
    """
    Adds sections to OpenLP's list of the service.
    """
    def __init__(self, marks_of):
        """
        Prepare it. Nothing changes before ``add()``.

        :param marks_of: Called with a ``ServiceItem`` and all items, for the ``RowMarks`` of its row.
        """
        super().__init__()
        self.marks_of = marks_of
        self.keeper = Keeper()
        self.tree = self.service_manager.service_manager_list
        # The ids of the sections that are folded
        self.folded = set()
        self.action = None
        self.menu = None
        self.name_edit = None
        # The section whose heading the mouse button went down on
        self.pressed = None
        self.pressed_at = None
        # What is dragged now: a Section, or the position of an item
        self.dragged = None
        self.line = None
        self.drag_label = None
        self.original_delegate = None
        self.slots = []

    @property
    def items(self):
        """
        The items of the service.
        """
        return [entry['service_item'] for entry in self.service_manager.service_items]

    def add(self):
        """
        Show the sections in the list, and have the buttons under it know them.
        """
        manager, tree = self.service_manager, self.tree
        self.action = create_widget_action(
            manager.menu, text=translate('ServiceAutomationPlugin', 'Add &Section Above'), icon=qta.icon(ICON),
            triggers=self.on_add)
        # create_widget_action() puts it at the end
        manager.menu.removeAction(self.action)
        manager.menu.insertAction(manager.auto_play_slides_menu.menuAction(), self.action)
        manager.menu.aboutToShow.connect(self.on_menu)
        self.original_delegate = tree.itemDelegate()
        tree.setItemDelegate(SectionDelegate(self, tree))
        setattr(tree, VIEW, self)
        tree.viewport().installEventFilter(self)
        tree.currentItemChanged.connect(self.on_current_changed)
        # These do not take the mouse, so that the list still gets what is dragged over them
        self.line = QtWidgets.QFrame(tree.viewport())
        self.line.setStyleSheet('background: palette(text); border: 1px solid palette(base);')
        self.drag_label = QtWidgets.QLabel(tree.viewport())
        self.drag_label.setStyleSheet(
            'background: palette(tool-tip-base); color: palette(tool-tip-text); border: 1px solid palette(text); '
            'padding: 2px 6px;')
        for widget in (self.line, self.drag_label):
            widget.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
            widget.hide()
        # The buttons were connected to the methods themselves, so replacing those would do nothing
        self.slots = [(manager.move_top_action, manager.on_service_top, self.on_top),
                      (manager.move_up_action, manager.on_service_up, self.on_up),
                      (manager.move_down_action, manager.on_service_down, self.on_down),
                      (manager.move_bottom_action, manager.on_service_end, self.on_bottom),
                      (manager.delete_action, manager.on_delete_from_service, self.on_delete)]
        for action, original, own in self.slots:
            action.triggered.disconnect(original)
            action.triggered.connect(own)
        # The list calls this one for the Delete key
        manager.on_delete_from_service = self.on_delete
        manager.expand_action.triggered.connect(self.unfold_all)
        manager.collapse_action.triggered.connect(self.fold_all)
        self.live_controller.slidecontroller_changed.connect(self.on_live_changed)
        keepers.add(self)
        self.pass_on()
        self.lay_out()

    def remove(self):
        """
        Take all of that away again. The items keep their headings.
        """
        manager, tree = self.service_manager, self.tree
        self.end_naming()
        keepers.discard(self)
        self.live_controller.slidecontroller_changed.disconnect(self.on_live_changed)
        manager.expand_action.triggered.disconnect(self.unfold_all)
        manager.collapse_action.triggered.disconnect(self.fold_all)
        # Uncovers the class's own method
        del manager.on_delete_from_service
        for action, original, own in self.slots:
            action.triggered.disconnect(own)
            action.triggered.connect(original)
        for widget in (self.line, self.drag_label):
            widget.deleteLater()
        tree.currentItemChanged.disconnect(self.on_current_changed)
        tree.viewport().removeEventFilter(self)
        delattr(tree, VIEW)
        delegate = tree.itemDelegate()
        tree.setItemDelegate(self.original_delegate)
        delegate.deleteLater()
        manager.menu.aboutToShow.disconnect(self.on_menu)
        manager.menu.removeAction(self.action)
        self.action.deleteLater()
        self.action = None
        if self.menu is not None:
            self.menu.deleteLater()
            self.menu = None
        self.lay_out()

    def pass_on(self):
        """
        Keep the headings of items that are gone. Called before the list is drawn again, and before an item is saved.
        """
        self.keeper.pass_on(self.service_manager.service_items)

    def before_repaint(self):
        """
        The rows are about to be made again.
        """
        self.end_naming()
        self.pass_on()

    # ---- What is where

    def section_of(self, index):
        """
        :param index: The ``QModelIndex`` of an item, or of one of its slides.
        :return: The ``Section`` that it is in, or None.
        """
        return section_at(self.items, (index.parent() if index.parent().isValid() else index).row())

    def heading_at(self, index):
        """
        :return: The ``Section`` with its heading in this row, or None.
        """
        if index.parent().isValid():
            return None
        entries = self.service_manager.service_items
        return get_heading(entries[index.row()]['service_item']) if index.row() < len(entries) else None

    def marks_at(self, index):
        """
        :return: The ``RowMarks`` of this row, or None for a slide.
        """
        items = self.items
        if index.parent().isValid() or index.row() >= len(items):
            return None
        return self.marks_of(items[index.row()], items)

    def heading_font(self, is_bold=True):
        """
        The font of the list, to draw with.

        :param is_bold: Whether it is for the title.
        """
        font = drawing_font(self.tree)
        font.setBold(is_bold)
        return font

    def heading_height(self, index):
        """
        :return: How high the heading in this row is, or 0.
        """
        if self.heading_at(index) is None:
            return 0
        return QtGui.QFontMetrics(self.heading_font()).height() + 4

    def is_folded_away(self, index):
        """
        Whether only the heading of the section is to be seen, and not this row.
        """
        section = self.section_of(index)
        return section is not None and section.id in self.folded

    def is_dragged(self, index):
        """
        Whether the row is dragged now, or a section with it.
        """
        if isinstance(self.dragged, Section):
            return self.section_of(index) is self.dragged
        return self.dragged is not None and self.dragged == (
            index.parent() if index.parent().isValid() else index).row()

    def heading_rect(self, position):
        """
        :param position: Of the item with the heading.
        :return: Where the heading is, or an empty rectangle.
        """
        index = self.tree.model().index(position, 0)
        row = self.tree.visualRect(index)
        return QtCore.QRect(0, row.top(), self.tree.viewport().width(), self.heading_height(index))

    def section_under(self, point):
        """
        :param point: Where the mouse is in the list.
        :return: The ``Section`` with its heading there, or None.
        """
        index = self.tree.indexAt(point)
        if not index.isValid() or not self.heading_rect(index.row()).contains(point):
            return None
        return self.heading_at(index)

    def position_of(self, section):
        """
        :return: The position of the first item of a section.
        """
        return next(position for position, item in enumerate(self.items) if get_heading(item) is section)

    def bottom_of(self, position):
        """
        :return: Where the row of an item ends, with the slides under it.
        """
        row = self.tree.topLevelItem(position)
        if row.isExpanded() and row.childCount():
            row = row.child(row.childCount() - 1)
        rect = self.tree.visualItemRect(row)
        return rect.top() + rect.height()

    # ---- Drawing

    def mirrored(self, rect):
        """
        :return: The rectangle, on the other side when the language is written from right to left.
        """
        return QtWidgets.QStyle.visualRect(self.tree.layoutDirection(), self.tree.viewport().rect(), rect)

    def draw_heading(self, painter, option, position):
        """
        Draw the heading above an item.

        :param painter: The ``QPainter`` of the row.
        :param option: The ``QStyleOptionViewItem`` of the row.
        :param position: The position of the item.
        """
        section = get_heading(self.items[position])
        rect = self.heading_rect(position)
        rect.moveTop(option.rect.top())
        painter.save()
        # It begins left of the item
        painter.setClipping(False)
        painter.fillRect(rect, QtGui.QColor(COLOURS[section.colour]))
        painter.setPen(QtCore.Qt.white)
        is_folded = section.id in self.folded
        size = max(rect.height() // 5, 3)
        middle = QtCore.QPointF(self.mirrored(QtCore.QRect(0, rect.top(), 20, rect.height())).center())
        side = -1 if self.tree.isRightToLeft() else 1
        points = [(-size / 2 * side, -size), (size / 2 * side, 0), (-size / 2 * side, size)] if is_folded else [
            (-size, -size / 2), (0, size / 2), (size, -size / 2)]
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setBrush(QtCore.Qt.white)
        painter.drawPolygon(QtGui.QPolygonF([middle + QtCore.QPointF(x, y) for x, y in points]))
        text = self.count_text(section)
        painter.setFont(self.heading_font(is_bold=False))
        width = painter.fontMetrics().horizontalAdvance(text)
        painter.drawText(self.mirrored(QtCore.QRect(rect.right() - width - 8, rect.top(), width + 4, rect.height())),
                         QtCore.Qt.AlignCenter, text)
        painter.setFont(self.heading_font())
        room = QtCore.QRect(21, rect.top(), max(rect.width() - 21 - width - 16, 0), rect.height())
        title = painter.fontMetrics().elidedText(section.title, QtCore.Qt.ElideRight, room.width())
        painter.drawText(self.mirrored(room), int(QtWidgets.QStyle.visualAlignment(
            self.tree.layoutDirection(), QtCore.Qt.AlignLeft) | QtCore.Qt.AlignVCenter), title)
        painter.restore()

    def count_text(self, section):
        """
        :return: What is at the right of a heading: how many items there are, or that a folded one is live.
        """
        if section.id in self.folded and self.live_controller.service_item is not None:
            live = self.live_controller.service_item.unique_identifier
            order = Order(self.service_manager.service_items)
            if any(own is section and entry['service_item'].unique_identifier == live for entry, own in order.pairs):
                return translate('ServiceAutomationPlugin', 'live')
        return str(Order(self.service_manager.service_items).size(section))

    def draw_left(self, painter, rect, index):
        """
        Draw the colour of the section at the left of a row.

        :param painter: The ``QPainter`` of the row.
        :param rect: The room at the left of the row.
        :param index: The ``QModelIndex`` of the row.
        :return: What is left of the room for OpenLP.
        """
        if self.is_folded_away(index):
            return QtCore.QRect()
        section = self.section_of(index)
        rect = rect.adjusted(0, self.heading_height(index), 0, 0)
        if section is not None:
            painter.save()
            if self.is_dragged(index):
                painter.setOpacity(DRAGGED_OPACITY)
            painter.fillRect(self.mirrored(QtCore.QRect(0, rect.top(), STRIPE, rect.height())),
                             QtGui.QColor(COLOURS[section.colour]))
            painter.restore()
        return rect

    def lay_out(self):
        """
        Give all rows their height again.
        """
        self.tree.doItemsLayout()

    def on_live_changed(self):
        """
        A folded section says that it is live.
        """
        if self.folded:
            self.tree.viewport().update()

    # ---- Folding

    def toggle(self, section):
        """
        Fold a section, or open it.
        """
        self.folded ^= {section.id}
        self.lay_out()

    def unfold(self, section):
        """
        Open a section.
        """
        if section is not None and section.id in self.folded:
            self.folded.remove(section.id)
            self.lay_out()

    def unfold_all(self, checked=False):
        """
        Open all sections.
        """
        self.folded.clear()
        self.lay_out()

    def fold_all(self, checked=False):
        """
        Fold all sections.
        """
        self.folded = {section.id for section in Order(self.service_manager.service_items).sections()}
        self.lay_out()

    def on_current_changed(self, current, previous):
        """
        Open the section of an item that is selected, by the user or because the service goes on to it.
        """
        # When the list gets the focus, Qt makes the first row the current one, without selecting it
        if current is not None and current.isSelected():
            self.unfold(self.section_of(self.tree.indexFromItem(current)))

    # ---- The menus

    def on_menu(self):
        """
        An item that is the first of its section already has a heading above it.
        """
        item = self.service_manager.get_service_item()
        self.action.setEnabled(bool(item) and get_heading(item) is None)

    def on_add(self, checked=False):
        """
        Begin a new section at the selected item, and let the user name it.
        """
        position = self.service_manager.find_service_item()[0]
        if position == -1 or get_heading(self.items[position]) is not None:
            return
        section = Section(translate('ServiceAutomationPlugin', 'New Section'), next_colour(self.items))
        order = Order(self.service_manager.service_items)
        order.begin(position, section)
        self.change_headings(order)
        self.begin_naming(section)

    def make_menu(self, section):
        """
        :return: The menu of a heading.
        """
        if self.menu is not None:
            self.menu.deleteLater()
        self.menu = menu = QtWidgets.QMenu(self.tree)
        sections = Order(self.service_manager.service_items).sections()
        at = sections.index(section)
        menu.addAction(translate('ServiceAutomationPlugin', '&Rename Section'), lambda: self.begin_naming(section))
        menu.addSeparator()
        choice = QtWidgets.QWidgetAction(menu)
        choice.setDefaultWidget(self.make_colours(section, menu))
        menu.addAction(choice)
        menu.addSeparator()
        up = menu.addAction(translate('ServiceAutomationPlugin', 'Move Section &Up'),
                            lambda: self.move_section(section, sections[at - 1]))
        up.setEnabled(at > 0)
        down = menu.addAction(
            translate('ServiceAutomationPlugin', 'Move Section &Down'),
            lambda: self.move_section(section, sections[at + 2] if at + 2 < len(sections) else None))
        down.setEnabled(at < len(sections) - 1)
        menu.addSeparator()
        menu.addAction(translate('ServiceAutomationPlugin', 'Remove Section, &Keep Its Items'),
                       lambda: self.on_remove(section))
        return menu

    def make_colours(self, section, menu):
        """
        :return: A widget for the menu, with a button for each colour.
        """
        widget = QtWidgets.QWidget(menu)
        layout = QtWidgets.QVBoxLayout(widget)
        layout.setContentsMargins(28, 4, 10, 6)
        layout.setSpacing(5)
        layout.addWidget(QtWidgets.QLabel(translate('ServiceAutomationPlugin', 'Colour'), widget))
        buttons = QtWidgets.QHBoxLayout()
        buttons.setSpacing(4)
        layout.addLayout(buttons)
        for name, colour in COLOURS.items():
            is_own = name == section.colour
            button = QtWidgets.QPushButton('\u2713' if is_own else '', widget)
            button.setObjectName(name)
            button.setFixedSize(20, 20)
            button.setStyleSheet(
                f'QPushButton {{background: {colour}; color: white; padding: 0; '
                f'border: 1px solid {"palette(text)" if is_own else colour};}} '
                'QPushButton:hover, QPushButton:focus {border: 2px solid palette(text);}')
            button.setToolTip(colour_name(name))
            button.setAccessibleName(colour_name(name))
            button.clicked.connect(lambda checked=False, name=name: self.on_colour(section, name))
            buttons.addWidget(button)
        return widget

    def on_colour(self, section, name):
        """
        Give a section another colour.
        """
        if self.menu is not None:
            self.menu.close()
        if name != section.colour:
            section.colour = name
            self.tree.viewport().update()
            self.service_manager.set_modified()

    def on_remove(self, section):
        """
        Remove a heading. The items stay.
        """
        order = Order(self.service_manager.service_items)
        order.dissolve(section)
        self.change_headings(order)

    def change_headings(self, order):
        """
        Show other headings, for the same items in the same order.
        """
        order.write()
        self.keeper.remember(self.service_manager.service_items)
        self.lay_out()
        self.service_manager.set_modified()

    # ---- The name

    def begin_naming(self, section):
        """
        Let the user type a name in the heading.
        """
        self.end_naming()
        position = self.position_of(section)
        self.tree.scrollToItem(self.tree.topLevelItem(position))
        room = self.heading_rect(position)
        edit = QtWidgets.QLineEdit(section.title, self.tree.viewport())
        edit.setAccessibleName(translate('ServiceAutomationPlugin', 'Name of the section'))
        edit.setTextMargins(0, 0, 0, 0)
        # Without a style of its own, it would be higher than the heading
        edit.setStyleSheet('QLineEdit {border: 1px solid palette(highlight); padding: 0 2px;}')
        edit.setGeometry(self.mirrored(QtCore.QRect(20, room.top(), room.width() - 20, room.height())))
        edit.section = section
        edit.installEventFilter(self)
        self.name_edit = edit
        edit.show()
        edit.selectAll()
        edit.setFocus()

    def end_naming(self, is_kept=True):
        """
        :param is_kept: Whether the section gets the name that was typed. It keeps the old one instead of none at all.
        """
        if self.name_edit is None:
            return
        # Hiding it takes its focus away, which calls this again
        edit, self.name_edit = self.name_edit, None
        title = ' '.join(edit.text().split())
        had_focus = edit.hasFocus()
        edit.hide()
        edit.deleteLater()
        if had_focus:
            self.tree.setFocus()
        if is_kept and title and title != edit.section.title:
            edit.section.title = title
            self.tree.viewport().update()
            self.service_manager.set_modified()

    def name_event(self, event):
        """
        Follow what happens in the field for the name.

        :return: Whether that is all that may happen.
        """
        if event.type() == QtCore.QEvent.ShortcutOverride:
            # OpenLP has shortcuts such as Enter for the list
            event.accept()
            return True
        if event.type() == QtCore.QEvent.FocusOut and event.reason() != QtCore.Qt.PopupFocusReason:
            self.end_naming()
        elif event.type() == QtCore.QEvent.KeyPress:
            if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter, QtCore.Qt.Key_Escape):
                self.end_naming(event.key() != QtCore.Qt.Key_Escape)
                return True
            # What the field does not use would go to the list, which would select another item
            return event.key() in (QtCore.Qt.Key_Up, QtCore.Qt.Key_Down)
        return False

    # ---- Moving

    def change_order(self, order, position):
        """
        Show another order.

        :param order: The ``Order``.
        :param position: The item to select.
        """
        manager = self.service_manager
        child = manager.find_service_item()[1]
        manager.service_items[:] = order.write()
        self.keeper.remember(manager.service_items)
        manager.repaint_service_list(position, child)
        manager.set_modified()

    def move(self, how):
        """
        Move the selected item.

        :param how: The method of ``Order`` that does it.
        """
        position = self.service_manager.find_service_item()[0]
        if position == -1:
            return
        order = Order(self.service_manager.service_items)
        before = list(order.pairs)
        position = how(order, position)
        if [(id(entry), section) for entry, section in before] != [
                (id(entry), section) for entry, section in order.pairs]:
            self.change_order(order, position)

    def on_top(self, checked=False):
        """
        Move the selected item to the top.
        """
        self.move(Order.top)

    def on_up(self, checked=False):
        """
        Move the selected item up.
        """
        self.move(Order.up)

    def on_down(self, checked=False):
        """
        Move the selected item down.
        """
        self.move(Order.down)

    def on_bottom(self, checked=False):
        """
        Move the selected item to the bottom.
        """
        self.move(Order.bottom)

    def move_section(self, section, before):
        """
        Move a section with its items.

        :param section: The ``Section``.
        :param before: The section that it goes before, or None for the end.
        """
        manager = self.service_manager
        order = Order(manager.service_items)
        sections = order.sections()
        at = sections.index(section)
        if section is before or before is (sections[at + 1] if at + 1 < len(sections) else None):
            return
        selected = manager.find_service_item()[0]
        entry = manager.service_items[selected] if selected != -1 else None
        order.move_section(section, before)
        position = next((position for position, pair in enumerate(order.pairs) if pair[0] is entry), -1)
        is_hidden = entry is not None and section_at(self.items, selected) in [
            own for own in sections if own.id in self.folded]
        folded = set(self.folded)
        self.change_order(order, position)
        if is_hidden:
            # Selecting the same item again is no reason to open its section
            self.folded = folded
            self.lay_out()

    def on_delete(self, checked=False):
        """
        Delete the selected item. In a folded section, first show which one that is.
        """
        manager = self.service_manager
        position = manager.find_service_item()[0]
        section = section_at(self.items, position) if position != -1 else None
        if section is not None and section.id in self.folded:
            self.unfold(section)
            self.tree.scrollToItem(self.tree.topLevelItem(position))
            return
        type(manager).on_delete_from_service(manager)

    # ---- The mouse

    def eventFilter(self, watched, event):
        """
        Have the headings react to the mouse, which are a part of a row for Qt.
        """
        # The list still gets events while OpenLP closes
        if sip.isdeleted(self.tree):
            return False
        if self.name_edit is not None and watched is self.name_edit:
            return self.name_event(event)
        if watched is not self.tree.viewport():
            return False
        handler = {
            QtCore.QEvent.MouseButtonPress: self.on_press,
            QtCore.QEvent.MouseMove: self.on_mouse_move,
            QtCore.QEvent.MouseButtonRelease: self.on_release,
            QtCore.QEvent.MouseButtonDblClick: self.on_double_click,
            QtCore.QEvent.ContextMenu: self.on_context_menu,
            QtCore.QEvent.ToolTip: self.on_tool_tip,
            QtCore.QEvent.DragEnter: self.on_drag,
            QtCore.QEvent.DragMove: self.on_drag,
            QtCore.QEvent.DragLeave: self.on_drag_leave,
            QtCore.QEvent.Drop: self.on_drop
        }.get(event.type())
        return bool(handler and handler(event))

    def on_press(self, event):
        """
        Do not select the item under the heading.
        """
        self.pressed = None
        section = self.section_under(event.pos())
        if section is None:
            return False
        # The field does not see a click outside of it
        self.end_naming()
        if event.button() == QtCore.Qt.LeftButton:
            self.pressed, self.pressed_at = section, event.pos()
        return True

    def on_mouse_move(self, event):
        """
        Begin to drag a section.
        """
        if self.pressed is None or not event.buttons() & QtCore.Qt.LeftButton:
            return False
        if (event.pos() - self.pressed_at).manhattanLength() >= QtWidgets.QApplication.startDragDistance():
            section, self.pressed = self.pressed, None
            self.drag_section(section)
        return True

    def drag_section(self, section):
        """
        Let the user drag a section. This returns when it was dropped.
        """
        drag = QtGui.QDrag(self.tree)
        data = QtCore.QMimeData()
        data.setData(SECTION_MIME, section.id.encode())
        drag.setMimeData(data)
        drag.exec(QtCore.Qt.MoveAction)
        self.end_drag()

    def on_release(self, event):
        """
        Fold the section when its heading was clicked.
        """
        if self.pressed is None or event.button() != QtCore.Qt.LeftButton:
            return self.section_under(event.pos()) is not None
        section, self.pressed = self.pressed, None
        if self.section_under(event.pos()) is section:
            self.toggle(section)
        return True

    def on_double_click(self, event):
        """
        Let the user rename the section.
        """
        section = self.section_under(event.pos())
        if section is None:
            return False
        if event.button() == QtCore.Qt.LeftButton:
            # The first click did fold or open it
            self.toggle(section)
            self.begin_naming(section)
        return True

    def on_context_menu(self, event):
        """
        Open the menu of the heading, and not the one of the item under it.
        """
        section = self.section_under(event.pos())
        if section is None or event.reason() == QtGui.QContextMenuEvent.Keyboard:
            return False
        self.make_menu(section).popup(event.globalPos())
        return True

    def on_tool_tip(self, event):
        """
        The tip of the item under the heading is not about the section.
        """
        return self.section_under(event.pos()) is not None

    # ---- Dragging

    def get_dragged(self, event):
        """
        :return: The ``Section`` or the position of the item that is dragged. None when it is for OpenLP.
        """
        sections = Order(self.service_manager.service_items).sections()
        if event.mimeData().hasFormat(SECTION_MIME):
            section_id = bytes(event.mimeData().data(SECTION_MIME)).decode()
            return next((section for section in sections if section.id == section_id), None)
        if sections and event.mimeData().text() == ITEM_TEXT and not event.mimeData().hasUrls():
            position = self.service_manager.find_service_item()[0]
            return position if position != -1 else None
        return None

    def item_target(self, point):
        """
        Where an item goes when it is dropped.

        :param point: Where the mouse is in the list.
        :return: The position that it goes before, its section, and where the line is.
        """
        items = self.items
        index = self.tree.indexAt(point)
        if not index.isValid():
            return len(items), section_at(items, len(items) - 1), self.bottom_of(len(items) - 1)
        position = (index.parent() if index.parent().isValid() else index).row()
        section, heading = section_at(items, position), self.heading_rect(position)
        if get_heading(items[position]) is not None and point.y() < heading.top() + heading.height():
            if point.y() < heading.center().y():
                # Above the heading, so behind the section before it
                return position, section_at(items, position - 1) if position else None, heading.top()
            if section.id in self.folded:
                return position + Order(self.service_manager.service_items).size(section), section, \
                    heading.top() + heading.height()
            return position, section, heading.top() + heading.height()
        top, bottom = heading.top() + heading.height(), self.bottom_of(position)
        if point.y() < (top + bottom) / 2:
            return position, section, top
        return position + 1, section, bottom

    def section_target(self, point):
        """
        Where a section goes when it is dropped: always between two others.

        :param point: Where the mouse is in the list.
        :return: The section that it goes before, or None for the end, and where the line is.
        """
        targets = [(section, self.heading_rect(self.position_of(section)).top())
                   for section in Order(self.service_manager.service_items).sections()]
        targets.append((None, self.bottom_of(len(self.items) - 1)))
        return min(targets, key=lambda target: abs(target[1] - point.y()))

    def on_drag(self, event):
        """
        Show where it would go.
        """
        dragged = self.get_dragged(event)
        if dragged is None:
            return False
        event.setDropAction(QtCore.Qt.MoveAction if isinstance(dragged, Section) else QtCore.Qt.CopyAction)
        event.accept()
        if self.dragged != dragged:
            self.dragged = dragged
            self.tree.viewport().update()
        self.scroll_at_edge(event.pos())
        if isinstance(dragged, Section):
            _, y = self.section_target(event.pos())
            text = translate('ServiceAutomationPlugin', '{title} (whole section)').format(title=dragged.title)
            left = 0
        else:
            _, section, y = self.item_target(event.pos())
            text = self.items[dragged].get_display_title()
            left = 0 if section is None else 20
            if section is not None:
                text = f'{text}  \u2192 {section.title}'
        width, height = self.tree.viewport().width(), self.tree.viewport().height()
        self.line.setGeometry(self.mirrored(QtCore.QRect(
            left, min(max(y - LINE // 2, 0), height - LINE), width - left, LINE)))
        self.drag_label.setText(self.drag_label.fontMetrics().elidedText(text, QtCore.Qt.ElideMiddle, width - 24))
        self.drag_label.adjustSize()
        # Next to the mouse, and not over the line
        below = event.pos().y() + 18
        self.drag_label.move(
            min(max(event.pos().x() + 12, 0), max(width - self.drag_label.width(), 0)),
            below if below + self.drag_label.height() < height else event.pos().y() - self.drag_label.height() - 12)
        for widget in (self.line, self.drag_label):
            widget.show()
            widget.raise_()
        return True

    def scroll_at_edge(self, point):
        """
        Scroll a long service while something is dragged at its edge.
        """
        bar = self.tree.verticalScrollBar()
        if point.y() < SCROLL_EDGE:
            bar.triggerAction(QtWidgets.QAbstractSlider.SliderSingleStepSub)
        elif point.y() > self.tree.viewport().height() - SCROLL_EDGE:
            bar.triggerAction(QtWidgets.QAbstractSlider.SliderSingleStepAdd)

    def end_drag(self):
        """
        Hide what was shown while something was dragged.
        """
        if self.dragged is not None:
            self.dragged = None
            self.tree.viewport().update()
        self.line.hide()
        self.drag_label.hide()

    def on_drag_leave(self, event):
        """
        It is dragged somewhere else, or not dragged anymore.
        """
        self.end_drag()
        return False

    def on_drop(self, event):
        """
        Move what was dropped, or let OpenLP add it.
        """
        dragged = self.get_dragged(event)
        self.end_drag()
        if dragged is None:
            if event.mimeData().hasFormat(SECTION_MIME):
                return True
            return self.drop_from_elsewhere(event)
        event.accept()
        if isinstance(dragged, Section):
            self.move_section(dragged, self.section_target(event.pos())[0])
            return True
        to, section, _ = self.item_target(event.pos())
        self.move(lambda order, position: order.move(position, to, section))
        return True

    def drop_from_elsewhere(self, event):
        """
        OpenLP puts something from the library before the item that it was dropped on. When that is the first one of a
        section, the new item becomes the first one.

        :return: Whether this took care of it.
        """
        manager = self.service_manager
        index = self.tree.indexAt(event.pos())
        if event.mimeData().hasUrls() or not event.mimeData().hasText() or not index.isValid():
            return False
        section = self.heading_at(index.parent() if index.parent().isValid() else index)
        if section is None:
            return False
        before = {id(item): item for item in self.items}
        manager.drop_event(event)
        items = self.items
        first = next((position for position, item in enumerate(items) if get_heading(item) is section), 0)
        start = first
        while start > 0 and id(items[start - 1]) not in before:
            start -= 1
        if start != first:
            order = Order(manager.service_items)
            order.pairs[start:first] = [(entry, section) for entry, _ in order.pairs[start:first]]
            self.change_headings(order)
        return True
