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
Tests for the verse order templates: their file, their place in OpenLyrics, the song editor and the service.
"""
import types
from unittest.mock import MagicMock, patch

import pytest
from PyQt5 import QtCore, QtWidgets

from interactiveeditor.lib import serviceorders
from interactiveeditor.lib.common.verseorders import NAMESPACE, VerseOrder, VerseOrderStore, add_to_xml, from_xml, \
    make_verse_order
from interactiveeditor.lib.editsongform import InteractiveEditSongForm
from interactiveeditor.lib.serviceorders import KEY, choose, get_choice, set_choice, update_service
from interactiveeditor.lib.verseorderbar import NameDialog
from openlp.core.common.registry import Registry
from openlp.core.db.manager import DBManager
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.lib.theme import Theme
from openlp.core.ui.servicemanager import ServiceManager
from openlp.plugins.songs.lib.db import Author, Song, init_schema
from openlp.plugins.songs.lib.mediaitem import SongMediaItem
from openlp.plugins.songs.lib.openlyricsxml import OpenLyrics, SongXML

SHORT = VerseOrder('1', 'Short', 'v1 c1')
LONG = VerseOrder('2', 'Long & <loud>', 'v1 c1 v2 c1 c1')
ERROR_BOX = 'interactiveeditor.lib.verseorderbar.critical_error_message_box'


def make_song(**values):
    """A song with two verses and a chorus"""
    xml = SongXML()
    for tag, number, text in (('v', '1', 'One'), ('c', '1', 'Sing'), ('v', '2', 'Two')):
        xml.add_verse_to_lyrics(tag, number, text)
    return Song(**{'title': 'Song', 'alternate_title': '', 'lyrics': str(xml.extract_xml(), 'utf8'),
                   'verse_order': 'v1 c1 v2', 'copyright': '', 'comments': '', 'ccli_number': '', 'theme_name': None,
                   'search_title': 'song@', 'search_lyrics': 'one', **values})


@pytest.fixture
def manager(settings, tmp_path):
    """OpenLP's database with one song"""
    with patch('openlp.core.db.manager.init_url', return_value='sqlite://'):
        database = DBManager('songs', None, session=init_schema(f'sqlite:///{tmp_path / "songs.sqlite"}'))
    author = Author(display_name='Someone', first_name='', last_name='')
    database.save_object(author)
    song = make_song()
    song.add_author(author)
    database.save_object(song)
    return database


@pytest.fixture
def song(manager):
    """The song in the database"""
    return manager.get_all_objects(Song)[0]


# ---- The file --------------------------------------------------------------------------------------------------------

def test_store_keeps_the_templates_of_each_song(manager, song):
    # GIVEN: Two songs
    other = make_song(title='Other')
    manager.save_object(other)

    # WHEN: Templates are saved for one
    VerseOrderStore().save(song, [SHORT, LONG])

    # THEN: That one has them, and the other never had any
    assert VerseOrderStore().load(song) == [SHORT, LONG]
    assert VerseOrderStore().load(other) is None


def test_store_remembers_that_all_were_deleted(song):
    # GIVEN: A song that never had a template
    store = VerseOrderStore()

    # WHEN: Nothing is saved for it
    store.save(song, [])

    # THEN: There is still nothing
    assert store.load(song) is None and not store.path.exists()

    # WHEN: It gets one, which is then deleted
    store.save(song, [SHORT])
    store.save(song, [])

    # THEN: That is known, as other computers have to be told
    assert store.load(song) == []


def test_store_ignores_those_of_a_deleted_song(song):
    # GIVEN: A song with a template
    VerseOrderStore().save(song, [SHORT])

    # WHEN: A new song got its number
    new_song = types.SimpleNamespace(id=song.id, create_date='2030-01-01 10:00:00')

    # THEN: That has no templates
    assert VerseOrderStore().load(new_song) is None


def test_store_puts_a_broken_file_aside(song):
    # GIVEN: A file that cannot be read
    store = VerseOrderStore()
    store.path.write_text('{oops', encoding='utf-8')

    # WHEN: It is read
    # THEN: There are no templates, and the file is kept under another name
    assert store.load(song) is None
    assert store.path.with_suffix('.broken').read_text(encoding='utf-8') == '{oops'


@pytest.mark.parametrize('values', [
    (None, 'Name', 'v1'), ('1', 3, 'v1'), ('1', 'Name', None), ('', 'Name', 'v1'), ('1', '  ', 'v1'),
    ('1', 'Name', ' '), ('1', 'Name', 'v1 <b>'), ('1', 'Name', '1')])
def test_useless_templates_are_refused(values):
    # GIVEN: What another computer sent, which may be anything
    # WHEN: It is read
    # THEN: It is no template
    assert make_verse_order(*values) is None


# ---- OpenLyrics ------------------------------------------------------------------------------------------------------

def test_xml_brings_the_templates_and_openlp_can_still_read_it(manager, song):
    # GIVEN: The XML that OpenLP makes of a song
    xml = OpenLyrics(manager).song_to_xml(song)

    # WHEN: Templates are added
    with_orders = add_to_xml(xml, [SHORT, LONG])

    # THEN: They can be read again, and nothing else changed
    assert from_xml(with_orders) == [SHORT, LONG]
    start = with_orders.index('<verseOrderTemplates')
    end = with_orders.index('</verseOrderTemplates>') + len('</verseOrderTemplates>')
    assert with_orders[:start] + with_orders[end:] == xml

    # WHEN: OpenLP reads it, as an older SongSync does
    copy = OpenLyrics(manager).xml_to_song(with_orders)

    # THEN: The song is the same
    assert (copy.title, copy.verse_order, copy.lyrics) == (song.title, song.verse_order, song.lyrics)
    assert not copy.comments


def test_xml_tells_no_templates_from_not_knowing(manager, song):
    # GIVEN: The XML of a song
    xml = OpenLyrics(manager).song_to_xml(song)

    # WHEN: It never had templates
    # THEN: The XML stays as it is, and says nothing about them
    assert add_to_xml(xml, None) == xml and from_xml(xml) is None

    # WHEN: All were deleted
    # THEN: The XML says so
    assert from_xml(add_to_xml(xml, [])) == []


def test_xml_with_useless_templates():
    # GIVEN: XML with a template that has no order, and two with the same ID
    xml = f'<song><properties><verseOrderTemplates xmlns="{NAMESPACE}"><template id="1" name="A"/>' \
          '<template id="2" name="B">v1</template><template id="2" name="C">c1</template></verseOrderTemplates>' \
          '</properties></song>'

    # WHEN: It is read
    # THEN: Only what can be used is there
    assert from_xml(xml) == [VerseOrder('2', 'C', 'c1')]


# ---- The song editor -------------------------------------------------------------------------------------------------

@pytest.fixture
def form(settings, state, manager, song):
    """The song form with the song, and the plugin active"""
    main_window = QtWidgets.QMainWindow()
    registry = Registry()
    registry.register('main_window', main_window)
    registry.register('theme_manager', MagicMock(get_global_theme=Theme, get_theme_data=lambda name: Theme()))
    registry.register('interactive_editor_plugin', MagicMock(is_active=MagicMock(return_value=True)))
    registry.register('service_manager', MagicMock(service_items=[]))
    settings.extend_default_settings({'interactive_editor/interactive mode': False,
                                      'interactive_editor/window': QtCore.QByteArray(),
                                      'interactive_editor/lyrics split': QtCore.QByteArray(),
                                      'interactive_editor/text size': 150})
    media_item = MagicMock()
    media_item.plugin.name = 'songs'
    edit_form = InteractiveEditSongForm(media_item, main_window, manager)
    edit_form.load_song(song.id)
    yield edit_form
    edit_form.interactive_editor.cleanup()
    edit_form.close()


def press_part(bar, name):
    next(action for action in bar.parts_bar.actions() if action.text() == name).trigger()


def make_template(bar, name):
    with patch('interactiveeditor.lib.verseorderbar.NameDialog') as dialog:
        dialog.return_value.exec.return_value = True
        dialog.return_value.name.return_value = name
        bar.on_new()


def test_new_template_is_saved_with_the_song(form, manager, song):
    """A template starts as the order that is shown, and does not change the song's own"""
    # GIVEN: A song from last year in the editor
    song.last_modified = song.last_modified.replace(year=2020)
    manager.save_object(song)
    bar = form.verse_order_bar

    # WHEN: The user makes a template, takes the last part off and adds two others
    make_template(bar, 'Encore')
    assert bar.template_edit.text() == 'V1 C1 V2'
    bar.on_remove_last()
    press_part(bar, 'V1')
    press_part(bar, 'C1')

    # THEN: Nothing is saved yet
    assert VerseOrderStore().load(song) is None

    # WHEN: The song is saved
    form.accept()

    # THEN: So is the template, and the song's own order is the same. SongSync sees that there is something to send
    (order,) = VerseOrderStore().load(song)
    assert (order.name, order.order) == ('Encore', 'v1 c1 v1 c1')
    assert song.verse_order == 'v1 c1 v2'
    assert song.last_modified.year > 2020


def test_only_the_template_changes_the_song_date(form, manager, song):
    """A template is not in the database, but its edit has to be seen by SongSync. Saving nothing new is no edit"""
    # GIVEN: A song with a template, saved last year
    VerseOrderStore().save(song, [SHORT])
    old = song.last_modified.replace(year=2020)
    form.load_song(song.id)
    with patch.object(InteractiveEditSongForm.__mro__[2], 'save_song'):
        song.last_modified = old
        manager.save_object(song)

        # WHEN: It is saved without a change
        form.save_song()

        # THEN: The date stays
        assert song.last_modified == old

        # WHEN: The template is edited
        form.verse_order_bar.combo_box.setCurrentIndex(1)
        press_part(form.verse_order_bar, 'V2')
        form.save_song()

    # THEN: The song has a new date
    assert song.last_modified.year > 2020
    assert VerseOrderStore().load(song) == [SHORT._replace(order='v1 c1 v2')]


def test_cancel_and_preview_save_no_templates(form, song):
    # GIVEN: A new template
    make_template(form.verse_order_bar, 'Encore')

    # WHEN: The song is previewed, and the edit is cancelled
    form.save_song(preview=True)
    form.reject()

    # THEN: There is none
    assert VerseOrderStore().load(song) is None

    # WHEN: The song is edited again
    form.load_song(song.id)

    # THEN: It is not in the list either
    assert form.verse_order_bar.combo_box.count() == 1


def test_own_order_is_edited_with_the_parts(form, song):
    # GIVEN: A song with its own order chosen
    bar = form.verse_order_bar
    assert not bar.rename_button.isEnabled() and not bar.delete_button.isEnabled()

    # WHEN: A part is added, and the song is saved
    press_part(bar, 'C1')
    form.accept()

    # THEN: The song has that order, and no templates
    assert song.verse_order == 'v1 c1 v2 c1'
    assert VerseOrderStore().load(song) is None


def test_rename_and_delete(form, song):
    # GIVEN: A song with two templates
    VerseOrderStore().save(song, [SHORT, LONG])
    form.load_song(song.id)
    bar = form.verse_order_bar

    # WHEN: One is renamed, and the other deleted
    bar.combo_box.setCurrentIndex(1)
    with patch('interactiveeditor.lib.verseorderbar.NameDialog') as dialog:
        dialog.return_value.exec.return_value = True
        dialog.return_value.name.return_value = 'Brief'
        bar.on_rename()
    bar.combo_box.setCurrentIndex(2)
    bar.on_delete()

    # THEN: The song's own order is chosen, and the renamed one is the same template
    assert bar.combo_box.currentIndex() == 0
    form.accept()
    assert VerseOrderStore().load(song) == [SHORT._replace(name='Brief')]


@pytest.mark.parametrize('text, message', [('v1 b1', 'has B1, which is not in the lyrics'), ('', 'is empty')])
def test_wrong_template_is_not_saved(form, song, text, message):
    # GIVEN: A template with a part that is not in the lyrics, or none
    bar = form.verse_order_bar
    make_template(bar, 'Encore')
    bar.template_edit.setText(text)
    bar.template_edit.textEdited.emit(text)
    bar.combo_box.setCurrentIndex(0)

    # WHEN: The song is saved
    with patch(ERROR_BOX) as error_box:
        form.accept()

    # THEN: The user is told, and sees the template. Nothing was saved
    assert message in error_box.call_args.kwargs['message']
    assert bar.combo_box.currentText() == 'Encore'
    assert form.song is not None and VerseOrderStore().load(song) is None


def test_names_are_not_used_twice(form):
    # GIVEN: The window for a name
    dialog = NameDialog(form, 'New', '', ['Short'])
    ok_button = dialog.button_box.button(QtWidgets.QDialogButtonBox.Ok)

    # WHEN: Names are typed
    # THEN: Only a new one can be used
    for text, is_right in (('', False), ('  ', False), (' short ', False), ('Short 2', True)):
        dialog.name_edit.setText(text)
        assert ok_button.isEnabled() is is_right
    assert dialog.name() == 'Short 2'


def test_parts_follow_the_interactive_editor(form):
    # GIVEN: The interactive editor
    form.on_mode_toggle()

    # WHEN: A section is added to the lyrics
    form.interactive_editor.text_edit.setPlainText('[Verse 1]\nOne\n\n[Bridge 1]\nHigher')
    form.interactive_editor.refresh_slides()

    # THEN: It can be added to the order
    assert [action.text() for action in form.verse_order_bar.parts_bar.actions()] == ['V1', 'B1']


def test_new_song_has_no_templates(form, song):
    # GIVEN: The form with a song that has one
    VerseOrderStore().save(song, [SHORT])
    form.load_song(song.id)
    assert form.verse_order_bar.combo_box.count() == 2

    # WHEN: A new song is made
    form.new_song()

    # THEN: That has only its own order
    assert form.verse_order_bar.combo_box.count() == 1


# ---- The service -----------------------------------------------------------------------------------------------------

@pytest.fixture
def service(manager, song, state, monkeypatch):
    """A service with the song in it twice"""
    for name in ('get_service_repr', 'set_from_service', 'merge'):
        monkeypatch.setattr(ServiceItem, name, getattr(ServiceItem, name))
    for name in ('replace_service_item', '_repaint_service_list'):
        monkeypatch.setattr(ServiceManager, name, getattr(ServiceManager, name))
    monkeypatch.setattr(SongMediaItem, 'on_remote_edit', SongMediaItem.on_remote_edit)
    serviceorders.install_service_orders()

    def build_service_item(list_item, context=None):
        assert list_item.data(QtCore.Qt.UserRole) == song.id
        item = ServiceItem(types.SimpleNamespace(name='songs'))
        item.edit_id, item.title = song.id, song.title
        texts = {'v1': 'One', 'c1': 'Sing', 'v2': 'Two'}
        for part in song.verse_order.split():
            if part in texts:
                item.add_from_text(texts[part], part)
        return item
    registry = Registry()
    registry.register('renderer', types.SimpleNamespace(format_slide=lambda text, item: [text]))
    registry.register('songs_plugin', types.SimpleNamespace(manager=manager))
    registry.register('songs', types.SimpleNamespace(build_service_item=build_service_item))
    list_item = QtWidgets.QListWidgetItem()
    list_item.setData(QtCore.Qt.UserRole, song.id)
    service_manager = MagicMock()
    service_manager.service_items = [{'service_item': build_service_item(list_item)} for _number in range(2)]
    service_manager.find_service_item.return_value = (0, -1)
    # The form has one too, when a test uses both
    registry.remove('service_manager')
    registry.register('service_manager', service_manager)
    return service_manager


def shown(item):
    return [slide['verse'] for slide in item.slides]


def test_choose_changes_one_item_and_not_the_song(service, manager, song):
    # GIVEN: A song that is in the service twice
    first, second = (entry['service_item'] for entry in service.service_items)

    # WHEN: A template is chosen for one
    choose([0], [LONG])

    # THEN: Only that item has the order, and the song has not changed
    assert shown(first) == ['V1', 'C1', 'V2', 'C1', 'C1'] and get_choice(first) == LONG
    assert shown(second) == ['V1', 'C1', 'V2'] and get_choice(second) is None
    assert song.verse_order == 'v1 c1 v2' and not manager.session.dirty
    service.set_modified.assert_called_once()

    # WHEN: The song's own order is chosen again
    choose([0], [None])

    # THEN: The item has that
    assert shown(first) == ['V1', 'C1', 'V2'] and get_choice(first) is None


def test_order_without_any_verse_of_the_song(service):
    # GIVEN: A template with only a verse that is gone
    item = service.service_items[0]['service_item']

    # WHEN: It is chosen
    # THEN: The item stays as it was
    assert set_choice(item, VerseOrder('3', 'Old', 'b1')) is False
    assert shown(item) == ['V1', 'C1', 'V2'] and get_choice(item) is None


def test_choice_is_in_the_service_file(service):
    # GIVEN: An item with a template
    item = service.service_items[0]['service_item']
    set_choice(item, SHORT)

    # WHEN: The service is saved and loaded
    saved = {'serviceitem': item.get_service_repr(False)}
    loaded = ServiceItem()
    loaded.set_from_service(saved)

    # THEN: It still has it, with its slides
    assert get_choice(loaded) == SHORT and shown(loaded) == ['V1', 'C1']


@pytest.mark.parametrize('value', [None, 'Short', {'id': 1}, {'id': '1', 'name': 'A', 'order': '<b>'}])
def test_anything_in_a_service_file(service, value):
    # GIVEN: A service file with something else in the place of a template
    saved = {'serviceitem': service.service_items[0]['service_item'].get_service_repr(False)}
    saved['serviceitem']['header'][KEY] = value

    # WHEN: It is loaded
    loaded = ServiceItem()
    loaded.set_from_service(saved)

    # THEN: The item has no template
    assert get_choice(loaded) is None


def test_edited_song_keeps_its_template(service, song):
    """OpenLP makes the item again in the song's own order, and then merges the old one into it"""
    # GIVEN: An item with a template that was edited since
    old_item, new_item = (entry['service_item'] for entry in service.service_items)
    set_choice(old_item, SHORT)
    VerseOrderStore().save(song, [SHORT._replace(order='c1 v2')])

    # WHEN: OpenLP replaces the item
    new_item.merge(old_item)

    # THEN: The new one has the template as it is now
    assert shown(new_item) == ['C1', 'V2']


def test_each_place_in_the_service_keeps_its_own_order(service):
    """OpenLP itself puts the same new item in all places"""
    # GIVEN: A song that is in the service with a template, and without
    first, second = (entry['service_item'] for entry in service.service_items)
    set_choice(first, SHORT)
    new_item = Registry().get('songs').build_service_item(MagicMock(data=lambda role: second.edit_id))

    # WHEN: OpenLP replaces them after an edit
    ServiceManager.replace_service_item(service, new_item)

    # THEN: Both are new, in their own order, and still the same items for what is live
    items = [entry['service_item'] for entry in service.service_items]
    assert [shown(item) for item in items] == [['V1', 'C1'], ['V1', 'C1', 'V2']]
    assert [item.unique_identifier for item in items] == [first.unique_identifier, second.unique_identifier]


def test_edited_templates_change_the_service(service):
    # GIVEN: Two items with different templates
    first, second = (entry['service_item'] for entry in service.service_items)
    set_choice(first, SHORT)
    set_choice(second, LONG)

    # WHEN: One template is changed and the other deleted
    changed = SHORT._replace(name='Brief', order='v2')
    update_service(first.edit_id, [changed])

    # THEN: The items follow
    assert shown(first) == ['V2'] and get_choice(first) == changed
    assert shown(second) == ['V1', 'C1', 'V2'] and get_choice(second) is None


@pytest.mark.parametrize('position, preview, expected', [(0, False, 2), (1, False, 0), (0, True, 0), (-1, False, 0)])
def test_editor_opens_with_the_order_in_use(form, service, song, position, preview, expected):
    """An edit of an order that the song does not have in the service does not show there"""
    # GIVEN: A song with two templates, and one of them is chosen for its first place in the service
    VerseOrderStore().save(song, [SHORT, LONG])
    set_choice(service.service_items[0]['service_item'], LONG)
    service.find_service_item.return_value = (position, -1)
    media_item = MagicMock(edit_song_form=form)
    opened = []
    form.exec = lambda: opened.append(form.verse_order_bar.combo_box.currentIndex())

    # WHEN: It is edited from the service, or from the preview
    SongMediaItem.on_remote_edit(media_item, song.id, preview)

    # THEN: The editor has the order of that place in the service, or else the song's own
    assert opened == [expected]

    # WHEN: It is edited from the library after that
    form.load_song(song.id)

    # THEN: It has the song's own order
    assert form.verse_order_bar.combo_box.currentIndex() == 0


def test_order_in_use_that_the_song_does_not_have(form, song):
    # GIVEN: A template from another computer, which the song does not have here
    VerseOrderStore().save(song, [SHORT])
    form.order_in_use = LONG

    # WHEN: The song is edited
    form.load_song(song.id)

    # THEN: The editor has the song's own order
    assert form.verse_order_bar.combo_box.currentIndex() == 0


@pytest.mark.parametrize('row, expected', [(0, 0), (1, 1), (3, 2), (2, 0), (9, 0)])
def test_same_slide(row, expected):
    # GIVEN: An order with a chorus twice, and one with another verse in between
    def slides(*names):
        return [{'verse': name, 'text': name} for name in names]
    old, new = slides('V1', 'C1', 'V2', 'C1'), slides('V1', 'C1', 'C1', 'V3')

    # WHEN: The slide with the same words is looked for
    # THEN: It is the same time they come up, or the first slide when they are gone
    assert serviceorders._same_slide(old, row, new) == expected
