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
Uses verse order templates in a real OpenLP 3.1.x, started from source, together with Service Automation and Tweaks.

    python tests/verse_order_session.py [alone]

With "alone", it does so without the other two plugins. It has its own temporary data folder and settings, so it does
not touch an installed OpenLP's, which can be running. It takes about 20 seconds. No windows show up with
QT_QPA_PLATFORM=offscreen. The screenshots are kept when SESSION_SCREENSHOTS names a folder.
"""
import sys
import traceback

import openlp_session as session
from openlp_session import PROJECT, REPO, SANDBOX, check, pump, until


def run():
    from PyQt5 import QtCore, QtWidgets
    from openlp.core.common.registry import Registry
    from openlp.core.ui import HideMode
    from openlp.plugins.songs.lib.db import Song
    pump(1)
    get = Registry().get
    manager, live = get('service_manager'), get('live_controller')
    songs, form = get('songs'), get('songs').edit_song_form
    bar = form.verse_order_bar
    song_id = session.add_song(songs.plugin.manager)
    songs.on_search_text_button_clicked()
    for _number in range(2):
        songs.list_view.setCurrentRow(0)
        songs.on_add_click()

    def item(row):
        return manager.service_items[row]['service_item']

    def order(row):
        return ' '.join(slide['verse'] for slide in item(row).display_slides)

    def title(row):
        return manager.service_manager_list.topLevelItem(row).text(0)

    def select(row):
        manager.service_manager_list.setCurrentItem(manager.service_manager_list.topLevelItem(row))

    def picture(widget, name):
        widget.grab().save(f'{SANDBOX}/{name}.png')

    def edit(open_form, change):
        """Open the editor with one of OpenLP's own buttons, change something, and save"""
        def in_form():
            try:
                change()
                pump(.1)
            except Exception:
                traceback.print_exc()
                session.results.append(False)
            form.accept()
        QtCore.QTimer.singleShot(400, in_form)
        open_form()
        pump(.4)

    def in_name_dialog(name):
        def fill():
            dialog = QtWidgets.QApplication.activeModalWidget()
            dialog.name_edit.setText(name)
            dialog.accept()
        QtCore.QTimer.singleShot(200, fill)

    def press_part(name):
        next(action for action in bar.parts_bar.actions() if action.text() == name).trigger()

    def menu(row):
        """Right-click an item, and get the entries of its Verse Order menu"""
        found = {}

        def look():
            popup = QtWidgets.QApplication.activePopupWidget()
            orders = next((action.menu() for action in popup.actions() if action.text() == '&Verse Order'), None)
            found['menu'] = orders
            found['on'] = [action.text().split('\t')[0] for action in orders.actions() if action.isChecked()]
            picture(popup, 'service-menu')
            popup.close()
        select(row)
        tree = manager.service_manager_list
        QtCore.QTimer.singleShot(200, look)
        manager.context_menu(tree.visualItemRect(tree.topLevelItem(row)).center())
        return found

    def choose(row, name):
        orders = menu(row)['menu']
        next(action for action in orders.actions() if action.text().startswith(name)).trigger()
        pump(.2)

    check(order(0) == order(1) == 'V1 V1 C1', 'the song is in the service twice')
    check(not menu(0)['menu'].isEnabled(), 'without templates there is nothing to choose')

    def make_templates():
        in_name_dialog('Short')
        bar.new_button.click()
        for _number in range(len(bar.template_edit.text().split())):
            bar.remove_button.click()
        press_part('C1')
        bar.combo_box.setCurrentIndex(0)
        in_name_dialog('Encore')
        bar.new_button.click()
        press_part('C1')
        pump(.1)
        picture(form, 'editor')
    songs.list_view.setCurrentRow(0)
    edit(songs.on_edit_click, make_templates)
    check(order(0) == order(1) == 'V1 V1 C1', 'new templates change nothing in the service')

    automation = get('service_automation_plugin')

    def headings():
        """The sections of Service Automation that begin at each item"""
        found = [getattr(entry['service_item'], 'service_section', None) for entry in manager.service_items]
        return [section and section.title for section in found]

    if automation:
        sections = automation.service_list.sections
        for row, name in enumerate(('Opening', 'Ending')):
            select(row)
            sections.on_add()
            sections.name_edit.setText(name)
            sections.end_naming()
        check(headings() == ['Opening', 'Ending'], 'each is in a section of its own', headings())
        in_sections = headings()

    manager.set_modified(False)
    choose(0, 'Encore')
    check(order(0) == 'V1 V1 C1 C1' and order(1) == 'V1 V1 C1', 'one of them gets a template', [order(0), order(1)])
    check(title(0).endswith('\u2022 Encore') and '\u2022' not in title(1), 'the service shows its name', title(0))
    check(manager.is_modified(), 'the service has to be saved')
    check(menu(0)['on'] == ['Encore'], 'the menu shows which one it has', menu(0)['on'])
    picture(manager, 'service')

    select(0)
    manager.make_live(3)
    pump(.5)
    live.set_hide_mode(HideMode.Blank)
    choose(0, 'Short')
    shown = [slide['verse'] for slide in live.service_item.display_slides]
    check(shown == ['C1'] and live.preview_widget.current_slide_number() == 0, 'what is live changes too', shown)
    check(live._current_hide_mode == HideMode.Blank, 'and the screen stays black', live._current_hide_mode)
    live.set_hide_mode(None)
    choose(0, "Song's Own")
    check(live.preview_widget.current_slide_number() == 2, 'on the slide with the same words',
          live.preview_widget.current_slide_number())
    choose(0, 'Encore')
    choose(1, 'Short')

    def change_template():
        check(bar.combo_box.currentText() == 'Encore', 'from the service, the editor opens with the order in use',
              bar.combo_box.currentText())
        press_part('V1')
        for row in range(form.verse_list_widget.rowCount()):
            cell = form.verse_list_widget.item(row, 0)
            cell.setText(cell.text().replace('My chains', 'All chains'))
    select(0)
    edit(manager.remote_edit, change_template)
    check(until(lambda: order(0) == 'V1 V1 C1 C1 V1 V1'), 'an edited template changes the service', order(0))
    check(order(1) == 'C1' and title(1).endswith('Short'), 'and not the one with another template', order(1))
    check('All chains' in item(0).display_slides[2]['text'], 'which has the edited words as well')
    check(live.service_item == item(0) and len(live.service_item.display_slides) == 6, 'also when it is live',
          len(live.service_item.display_slides))
    if automation:
        check(headings() == in_sections, 'the edited songs are still in their sections', headings())
    song = songs.plugin.manager.get_object(Song, song_id)
    check(song.verse_order == '', 'the song has its own order', song.verse_order)

    path = session.Path(SANDBOX) / 'service.osz'
    manager.set_file_name(path)
    check(manager.save_file(), 'the service is saved')
    manager.new_file()
    manager.load_file(path)
    pump(.5)
    check([order(0), order(1)] == ['V1 V1 C1 C1 V1 V1', 'C1'], 'and opens with the same orders', [order(0), order(1)])
    check(title(0).endswith('Encore') and title(1).endswith('Short'), 'and names', [title(0), title(1)])

    if automation:
        check(headings() == in_sections, 'and sections', headings())
        select(0)
        manager.move_down_action.trigger()
        check(headings() == ['Ending', None] and title(0).endswith('Encore'),
              'moved to the other section, a song keeps its template', [headings(), title(0)])
        manager.move_down_action.trigger()
        check(title(0).endswith('Short') and title(1).endswith('Encore'), 'also below the other song',
              [title(0), title(1)])
        manager.move_up_action.trigger()
        check(headings() == ['Ending', None] and [order(0), order(1)] == ['V1 V1 C1 C1 V1 V1', 'C1'], 'and back',
              [headings(), order(0), order(1)])
        ending = sys.modules[type(automation).__module__.rpartition('.')[0] + '.lib.ending']
        ending.ensure_ending(item(0)).action = ending.Action.Next
        manager.repaint_service_list(0, -1)
        check('Encore' in title(0) and '\u2192' in title(0), 'together with what Service Automation shows', title(0))

    songs.settings.setValue('songs/update service on edit', True)
    songs.config_update()

    def delete_template():
        check(bar.combo_box.currentIndex() == 0, "from the library, with the song's own", bar.combo_box.currentText())
        bar.combo_box.setCurrentIndex(1)
        bar.delete_button.click()
        form.verse_list_widget.item(1, 0).setText('No chains')
    songs.list_view.setCurrentRow(0)
    edit(songs.on_edit_click, delete_template)
    check(until(lambda: order(1) == 'V1 V1 C1') and '\u2022' not in title(1),
          'without its template, the song has its own order', [order(1), title(1)])
    check(order(0) == 'V1 V1 C1 C1 V1 V1' and 'No chains' in item(0).display_slides[2]['text'],
          "and OpenLP's own update of the service keeps the other template", order(0))
    check(item(0) is not item(1), 'as they are not one and the same item')
    if automation:
        check(headings() == ['Ending', None], 'both are still in the section', headings())

    get('interactive_editor_plugin').finalise()
    check(not any(action.text() == '&Verse Order' for action in manager.menu.actions()),
          'the menu is gone when the plugin is inactive')


if __name__ == '__main__':
    if SANDBOX:
        session.run = run
        session.main()
    else:
        others = [] if sys.argv[1:] == ['alone'] else [REPO / 'service-automation' / 'serviceautomation',
                                                       REPO / 'tweaks' / 'tweaks']
        sys.exit(session.start(__file__, [PROJECT / 'interactiveeditor', *others]))
