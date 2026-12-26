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
Tests of the blocks of themes: in the files of themes, on the canvas, and on OpenLP's own displays.
"""
import json
import types

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from test_windows import answer, close, drag, mouse, open_editor, place, shows, style  # noqa: F401
from web import js, until

from openlp.core.common.enum import ServiceItemType
from openlp.core.common.registry import Registry
from openlp.core.display.render import ThemePreviewRenderer
from openlp.core.lib.theme import Theme
from themedesigner.lib import screen, themes
from themedesigner.lib.blocks import BIBLES, BLOCKS, HIDE_FOOTER, clean_blocks, new_blocks
from themedesigner.lib.common.samples import BIBLE, SONG, get_state
from themedesigner.lib.pictures import PICTURES, clean_pictures, read_picture
from themedesigner.lib.themes import FOOTER, MAIN

VERSE = [{'verse': 'v1', 'text': 'Amazing grace', 'footer': 'Footer'},
         {'verse': 'v2', 'text': 'Two', 'footer': 'Footer'}]
TEXTS = """[].filter.call(document.querySelectorAll('.theme-blocks .sd-block'), function (e) {
    return getComputedStyle(e).visibility !== 'hidden'
}).map(function (e) { return e.innerText.trim() })"""


def make(name, **settings):
    """A block of the menu, by its name."""
    block = next(function() for _icon, text, function in new_blocks(1920, 1080, 'Arial') if text == name)
    return dict(block, **settings)


@pytest.fixture
def plugin(monkeypatch):
    """The plugin, turned on, with its additions to OpenLP's displays."""
    plugin = types.SimpleNamespace(is_active=lambda: True)
    screen.install()
    monkeypatch.setattr(screen, 'is_active', lambda: plugin.is_active())
    return plugin


# ---- The files -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('blocks', [None, 'x', {}, [None, 1, {}, {'type': 'nonsense'}, {'type': 'message'}]])
def test_nonsense_is_left_out(blocks):
    # GIVEN: Something else than blocks in the file of a theme, or blocks that are for stages
    # WHEN: They are read
    # THEN: Nothing is left, without an error
    assert clean_blocks(blocks) == []


def test_blocks_behind_the_text_come_first():
    # GIVEN: A text and a shape behind the main text
    text, shape = make('Text'), make('Shape')
    assert shape['behind'] and not text['behind']

    # WHEN: They are read in the other order
    # THEN: What is behind comes first, and nothing else is changed
    assert clean_blocks([text, shape]) == [shape, text]


def test_openlp_keeps_the_blocks(manager, picture):
    # GIVEN: A theme with blocks and without the footer
    pictures = [read_picture(picture)[0]]
    logo = make('Picture')
    logo['options']['file'] = pictures[0]['name']
    blocks = clean_blocks([make('Shape'), make('Bible Reference'), logo])
    design = themes.to_design(manager.get_theme_data('Sunset'))
    design.update({BLOCKS: blocks, HIDE_FOOTER: True, PICTURES: pictures})
    themes.save(design)
    manager.load_themes()

    # WHEN: OpenLP copies it, exports that and imports it again
    manager.clone_theme_data(manager.get_theme_data('Sunset'), 'Copy')
    archive = manager.theme_path.parent / 'Copy.otz'
    assert manager._export_theme(archive, 'Copy')
    manager.delete_theme('Copy')
    assert not (manager.theme_path / 'Copy').exists()
    manager.unzip_theme(archive)
    manager.load_themes()

    # THEN: All of it is still there
    found = themes.to_design(manager.get_theme_data('Copy'))
    assert found[BLOCKS] == blocks and found[HIDE_FOOTER] is True
    assert found['background_filename'].is_file()
    assert found[PICTURES] == pictures and pictures


def test_themes_without_blocks_get_nothing_extra(manager):
    # GIVEN: A theme that OpenLP made
    # WHEN: It is saved by the plugin
    themes.save(themes.to_design(manager.get_theme_data('Plain')))

    # THEN: There is nothing of the plugin in its file
    assert 'designer' not in (manager.theme_path / 'Plain' / 'Plain.json').read_text()


# ---- OpenLP's displays -----------------------------------------------------------------------------------------------

@pytest.fixture
def display(manager, plugin, qtbot):
    """One of OpenLP's own displays, as it makes the pictures of themes and its previews with."""
    display = ThemePreviewRenderer(None, can_show_startup_screen=False)
    display.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
    display.resize(960, 540)
    display.show()
    assert until(lambda: display.is_initialised)
    display.set_scale(.5)
    yield display
    display.deregister_display()
    display.close()


def theme_with(*blocks, **settings):
    theme = Theme()
    vars(theme).update({BLOCKS: list(blocks), **settings})
    return theme


def texts(display):
    return js(display.webview.page(), TEXTS)


def give(display, theme, item=None):
    """Show slides with a theme, as OpenLP does."""
    display.set_theme(theme, service_item_type=ServiceItemType.Text)
    display.load_verses(VERSE)


def controller_of(display, sample, **changes):
    """Make the display that of what is live."""
    item = dict(get_state(sample)['item'], **changes)
    service_item = types.SimpleNamespace(is_text=lambda: True, to_dict=lambda: json.loads(json.dumps(item)),
                                         unique_identifier='1', get_display_title=lambda: item['title'])
    following = types.SimpleNamespace(unique_identifier='2', get_display_title=lambda: 'Sermon')
    box = types.SimpleNamespace(isChecked=lambda: False)
    controller = types.SimpleNamespace(displays=[display], preview_display=None, service_item=service_item,
                                       selected_row=0, blank_screen=box, theme_screen=box, desktop_screen=box)
    Registry().register('live_controller', controller)
    Registry().register('service_manager', types.SimpleNamespace(service_items=[{'service_item': service_item},
                                                                                {'service_item': following}]))
    return controller


def test_a_display_shows_the_live_bible_verse(display):
    # GIVEN: A display with a Bible verse
    controller_of(display, BIBLE)

    # WHEN: It gets a theme with blocks, of which one is only for songs
    give(display, theme_with(*(make(name) for name in ('Bible Reference', 'Bible Version', 'Title', 'Next Item'))))

    # THEN: They have the data of the verse
    assert until(lambda: texts(display) == ['Psalm 23:1', 'King James Version', 'Sermon']), texts(display)

    # WHEN: OpenLP goes to the next slide
    display.go_to_slide(1)

    # THEN: They follow
    assert until(lambda: texts(display)[0] == 'Psalm 23:2'), texts(display)


def test_a_display_shows_the_live_song(display):
    # GIVEN: A display with a song
    controller_of(display, SONG)

    # WHEN: It gets a theme with blocks
    give(display, theme_with(*(make(name) for name in ('Bible Reference', 'Title', 'Authors', 'Copyright'))))

    # THEN: They have the data of the song, and that of Bible verses is not there
    assert until(lambda: texts(display) == ['Amazing Grace', 'John Newton', 'Public Domain']), texts(display)


def test_text_is_never_html(display):
    # GIVEN: A song with HTML in its title
    controller_of(display, SONG, title='<img src=x onerror="document.title=1"><b>Bold</b>')

    # WHEN: A block shows that
    give(display, theme_with(make('Title')))

    # THEN: It is there as text
    assert until(lambda: '<b>Bold</b>' in ''.join(texts(display) or [])), texts(display)


def test_places_are_those_of_the_screen(display):
    # GIVEN: A small preview of a screen of 1920 x 1080
    # WHEN: It shows a block
    block = make('Shape', x=960, y=540, w=480, h=270)
    give(display, theme_with(block))

    # THEN: It is at the same part of the preview, behind the text and in front of the background
    assert until(lambda: texts(display) is not None and len(texts(display)) == 1)
    until(lambda: False, .3)
    picture = display.webview.grab().toImage()
    ratio = picture.width() / 960
    colors = [picture.pixelColor(round(x * ratio), round(y * ratio)).lightness() for x, y in ((600, 330), (400, 330))]
    assert colors[0] == colors[1] == 0
    give(display, theme_with(dict(block, style=dict(block['style'], fill='#ffffff', fill_opacity=100))))
    until(lambda: False, .5)
    picture = display.webview.grab().toImage()
    inside, outside = ([(490, 280), (710, 395)], [(470, 280), (490, 260), (730, 395), (710, 415)])
    assert all(picture.pixelColor(round(x * ratio), round(y * ratio)).lightness() > 250 for x, y in inside)
    assert all(picture.pixelColor(round(x * ratio), round(y * ratio)).lightness() < 5 for x, y in outside)


def test_the_footer_can_be_hidden(display):
    # GIVEN: A theme that hides the footer
    page = display.webview.page()
    footer = "getComputedStyle(document.querySelector('.footer')).visibility"

    # WHEN: It is shown, and then a theme without that
    give(display, theme_with(**{HIDE_FOOTER: True}))
    assert until(lambda: js(page, footer) == 'hidden')
    give(display, Theme())

    # THEN: The footer is there again
    assert until(lambda: js(page, footer) == 'visible')


def test_other_content_and_other_themes_have_no_blocks(display, plugin):
    # GIVEN: A display with a block
    give(display, theme_with(make('Text')))
    assert until(lambda: texts(display) == ['Your text'])

    # WHEN: It gets a theme without blocks, or something else than slides, or the plugin is turned off
    # THEN: The block is gone each time
    give(display, Theme())
    assert until(lambda: texts(display) == [])
    give(display, theme_with(make('Text')))
    assert until(lambda: texts(display) == ['Your text'])
    display.finish_with_current_item()
    assert until(lambda: texts(display) == [])
    plugin.is_active = lambda: False
    give(display, theme_with(make('Text')))
    until(lambda: False, .3)
    assert texts(display) == []


def test_blocks_hide_with_the_text(display):
    # GIVEN: A display with a block
    give(display, theme_with(make('Text')))
    assert until(lambda: texts(display) == ['Your text'])
    page = display.webview.page()
    opacity = "getComputedStyle(document.querySelector('.theme-blocks.front')).opacity"

    # WHEN: OpenLP shows only the background of the theme, and then all of it
    display.run_in_display('toTheme')
    assert until(lambda: js(page, opacity) == '0')
    display.run_in_display('show')

    # THEN: The block goes and comes with the text
    assert until(lambda: js(page, opacity) == '1')


def test_a_display_without_blocks_is_left_alone(display):
    # GIVEN: A theme of OpenLP
    # WHEN: It is shown
    give(display, Theme())

    # THEN: The page has nothing of the plugin
    assert js(display.webview.page(), 'typeof ThemeBlocks') == 'undefined'


def test_a_broken_theme_still_shows_its_slides(display):
    # GIVEN: A theme with nonsense for blocks
    # WHEN: It is shown
    give(display, theme_with({'type': 'text', 'x': 'left', 'text': 5, 'runs': 'x', 'style': None}, 7))

    # THEN: The slides are there
    assert until(lambda: 'Amazing grace' in js(display.webview.page(), "document.querySelector('.slides').innerText"))


# ---- The editor ------------------------------------------------------------------------------------------------------

@pytest.fixture
def editor(open_editor):  # noqa: F811
    return open_editor('Sunset')


def on_canvas(editor):
    return js(editor.canvas.view.page(), TEXTS.replace('document', 'canvas.page().document')
              .replace('getComputedStyle', 'canvas.page().getComputedStyle'))


def add(editor, name):
    next(action for action in editor.add_menu.actions() if action.text() == name).trigger()
    return editor.block()


def names(editor):
    return [editor.part_list.item(row).text() for row in range(editor.part_list.count())]


def test_add_a_block_with_data(editor, manager):
    # GIVEN: The editor with a Bible verse
    editor.sample_box.setCurrentIndex(editor.sample_box.findData(BIBLE))
    editor._show_sample()

    # WHEN: The Bible reference is added, and the version is put behind it
    block = add(editor, 'Bible Reference')
    assert editor.panels.currentWidget() is editor.block_panel
    texts_of_menu = [action.text() for action in editor.block_panel.insert_menu.actions()]
    editor.block_panel.rich_text.moveCursor(editor.block_panel.rich_text.textCursor().End)
    editor.block_panel.rich_text.insertPlainText(' - ')
    editor.block_panel.rich_text.insert_data('version')

    # THEN: The canvas shows both, and saving keeps them
    assert 'Bible Version' in texts_of_menu and 'Notes of the Item' not in texts_of_menu
    assert until(lambda: on_canvas(editor) == ['Psalm 23:1 - King James Version']), on_canvas(editor)
    assert editor.save()
    assert manager.get_theme_data('Sunset').designer_blocks[0]['runs'] == block['runs']
    assert [run.get('data') for run in block['runs']] == ['reference', None, 'version']
    assert block['show'] == BIBLES


def test_drag_and_undo(editor):
    # GIVEN: A text on the canvas
    block = add(editor, 'Text')
    until(lambda: False, .3)
    x, y = block['x'], block['y']
    state = js(editor.canvas.view.page(), 'canvas.state()')
    start = (state['left'] + (x + block['w'] / 2) * state['scale'],
             state['top'] + (y + block['h'] / 2) * state['scale'])

    # WHEN: It is dragged
    drag(editor, start, 200, 100)

    # THEN: It has another place, also on the canvas, and undo takes it back, and then the text itself
    assert abs(editor.block()['x'] - x - 200) <= 4 and abs(editor.block()['y'] - y - 100) <= 4
    left = "canvas.page().document.querySelector('.theme-blocks .sd-block').style.left"
    assert js(editor.canvas.view.page(), left) == f"{editor.block()['x']}px"
    editor.undo()
    assert (editor.block()['x'], editor.block()['y']) == (x, y)
    editor.undo()
    assert editor.blocks == [] and editor.part == MAIN and not editor.is_changed()


def test_order(editor):
    # GIVEN: A shape, which starts behind the text, and a text
    shape, text = add(editor, 'Shape'), add(editor, 'Text')
    assert names(editor) == ['Text', 'Main Text', 'Footer', 'Shape', 'Background', 'Transition']

    # WHEN: The shape is brought forward twice, and the text is sent back twice
    editor.select(shape['id'])
    editor.move_layer(1)
    assert names(editor)[:4] == ['Text', 'Shape', 'Main Text', 'Footer'] and not editor.block()['behind']
    editor.move_layer(1)
    assert names(editor)[:2] == ['Shape', 'Text']
    editor.select(text['id'])
    editor.move_layer(-1)

    # THEN: The list, the design and the canvas have that order
    assert names(editor)[:4] == ['Shape', 'Main Text', 'Footer', 'Text'] and editor.block()['behind']
    behind = "canvas.page().document.querySelector('.behind').innerText.trim()"
    assert until(lambda: js(editor.canvas.view.page(), behind) == 'Your text')


def test_duplicate_paste_and_delete(editor):
    # GIVEN: A clock
    add(editor, 'Clock')
    assert editor.toolbar.actions['delete'].isEnabled()

    # WHEN: It is duplicated, copied and pasted, and one is deleted
    editor.duplicate()
    editor.copy()
    editor.paste()
    assert len(editor.blocks) == 3 and len({block['id'] for block in editor.blocks}) == 3
    editor.delete()

    # THEN: Two are left, and nothing of OpenLP's own can be deleted
    assert len(editor.blocks) == 2 and editor.part == MAIN
    assert not editor.toolbar.actions['delete'].isEnabled()
    editor.delete()
    assert len(editor.blocks) == 2


def test_rename_and_settings(editor):
    # GIVEN: A text
    add(editor, 'Text')

    # WHEN: It gets another name and colour, and is centred
    editor.part_list.currentItem().setText('Welcome')
    editor.block_panel.fields['text', 'color'][0]._choose('#ff0000')
    editor.block_panel.placed.emit('center_h')

    # THEN: The design has it, and the numbers are in pixels
    block = editor.block()
    assert block['name'] == 'Welcome' and block['text']['color'] == '#ff0000'
    assert block['x'] == (1920 - block['w']) // 2
    assert editor.block_panel.fields['', 'x'][0].spin.value() == block['x']


def test_hide_the_footer(editor):
    # GIVEN: The settings of the footer
    editor.select(FOOTER)

    # WHEN: It is hidden
    editor.area_panels[FOOTER].fields[HIDE_FOOTER][0].click()

    # THEN: It is not on the canvas
    assert editor.design[HIDE_FOOTER] is True
    assert shows(editor, '.footer', 'visibility', 'hidden') is True


def test_the_look_of_another_theme_keeps_the_blocks(editor, manager):
    # GIVEN: A theme with a block
    add(editor, 'Text')

    # WHEN: It gets the look of another theme
    editor.edit(themes.get_look(themes.to_design(manager.get_theme_data('Plain'))))

    # THEN: The block is still there
    assert len(editor.blocks) == 1
    QtWidgets.QApplication.processEvents()


# ---- Pictures --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('picture', [
    None, {}, {'name': '../x.png', 'data': 'AAAA'}, {'name': 'x.svg', 'data': 'AAAA'},
    {'name': 'x.png', 'data': '"><b>'}, {'name': 'x.png'}, {'name': 'x.png', 'data': ''}])
def test_nonsense_for_pictures_is_left_out(picture):
    # GIVEN: Something else than a picture in the file of a theme
    # WHEN: It is read
    # THEN: It is left out
    assert clean_pictures([picture]) == []


def test_large_pictures_are_made_smaller(qapp, tmp_path):
    # GIVEN: A large photo, of a type that browsers do not all have
    photo = QtGui.QImage(4000, 3000, QtGui.QImage.Format.Format_RGB32)
    photo.fill(QtGui.QColor('red'))
    assert photo.save(str(tmp_path / 'photo.bmp'))

    # WHEN: The photo is read
    picture, size = read_picture(tmp_path / 'photo.bmp')

    # THEN: It is no larger than a screen, in a type that the page can show
    image = QtGui.QImage()
    image.loadFromData(QtCore.QByteArray.fromBase64(picture['data'].encode()))
    assert size == (4000, 3000) and (image.width(), image.height()) == (1440, 1080)
    assert picture['name'].endswith(('.png', '.jpg'))


def picture_on_canvas(editor):
    return js(editor.canvas.view.page(), "[].map.call(canvas.page().document.querySelectorAll('.sd-picture'), "
                                         "function (e) { return [e.naturalWidth, e.src.slice(0, 22)] })")


def test_add_a_picture(editor, manager, picture, monkeypatch):
    # GIVEN: A picture on the computer, of 64 x 36
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *_: (str(picture), ''))

    # WHEN: It is added
    block = add(editor, 'Picture')

    # THEN: It is on the canvas in its own shape, and in the theme when the file is gone
    assert until(lambda: picture_on_canvas(editor) == [[64, 'data:image/png;base64,']]), picture_on_canvas(editor)
    assert abs(block['w'] / block['h'] - 64 / 36) < .02
    picture.unlink()
    assert editor.save()
    theme = manager.get_theme_data('Sunset')
    assert [item['name'] for item in theme.designer_pictures] == [block['options']['file']]


def test_no_picture_chosen(editor, monkeypatch):
    # GIVEN: A user who closes the window with files
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *_: ('', ''))

    # WHEN: They want to add a picture
    add(editor, 'Picture')

    # THEN: Nothing is added
    assert editor.blocks == [] and not editor.is_changed()


def test_a_file_that_is_no_picture(editor, errors, tmp_path):
    # GIVEN: A text file with the name of a picture
    (tmp_path / 'fake.png').write_text('nothing')

    # WHEN: It is added
    editor.set_picture(tmp_path / 'fake.png', make('Picture'))

    # THEN: The user is told, and nothing is added
    assert len(errors) == 1 and 'could not be added' in errors[0]
    assert editor.blocks == [] and editor.design[PICTURES] == []


def test_replace_a_picture_and_undo(editor, manager, picture, tmp_path):
    # GIVEN: A theme with a picture, which is replaced by another one
    editor.set_picture(picture, make('Picture'))
    first = editor.block()['options']['file']
    other = tmp_path / 'other.png'
    QtGui.QImage(10, 20, QtGui.QImage.Format.Format_RGB32).save(str(other))
    editor.set_picture(other)
    assert until(lambda: picture_on_canvas(editor)[0][0] == 10)
    assert editor.save()
    assert len(manager.get_theme_data('Sunset').designer_pictures) == 1

    # WHEN: That is undone after saving, and saved again
    editor.undo()

    # THEN: The first picture is there again, and only that is in the theme
    assert until(lambda: picture_on_canvas(editor)[0][0] == 64)
    assert editor.save()
    assert [item['name'] for item in manager.get_theme_data('Sunset').designer_pictures] == [first]


def test_a_display_shows_the_picture(display, picture):
    # GIVEN: A theme with a picture
    data = read_picture(picture)[0]
    block = make('Picture')
    block['options']['file'] = data['name']

    # WHEN: OpenLP shows it
    give(display, theme_with(block, **{PICTURES: [data]}))

    # THEN: The picture is on the screen, and OpenLP's own copy of the theme does not have it as well
    page = display.webview.page()
    assert until(lambda: js(page, "(document.querySelector('.sd-picture') || {}).naturalWidth") == 64)
    assert js(page, 'typeof Display._theme.designer_pictures') == 'undefined'
