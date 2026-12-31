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
Tests for the sections of the service: keeping them in the service file, drawing and folding them, and moving them.
"""
import json

import pytest
from PyQt5 import QtCore, QtGui, QtTest, QtWidgets

from serviceautomation.lib.sectionlist import SECTION_MIME
from serviceautomation.lib.sections import COLOURS, Section, get_heading, next_colour, set_heading
from openlp.core.lib.plugin import PluginStatus
from openlp.core.lib.serviceitem import ServiceItem
from test_serviceautomation import is_live, make_item, openlp  # noqa: F401


class Service:
    """The service with sections, and what a user does with it"""
    def __init__(self, fixture):
        self.openlp, self.manager = fixture, fixture.manager
        self.tree, self.list = self.manager.service_manager_list, fixture.plugin.service_list.sections
        self.sections = {}

    def fill(self, text):
        """Such as 'a [W] b c [S] d': the items, with the headings before the first of a section"""
        self.manager.service_items.clear()
        section = None
        for word in text.split():
            if word.startswith('['):
                section = self.sections[word[1:-1]] = Section(word[1:-1], 'teal')
                continue
            item = make_item(word, 2)
            set_heading(item, section)
            section = None
            self.manager.service_items.append({'service_item': item, 'order': 0, 'expanded': False, 'selected': False})
        self.manager.repaint_service_list(-1, -1)

    def text(self):
        """The same for how it is now"""
        words = []
        for entry in self.manager.service_items:
            heading = get_heading(entry['service_item'])
            words += [f'[{heading.title}]'] if heading else []
            words.append(entry['service_item'].title)
        return ' '.join(words)

    def position(self, title):
        return [entry['service_item'].title for entry in self.manager.service_items].index(title)

    def item(self, title):
        return self.manager.service_items[self.position(title)]['service_item']

    def select(self, title):
        self.manager.repaint_service_list(self.position(title), -1)

    def selected(self):
        return self.manager.get_service_item().title

    def heading(self, name, part=.5):
        """A place in a heading"""
        rect = self.list.heading_rect(self.list.position_of(self.sections[name]))
        return QtCore.QPoint(100, rect.top() + int(rect.height() * part))

    def row(self, title, part=.5):
        """A place in the row of an item"""
        rect = self.list.heading_rect(self.position(title))
        top = rect.top() + rect.height()
        return QtCore.QPoint(100, top + int((self.list.bottom_of(self.position(title)) - top) * part))

    def end(self):
        return QtCore.QPoint(100, self.list.bottom_of(len(self.manager.service_items) - 1) + 20)

    def heights(self):
        return [self.tree.visualItemRect(self.tree.topLevelItem(row)).height()
                for row in range(self.tree.topLevelItemCount())]

    def click(self, point):
        QtTest.QTest.mouseClick(self.tree.viewport(), QtCore.Qt.LeftButton, pos=point)

    def drag(self, data, point, is_dropped=True):
        """The events that Qt sends"""
        arguments = data, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
        actions = QtCore.Qt.MoveAction | QtCore.Qt.CopyAction
        QtWidgets.QApplication.sendEvent(self.tree.viewport(), QtGui.QDragEnterEvent(point, actions, *arguments))
        event = QtGui.QDragMoveEvent(point, actions, *arguments)
        QtWidgets.QApplication.sendEvent(self.tree.viewport(), event)
        if is_dropped:
            event = QtGui.QDropEvent(QtCore.QPointF(point), actions, *arguments)
            QtWidgets.QApplication.sendEvent(self.tree.viewport(), event)
        return event

    def drag_section(self, name, point, **kwargs):
        data = QtCore.QMimeData()
        data.setData(SECTION_MIME, self.sections[name].id.encode())
        return self.drag(data, point, **kwargs)

    def drag_item(self, title, point, **kwargs):
        # The mouse button selects it
        self.tree.setCurrentItem(self.tree.topLevelItem(self.position(title)))
        data = QtCore.QMimeData()
        data.setText('ServiceManager')
        return self.drag(data, point, **kwargs)

    def saved(self):
        """The headings in the service file"""
        return [entry['service_item'].get_service_repr(True)['header'].get('service_section', {}).get('title')
                for entry in self.manager.service_items]


@pytest.fixture
def service(openlp):  # noqa: F811
    openlp.manager.window().setCentralWidget(openlp.manager)
    openlp.manager.window().resize(400, 600)
    openlp.manager.window().show()
    service = Service(openlp)
    service.fill('a [W] b c [S] d [C] e f')
    openlp.manager.set_modified.reset_mock()
    return service


def test_sections_in_a_service_file(service):
    # GIVEN: A service with sections
    service.sections['W'].colour = 'purple'

    # WHEN: It is saved and loaded again
    loaded = []
    for entry in service.manager.service_items:
        loaded.append(ServiceItem())
        loaded[-1].set_from_service(
            {'serviceitem': json.loads(json.dumps(entry['service_item'].get_service_repr(True)))}, version=3)

    # THEN: The first items of the sections still have them
    assert [get_heading(item) and get_heading(item).title for item in loaded] == [None, 'W', None, 'S', 'C', None]
    assert get_heading(loaded[1]).to_dict() == service.sections['W'].to_dict()
    assert get_heading(loaded[1]).colour == 'purple'


@pytest.mark.parametrize('data', [None, 'x', [], {}, {'id': 3, 'title': 'x'}, {'id': 'a', 'title': 5}])
def test_useless_section_in_a_service_file(data):
    # GIVEN: Data in a service file that is not the plugin's
    # WHEN: It is read
    # THEN: There is no section
    assert Section.from_dict(data) is None


@pytest.mark.parametrize('colour', [None, ['red'], 'beige'])
def test_unknown_colour_in_a_service_file(colour):
    # GIVEN: A section with a colour that does not exist, and a name with an end of the line
    # WHEN: It is read
    section = Section.from_dict({'id': 'a', 'title': 'Sermon\n and more', 'colour': colour})

    # THEN: It is grey, and the name fits in a heading
    assert (section.colour, section.title) == ('grey', 'Sermon and more')


def test_white_text_can_be_read():
    # GIVEN: The colours
    for colour in COLOURS.values():
        # WHEN: The contrast with white is calculated, as in the WCAG
        light = [value / 12.92 if value <= .03928 else ((value + .055) / 1.055) ** 2.4
                 for value in QtGui.QColor(colour).getRgbF()[:3]]
        contrast = 1.05 / (.2126 * light[0] + .7152 * light[1] + .0722 * light[2] + .05)

        # THEN: It is enough for small text
        assert contrast >= 4.5


def test_edited_item_keeps_its_heading(service):
    # GIVEN: The first item of a section
    edited = make_item('edited')

    # WHEN: It is edited, for which OpenLP makes a new one
    service.manager.add_service_item(edited, replace=1)

    # THEN: The section still begins there
    assert service.text() == 'a [W] edited c [S] d [C] e f'


def test_rows_are_items(service):
    # GIVEN: A service with sections
    # WHEN: It is drawn
    row, heading_row = service.heights()[0], service.heights()[1]
    service.tree.grab()

    # THEN: Each row is still an item, and those with a heading are higher
    assert service.tree.topLevelItemCount() == 6
    assert heading_row > row and service.heights() == [row, heading_row, row, heading_row, heading_row, row]


def test_heading_on_a_screen_with_scaling(service, monkeypatch):
    """OpenLP enlarges the font of the application there, but not the one of the list"""
    # GIVEN: A list with the font that Qt has for lists, in which nothing was set
    monkeypatch.setattr(service.tree, 'font', QtGui.QFont, raising=False)
    place = service.list.heading_rect(1)
    before = service.tree.viewport().grab(place).toImage()

    # WHEN: What it is drawn on has a larger one
    font = QtGui.QFont()
    font.setPointSizeF(font.pointSizeF() * 4)
    service.tree.viewport().setFont(font)

    # THEN: The heading looks the same
    assert service.tree.viewport().grab(place).toImage() == before


def test_clicking_a_heading_folds_the_section(service):
    # GIVEN: A selected item, and one with its slides shown
    service.select('a')
    service.tree.topLevelItem(2).setExpanded(True)

    # WHEN: The user clicks a heading
    service.click(service.heading('W'))

    # THEN: Only the heading is left, also of the slides, and the selection is the same
    assert service.heights()[2] == 0 and service.heights()[1] < service.heights()[3]
    assert service.tree.visualItemRect(service.tree.topLevelItem(2).child(0)).height() == 0
    assert service.selected() == 'a'
    service.tree.grab()

    # WHEN: The user clicks it again
    service.click(service.heading('W'))

    # THEN: The items are back, and none of this changes the service
    assert service.heights()[2] > 0
    service.manager.set_modified.assert_not_called()


def test_clicking_an_item_under_a_heading(service):
    # GIVEN: An item with a heading above it
    # WHEN: The user clicks the item
    service.click(service.row('b'))

    # THEN: It is selected, and nothing is folded
    assert service.selected() == 'b' and not service.list.folded


def test_next_and_previous_open_a_folded_section(service):
    # GIVEN: Folded sections, and the item before them live
    service.manager.set_item(0)
    service.list.fold_all()
    seen = []

    # WHEN: The service goes on, and back again
    for go in [service.manager.next_item] * 5 + [service.manager.previous_item] * 5:
        go()
        seen.append(service.openlp.live.service_item.title)

    # THEN: No item is left out, and the sections are open
    assert ''.join(seen) == 'bcdefedcba'
    assert not service.list.folded


def test_folded_section_that_is_live(service):
    # GIVEN: An item that is live
    service.manager.set_item(2)
    assert service.list.count_text(service.sections['W']) == '2'

    # WHEN: Its section is folded
    service.list.fold_all()

    # THEN: The heading says so, and the others do not
    assert service.list.count_text(service.sections['W']) == 'live'
    assert service.list.count_text(service.sections['S']) == '1'


def test_buttons_for_all_sections(service):
    # GIVEN: The buttons under the service
    # WHEN: The user chooses to collapse everything
    service.manager.collapse_action.trigger()

    # THEN: The sections are folded
    assert len(service.list.folded) == 3

    # WHEN: The user chooses to expand everything
    service.manager.expand_action.trigger()

    # THEN: They are open
    assert not service.list.folded


@pytest.mark.parametrize('title, name, expected', [
    # Within a section
    ('c', 'move_up_action', 'a [W] c b [S] d [C] e f'),
    ('b', 'move_down_action', 'a [W] c b [S] d [C] e f'),
    # Out of it, where the heading passes to the next item
    ('b', 'move_up_action', 'a b [W] c [S] d [C] e f'),
    ('c', 'move_down_action', 'a [W] b [S] c d [C] e f'),
    ('a', 'move_down_action', '[W] a b c [S] d [C] e f'),
    # The only item of a section
    ('d', 'move_up_action', 'a [W] b c d [C] e f'),
    # The ends
    ('a', 'move_up_action', 'a [W] b c [S] d [C] e f'),
    ('f', 'move_down_action', 'a [W] b c [S] d [C] e f'),
    ('b', 'move_top_action', 'b a [W] c [S] d [C] e f'),
    ('b', 'move_bottom_action', 'a [W] c [S] d [C] e f b')])
def test_buttons_that_move_an_item(service, title, name, expected):
    # GIVEN: A selected item
    service.select(title)

    # WHEN: The user chooses a button under the service
    getattr(service.manager, name).trigger()

    # THEN: The item moves, and the other items stay in their sections. It is still selected.
    assert service.text() == expected
    assert service.selected() == title


def test_moving_without_sections(service):
    # GIVEN: A service without sections
    service.fill('a b c')
    service.select('a')

    # WHEN: The user moves an item, and an end is reached
    for name in ('move_down_action', 'move_bottom_action', 'move_down_action', 'move_up_action', 'move_top_action'):
        getattr(service.manager, name).trigger()

    # THEN: That works as before
    assert service.text() == 'a b c' and service.selected() == 'a'
    assert service.saved() == [None] * 3


def test_moving_nothing(service):
    # GIVEN: No selection
    service.tree.clearSelection()

    # WHEN: The user chooses the buttons
    for name in ('move_down_action', 'move_bottom_action', 'move_up_action', 'move_top_action', 'delete_action'):
        getattr(service.manager, name).trigger()

    # THEN: Nothing happens
    assert service.text() == 'a [W] b c [S] d [C] e f'


def test_deleting_the_first_item_of_a_section(service, settings):
    # GIVEN: The first item of a section, and no question before deleting
    settings.setValue('advanced/delete service item confirmation', False)
    service.select('b')

    # WHEN: It is deleted
    service.manager.delete_action.trigger()

    # THEN: The next item has the heading
    assert service.text() == 'a [W] c [S] d [C] e f'

    # WHEN: That one is deleted too
    service.select('c')
    service.manager.delete_action.trigger()

    # THEN: The section is gone
    assert service.text() == 'a [S] d [C] e f'


def test_deleting_in_a_folded_section(service, settings):
    # GIVEN: A selected item in a section that was folded after that
    settings.setValue('advanced/delete service item confirmation', False)
    service.select('c')
    service.click(service.heading('W'))

    # WHEN: The user presses Delete
    QtTest.QTest.keyClick(service.tree, QtCore.Qt.Key_Delete)

    # THEN: The section opens, so that the user sees what would be deleted
    assert service.text() == 'a [W] b c [S] d [C] e f' and not service.list.folded

    # WHEN: The user presses it again
    QtTest.QTest.keyClick(service.tree, QtCore.Qt.Key_Delete)

    # THEN: The item is deleted
    assert service.text() == 'a [W] b [S] d [C] e f'


def test_item_that_is_dropped_while_saving(service):
    # GIVEN: A service that is saved, with the file of the first item of a section missing
    del service.manager.service_items[1]

    # WHEN: OpenLP saves the others
    # THEN: The heading is saved with the next item
    assert service.saved() == [None, 'W', 'S', 'C', None]


def test_new_service(service):
    # GIVEN: A service with sections, of which one is folded
    service.click(service.heading('W'))

    # WHEN: Another one is made
    service.fill('g h')

    # THEN: It has no sections
    assert service.text() == 'g h' and service.heights()[0] == service.heights()[1] > 0


def test_copy_of_an_item(service):
    # GIVEN: Another plugin that puts a copy of the first item of a section behind it
    copied = make_item('copy')
    set_heading(copied, service.sections['W'])
    service.manager.service_items.insert(2, dict(service.manager.service_items[1], service_item=copied))

    # WHEN: The service is drawn
    service.manager.repaint_service_list(0, -1)

    # THEN: The section begins only once
    assert service.text() == 'a [W] b copy c [S] d [C] e f'


@pytest.mark.parametrize('name, before, expected', [
    ('W', 'C', 'a [S] d [W] b c [C] e f'), ('W', None, 'a [S] d [C] e f [W] b c'),
    ('C', 'W', 'a [C] e f [W] b c [S] d'), ('W', 'S', 'a [W] b c [S] d [C] e f'),
    ('C', None, 'a [W] b c [S] d [C] e f')])
def test_dragging_a_section(service, name, before, expected):
    # GIVEN: A section
    # WHEN: Its heading is dragged near another heading, or below everything
    service.drag_section(name, service.heading(before, .2) if before else service.end())

    # THEN: It moves with its items
    assert service.text() == expected
    assert service.list.dragged is None and not service.list.line.isVisible()
    assert service.manager.set_modified.called is (expected != 'a [W] b c [S] d [C] e f')


def test_dragging_a_section_keeps_the_selection(service):
    # GIVEN: A selected item in a folded section
    service.select('c')
    service.click(service.heading('W'))

    # WHEN: The section is dragged
    service.drag_section('W', service.end())

    # THEN: The item is still selected, and the section is still folded
    assert service.selected() == 'c' and service.list.folded == {service.sections['W'].id}


def test_section_lands_between_sections(service):
    # GIVEN: A section
    # WHEN: It is dropped in the middle of another one, or above the items before the first heading
    service.drag_section('S', service.row('f'))

    # THEN: It goes to the nearest end of that one
    assert service.text() == 'a [W] b c [C] e f [S] d'

    # WHEN: It is dropped above the items before the first heading
    service.drag_section('S', QtCore.QPoint(50, 1))

    # THEN: Those stay the first ones, as they would come in the section otherwise
    assert service.text() == 'a [S] d [W] b c [C] e f'


@pytest.mark.parametrize('title, place, part, expected', [
    ('f', ('row', 'b'), .2, 'a [W] f b c [S] d [C] e'),
    ('f', ('row', 'b'), .8, 'a [W] b f c [S] d [C] e'),
    ('f', ('heading', 'S'), .2, 'a [W] b c f [S] d [C] e'),
    ('f', ('heading', 'S'), .8, 'a [W] b c [S] f d [C] e'),
    ('f', ('heading', 'W'), .2, 'a f [W] b c [S] d [C] e'),
    ('b', ('row', 'f'), .8, 'a [W] c [S] d [C] e f b'),
    ('b', ('row', 'c'), .8, 'a [W] c b [S] d [C] e f'),
    ('d', ('row', 'e'), .2, 'a [W] b c [C] d e f'),
    ('b', ('row', 'b'), .8, 'a [W] b c [S] d [C] e f'),
    ('b', ('row', 'a'), .2, 'b a [W] c [S] d [C] e f')])
def test_dragging_an_item(service, title, place, part, expected):
    # GIVEN: An item
    # WHEN: It is dropped on the upper or the lower half of a heading or another item
    service.drag_item(title, getattr(service, place[0])(place[1], part))

    # THEN: It comes in that section, and is selected
    assert service.text() == expected
    assert service.selected() == title


def test_dropping_an_item_on_a_folded_section(service):
    # GIVEN: A folded section
    service.click(service.heading('W'))

    # WHEN: An item is dropped on its heading
    service.drag_item('f', service.heading('W', .8))

    # THEN: It is the last item there, and the section opens
    assert service.text() == 'a [W] b c f [S] d [C] e' and not service.list.folded


def test_dropping_an_item_below_everything(service):
    # GIVEN: An item
    # WHEN: It is dropped below everything
    service.drag_item('a', service.end())

    # THEN: It is the last one
    assert service.text() == '[W] b c [S] d [C] e f a'


def test_what_a_drag_shows(service):
    # GIVEN: An item
    # WHEN: It is dragged over another section, and not dropped
    event = service.drag_item('f', service.row('b', .2), is_dropped=False)

    # THEN: A line and a text show where it would go, and nothing has changed
    assert event.isAccepted() and service.list.line.isVisible()
    assert service.list.drag_label.text() == 'f  \u2192 W'
    service.tree.grab()
    assert service.text() == 'a [W] b c [S] d [C] e f'

    # WHEN: The user stops
    QtWidgets.QApplication.sendEvent(service.tree.viewport(), QtGui.QDragLeaveEvent())

    # THEN: They are gone
    assert not service.list.line.isVisible() and not service.list.drag_label.isVisible()


def test_dragging_without_sections(service):
    # GIVEN: A service without sections
    service.fill('a b c')

    # WHEN: An item is dragged to another one
    service.drag_item('a', service.row('c', .2))

    # THEN: OpenLP does that as before
    assert service.text() == 'b c a'


def test_mouse_begins_to_drag_a_section(service, monkeypatch):
    # GIVEN: The mouse button that goes down on a heading
    dragged = []
    monkeypatch.setattr(service.list, 'drag_section', dragged.append)
    viewport, point = service.tree.viewport(), service.heading('W')
    QtTest.QTest.mousePress(viewport, QtCore.Qt.LeftButton, pos=point)

    # WHEN: The mouse moves, first a little and then far enough
    for distance in (1, 40):
        QtWidgets.QApplication.sendEvent(viewport, QtGui.QMouseEvent(
            QtCore.QEvent.MouseMove, QtCore.QPointF(point) + QtCore.QPointF(0, distance), QtCore.Qt.NoButton,
            QtCore.Qt.LeftButton, QtCore.Qt.NoModifier))

        # THEN: Only the latter drags the section
        assert dragged == ([service.sections['W']] if distance == 40 else [])

    # WHEN: The button goes up
    QtTest.QTest.mouseRelease(viewport, QtCore.Qt.LeftButton, pos=point)

    # THEN: That is no click
    assert not service.list.folded


def test_dropping_what_the_mouse_drags(service, monkeypatch):
    # GIVEN: A user who drops the section below everything. Without a screen, Qt does not drag.
    class Drag(QtGui.QDrag):
        def exec(self, actions):
            service.drag(self.mimeData(), service.end())
            return actions
    monkeypatch.setattr(QtGui, 'QDrag', Drag)

    # WHEN: The section is dragged
    service.list.drag_section(service.sections['W'])

    # THEN: It is there
    assert service.text() == 'a [S] d [C] e f [W] b c'


@pytest.mark.parametrize('title, expected', [
    ('b', 'a [W] new b c [S] d [C] e f'), ('c', 'a [W] b new c [S] d [C] e f'), ('a', 'new a [W] b c [S] d [C] e f')])
def test_dropping_something_from_the_library(service, title, expected):
    # GIVEN: A song in the library
    def add(replace):
        service.manager.add_service_item(make_item('new'), position=service.manager.get_drop_position())
    service.openlp.registry.register_function('songs_add_service_item', add)
    data = QtCore.QMimeData()
    data.setText('songs')

    # WHEN: It is dropped on an item
    service.drag(data, service.row(title))

    # THEN: It comes before that item, in the same section
    assert service.text() == expected


def test_adding_a_section(service):
    # GIVEN: The menu of an item without a heading
    action = service.list.action
    service.select('f')
    service.manager.menu.aboutToShow.emit()
    assert action.isEnabled()

    # WHEN: The user chooses to add a section, and types a name
    action.trigger()
    edit = service.list.name_edit
    assert edit.isVisible() and edit.selectedText() == 'New Section'
    QtTest.QTest.keyClicks(edit, 'Blessing')
    QtTest.QTest.keyClick(edit, QtCore.Qt.Key_Return)

    # THEN: It begins at the item, with a colour that no other section has
    assert service.text() == 'a [W] b c [S] d [C] e [Blessing] f'
    assert get_heading(service.item('f')).colour not in ('teal', 'grey')
    assert service.list.name_edit is None
    service.manager.set_modified.assert_called()

    # WHEN: The menu of the item opens again
    service.manager.menu.aboutToShow.emit()

    # THEN: It cannot get another heading
    assert not action.isEnabled()


def test_adding_a_section_within_one(service):
    # GIVEN: The second item of a section with three
    service.fill('[W] a b c [S] d')
    service.select('b')

    # WHEN: The user adds a section, and does not name it
    service.list.action.trigger()
    QtTest.QTest.keyClick(service.list.name_edit, QtCore.Qt.Key_Escape)

    # THEN: The items after it come with it
    assert service.text() == '[W] a [New Section] b c [S] d'


def test_next_colour():
    # GIVEN: Items without a section
    items = [make_item(str(number)) for number in range(20)]

    # WHEN: Each gets one
    for item in items:
        set_heading(item, Section('x', next_colour(items)))

    # THEN: They are different as long as that is possible
    colours = [get_heading(item).colour for item in items]
    assert len(set(colours[:7])) == 7 and set(colours) == set(COLOURS) - {'grey'}


@pytest.mark.parametrize('text, key, expected', [
    ('Songs', QtCore.Qt.Key_Return, 'Songs'), ('Songs', QtCore.Qt.Key_Escape, 'W'), ('  ', QtCore.Qt.Key_Enter, 'W')])
def test_renaming_with_a_double_click(service, text, key, expected):
    # GIVEN: A heading
    point = service.heading('W')

    # WHEN: The user double-clicks it, and types
    service.click(point)
    QtTest.QTest.mouseDClick(service.tree.viewport(), QtCore.Qt.LeftButton, pos=point)
    edit = service.list.name_edit
    edit.setText(text)
    QtTest.QTest.keyClick(edit, key)

    # THEN: Enter keeps the name when there is one, and the section is not folded
    assert service.sections['W'].title == expected
    assert service.list.name_edit is None and not service.list.folded


def test_clicking_elsewhere_keeps_the_name(service):
    # GIVEN: A name that is being typed
    service.list.begin_naming(service.sections['W'])
    service.list.name_edit.setText('Songs')

    # WHEN: The list is drawn again
    service.manager.repaint_service_list(0, -1)

    # THEN: The name is kept
    assert service.text() == 'a [Songs] b c [S] d [C] e f' and service.list.name_edit is None


def choose(menu, text):
    next(action for action in menu.actions() if text in action.text().replace('&', '')).trigger()


def test_menu_of_a_heading(service):
    # GIVEN: The menu of a section
    section = service.sections['S']

    # WHEN: The user chooses another colour
    service.list.make_menu(section).findChild(QtWidgets.QPushButton, 'pink').click()

    # THEN: The section has it, and the service has changed
    assert section.colour == 'pink'
    service.manager.set_modified.assert_called_once()

    # WHEN: The user moves the section up, and twice down
    for text, expected in (('Up', 'a [S] d [W] b c [C] e f'), ('Down', 'a [W] b c [S] d [C] e f'),
                           ('Down', 'a [W] b c [C] e f [S] d')):
        choose(service.list.make_menu(section), text)

        # THEN: Its items come with it
        assert service.text() == expected

    # WHEN: The menu of the last section opens
    actions = {action.text().replace('&', ''): action for action in service.list.make_menu(section).actions()}

    # THEN: It cannot go down
    assert not actions['Move Section Down'].isEnabled() and actions['Move Section Up'].isEnabled()

    # WHEN: The user removes the section
    actions['Remove Section, Keep Its Items'].trigger()

    # THEN: The items stay, in the section above, also when the service is drawn again
    service.manager.repaint_service_list(0, -1)
    assert service.text() == 'a [W] b c [C] e f d'


def test_right_click_on_a_heading(service, monkeypatch):
    # GIVEN: The menu of OpenLP
    opened = []
    monkeypatch.setattr(service.manager.menu, 'exec', lambda *_: opened.append('item'))
    monkeypatch.setattr(QtWidgets.QMenu, 'popup', lambda *_: opened.append('section'))

    # WHEN: The user right-clicks a heading
    point = service.heading('W')
    QtWidgets.QApplication.sendEvent(service.tree.viewport(), QtGui.QContextMenuEvent(
        QtGui.QContextMenuEvent.Mouse, point, service.tree.viewport().mapToGlobal(point)))

    # THEN: The menu of the section opens, and not the one of the item
    assert opened == ['section']


def test_switching_the_plugin_off_with_sections(service):
    # GIVEN: Sections, of which one is folded, and a name that is being typed
    plugin, manager = service.openlp.plugin, service.manager
    service.click(service.heading('W'))
    service.list.begin_naming(service.sections['S'])

    # WHEN: The plugin is switched off
    plugin.toggle_status(PluginStatus.Inactive)

    # THEN: The list is OpenLP's own, but the service file still has the sections
    assert len(set(service.heights())) == 1 and service.heights()[0] > 0
    assert 'on_delete_from_service' not in vars(manager)
    assert not any('Section' in action.text() for action in manager.menu.actions())
    service.tree.grab()
    assert service.saved() == [None, 'W', None, 'S', 'C', None]

    # WHEN: The user moves an item
    service.select('c')
    manager.move_up_action.trigger()

    # THEN: That works, once
    assert service.position('c') == 1

    # WHEN: The plugin is switched on again
    plugin.toggle_status(PluginStatus.Active)

    # THEN: The sections are back
    assert len(set(service.heights())) == 2


def test_going_to_an_item_by_its_position(service):
    # GIVEN: A service with sections
    # WHEN: The remote goes to the fifth item
    service.manager.set_item(4)

    # THEN: The headings do not count
    assert is_live(service.openlp, service.item('e'))
