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
Uses the sections of a service in a real OpenLP.

    python service-automation/tests/sections_session.py <OpenLP.exe>

It needs Windows and an installed OpenLP, which must not be running. OpenLP gets its own temporary data folder, settings
and ports, so it does not touch the installed plugins. It takes about half a minute. With SESSION_SCREENSHOTS set to a
folder, pictures of the service are kept there.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'common' / 'tests'))
import session  # noqa: E402

# The custom slides make the items
session.SETTINGS = session.SETTINGS.replace('[settings]', '[custom]\nstatus=1\n[songs]\nstatus=1\n[settings]')

SCENARIO = r'''
from PyQt5 import QtGui

# Another OpenLP that starts now would have this one open its service
Registry().get('application').server.close_server()

SERVICE = [('Welcome', 'custom'), ('Blessed Assurance', 'songs'), ('Holy, Holy, Holy', 'songs'),
           ('Psalm 23', 'custom'), ('Amazing Grace', 'songs'), ('Notices', 'custom')]


def scenario():
    # An installed OpenLP without its settings has a font that is too big
    font = QtGui.QFont('MS Shell Dlg 2')
    font.setPointSizeF(8.25)
    QtWidgets.QApplication.setFont(font)
    window, manager = Registry().get('main_window'), Registry().get('service_manager')
    live, plugin = Registry().get('live_controller'), Registry().get('service_automation_plugin')
    tree, sections = manager.service_manager_list, plugin.service_list.sections
    window.showNormal()
    window.resize(1280, 760)
    window.resizeDocks([manager.main_window.service_manager_dock], [340], QtCore.Qt.Horizontal)
    window.resizeDocks([window.service_manager_dock, window.theme_manager_dock, window.projector_manager_dock],
                       [440, 140, 100], QtCore.Qt.Vertical)

    def picture(name, widget=None):
        until(lambda: False, .3)
        (widget or window.service_manager_dock).grab().save(str(pictures / f'{name}.png'))

    def text():
        words = []
        for entry in manager.service_items:
            section = getattr(entry['service_item'], 'service_section', None)
            words += [f'[{section.title}]'] if section else []
            words.append(entry['service_item'].title.split()[0].strip(','))
        return ' '.join(words)

    def heading(title):
        return next(section for section in sections_now() if section.title == title)

    def sections_now():
        found = [getattr(entry['service_item'], 'service_section', None) for entry in manager.service_items]
        return [section for section in found if section]

    def place(title, part=.5):
        rect = sections.heading_rect(sections.position_of(heading(title)))
        return QtCore.QPoint(120, rect.top() + int(rect.height() * part))

    def mouse(kind, point, buttons=QtCore.Qt.LeftButton):
        QtWidgets.QApplication.sendEvent(tree.viewport(), QtGui.QMouseEvent(
            kind, QtCore.QPointF(point), QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier))

    def click(point):
        mouse(QtCore.QEvent.MouseButtonPress, point)
        mouse(QtCore.QEvent.MouseButtonRelease, point, QtCore.Qt.NoButton)

    def drag(title, point, name):
        data = QtCore.QMimeData()
        if title is None:
            data.setText('ServiceManager')
        else:
            data.setData('application/x-openlp-toolbox-section', heading(title).id.encode())
        actions = QtCore.Qt.MoveAction | QtCore.Qt.CopyAction
        arguments = data, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
        for kind in (QtGui.QDragEnterEvent, QtGui.QDragMoveEvent):
            QtWidgets.QApplication.sendEvent(tree.viewport(), kind(point, actions, *arguments))
        picture(name)
        QtWidgets.QApplication.sendEvent(tree.viewport(), QtGui.QDropEvent(QtCore.QPointF(point), actions, *arguments))

    def heights():
        return [tree.visualItemRect(tree.topLevelItem(row)).height() for row in range(tree.topLevelItemCount())]

    for title, plugin_name in SERVICE:
        item = ServiceItem(Registry().get(f'{plugin_name}_plugin'))
        item.add_icon()
        item.title = title
        item.name = 'custom'
        for number in range(2):
            item.add_from_text(f'Slide {number + 1}')
        manager.add_service_item(item, expand=False)

    # As the user does, with the menu of an item
    for position, title, colour in ((0, 'Before the service', 'grey'), (1, 'Worship', 'purple'), (3, 'Sermon', 'green'),
                                    (4, 'Closing', 'orange')):
        manager.repaint_service_list(position, -1)
        sections.action.trigger()
        edit = sections.name_edit
        if position == 1:
            picture('naming')
        edit.setText(title)
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(edit, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Return, QtCore.Qt.NoModifier))
        sections.on_colour(heading(title), colour)
    whole = '[Before the service] Welcome [Worship] Blessed Holy [Sermon] Psalm [Closing] Amazing Notices'
    check(text() == whole, 'sections are added and named', text())
    manager.repaint_service_list(1, -1)
    picture('sections')
    colour = tree.viewport().grab().toImage().pixelColor(tree.viewport().width() // 2, place('Worship').y())
    check(colour.name() == '#6f45a8', 'the heading has its colour', colour.name())
    left = tree.viewport().grab().toImage().pixelColor(2, sections.bottom_of(2) - 4)
    check(left.name() == '#6f45a8', 'the items have it at the left', left.name())
    tree.topLevelItem(1).setExpanded(True)
    picture('slides')
    tree.topLevelItem(1).setExpanded(False)

    menu = sections.make_menu(heading('Worship'))
    menu.popup(tree.viewport().mapToGlobal(place('Worship')))
    picture('menu', menu)
    menu.close()

    click(place('Closing'))
    check(heights()[5] == 0 and heights()[4] < heights()[3], 'a click folds a section', heights())
    manager.set_item(1)
    click(place('Worship'))
    picture('folded')
    check(sections.count_text(heading('Worship')) == 'live', 'a folded section says that it is live')

    seen = []
    manager.set_item(0)
    for go in [manager.next_item] * 5 + [manager.previous_item] * 5:
        go()
        until(lambda: False, .1)
        seen.append(live.service_item.title[0])
    check(''.join(seen) == 'BHPANAPHBW', 'going on and back opens folded sections', seen)

    drag('Worship', place('Closing', .3), 'drag-section')
    check(text() == '[Before the service] Welcome [Sermon] Psalm [Worship] Blessed Holy [Closing] Amazing Notices',
          'a section is dragged with its items', text())
    manager.repaint_service_list(5, -1)
    drag(None, place('Worship', .8), 'drag-item')
    check(text() == '[Before the service] Welcome [Sermon] Psalm [Worship] Notices Blessed Holy [Closing] Amazing',
          'an item is dragged into another section', text())

    manager.repaint_service_list(2, -1)
    manager.move_up_action.trigger()
    check(text() == '[Before the service] Welcome [Sermon] Psalm Notices [Worship] Blessed Holy [Closing] Amazing',
          'an item moves up to the section above', text())
    manager.repaint_service_list(3, -1)
    manager.delete_item()
    before = '[Before the service] Welcome [Sermon] Psalm Notices [Worship] Holy [Closing] Amazing'
    check(text() == before, 'the heading passes to the next item', text())

    path = sandbox / 'sections.osz'
    manager.set_file_name(path)
    check(manager.save_file(), 'the service is saved')
    manager.new_file()
    manager.load_file(path)
    check(text() == before, 'the service file has the sections', text())
    check(heading('Worship').colour == 'purple', 'the service file has the colours')
    manager.regenerate_service_items()
    check(text() == before, 'another theme keeps them', text())

    plugin.toggle_status(0)
    until(lambda: False, .3)
    check(len(set(heights())) == 1, 'without the plugin, the list is as before', heights())
    picture('switched-off')
    manager.save_file()
    plugin.toggle_status(1)
    until(lambda: False, .3)
    manager.load_file(path)
    check(text() == before, 'saving it then keeps the sections', text())

    # OpenLP's light colours
    palette = QtWidgets.QStyleFactory.create('Fusion').standardPalette()
    QtWidgets.QApplication.setPalette(palette)
    window.setStyleSheet('')
    until(lambda: False, .3)
    picture('light')
'''

if __name__ == '__main__':
    session.main(__doc__, REPO / 'service-automation' / 'serviceautomation', SCENARIO)
