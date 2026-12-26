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
Tests of the plugin's windows, with a real canvas.
"""
import json
import types

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from web import js, mouse, press_key, show_hidden, until

from openlp.core.common.registry import Registry
from openlp.core.lib.plugin import PluginStatus
from openlp.core.state import State
from stagedesigner.lib import codedialog, editordialog, managerdialog
from stagedesigner.lib.codedialog import CodeDialog, CodeEdit
from stagedesigner.lib.control import StageControl
from stagedesigner.lib.controldialog import ControlDialog
from stagedesigner.lib.common.design import DATA_NAMES, LANDSCAPE, PORTRAIT
from stagedesigner.lib.editordialog import EditorDialog, new_blocks
from stagedesigner.lib.layouts import lower_third, now_and_next
from stagedesigner.lib.managerdialog import ManagerDialog, NewStageDialog
from stagedesigner.lib.common.richtext import RichTextEdit
from stagedesigner.lib.common.samples import BIBLE, LIVE, SONG
from stagedesigner.stagedesignerplugin import CloseGuard, StageDesignerPlugin, is_supported

Buttons = QtWidgets.QMessageBox.StandardButton


@pytest.fixture(autouse=True)
def openlp(settings):
    """The settings of the plugin, which importing it adds."""


@pytest.fixture
def told(monkeypatch):
    """The stages that screens were told about."""
    slugs = []
    for module in (editordialog, codedialog):
        monkeypatch.setattr(module, 'tell_saved', slugs.append)
    return slugs


@pytest.fixture
def answer(monkeypatch):
    """What the user answers to questions, and the questions."""
    asked = types.SimpleNamespace(answer=Buttons.Yes, questions=[])

    def question(parent, title, text, *_):
        asked.questions.append(text)
        return asked.answer
    monkeypatch.setattr(QtWidgets.QMessageBox, 'question', question)
    return asked


@pytest.fixture
def editor(store, qtbot, told, answer):
    dialog = EditorDialog(None, store, store.create('Band', now_and_next()))
    qtbot.addWidget(dialog)
    dialog.resize(1280, 760)
    show_hidden(dialog)
    assert until(lambda: dialog.canvas.is_ready)
    until(lambda: False, .3)
    yield dialog
    answer.answer = Buttons.Discard
    dialog.close()


def canvas_state(editor):
    return js(editor.canvas.view.page(), 'canvas.state()')


def place(editor, block, right=.5, down=.5):
    """A place in a block, in the web view."""
    state = canvas_state(editor)
    return (state['left'] + (block['x'] + block['w'] * right) * state['scale'],
            state['top'] + (block['y'] + block['h'] * down) * state['scale'])


def drag(editor, start, dx, dy, modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
    view = editor.canvas.view
    mouse(view, 'press', *start)
    for part in (.3, .7, 1):
        mouse(view, 'move', start[0] + dx * part, start[1] + dy * part, modifiers)
        until(lambda: False, .05)
    mouse(view, 'release', start[0] + dx, start[1] + dy, modifiers)
    until(lambda: False, .15)


def named(editor, name):
    return next(block for block in editor.blocks if block['name'] == name)


# ---- The canvas ------------------------------------------------------------------------------------------------------

def test_drag_a_block(editor):
    # GIVEN: A block on the canvas
    block = named(editor, 'Current Slide')
    scale = canvas_state(editor)['scale']
    drag(editor, place(editor, block), 60 * scale, 41 * scale, QtCore.Qt.KeyboardModifier.AltModifier)

    # WHEN: It is dragged, and that is undone and redone
    block = named(editor, 'Current Slide')

    # THEN: It is where it was dragged to
    assert editor.selected == block['id']
    assert abs(block['x'] - 120) <= 2 and abs(block['y'] - 231) <= 2
    assert editor.is_changed()
    editor.undo()
    assert named(editor, 'Current Slide')['x'] == 60 and not editor.is_changed()
    editor.redo()
    assert abs(named(editor, 'Current Slide')['x'] - 120) <= 2


def test_drag_snaps_to_other_blocks(editor):
    # GIVEN: A block next to others
    block = named(editor, 'Clock')
    editor.select(block['id'])
    scale = canvas_state(editor)['scale']

    # WHEN: It is dragged almost straight down
    drag(editor, place(editor, block), 0, 300 * scale)

    # THEN: It stays in line with them
    assert named(editor, 'Clock')['x'] == 1500
    drag(editor, place(editor, named(editor, 'Clock')), 7, 0)
    clock = named(editor, 'Clock')
    assert clock['x'] + clock['w'] in (1860, 1880) or clock['x'] % 20 == 0


def test_resize_a_block(editor):
    # GIVEN: A selected block
    block = named(editor, 'Current Slide')
    editor.select(block['id'])
    until(lambda: canvas_state(editor)['selected'] == block['id'])
    before = canvas_state(editor)
    drag(editor, place(editor, block, 1, 1), -900 * before['scale'], -200 * before['scale'],
         QtCore.Qt.KeyboardModifier.AltModifier)

    # WHEN: Its corner is dragged
    block = named(editor, 'Current Slide')

    # THEN: It has the new size, and its text shrinks
    assert abs(block['w'] - 900) <= 3 and abs(block['h'] - 320) <= 3 and (block['x'], block['y']) == (60, 190)
    assert canvas_state(editor)['fontSize'] < before['fontSize'], 'the text must shrink with it'
    assert abs(editor.block_panel.fields['', 'w'][0].value() - block['w'] / 19.2) < .06


def test_a_click_does_not_change_anything(editor):
    # GIVEN: A stage
    drag(editor, place(editor, named(editor, 'Notes')), 1, 1)

    # WHEN: A block is clicked, and then the place next to the screen
    # THEN: It is selected and then not, and nothing has changed
    assert editor.block()['name'] == 'Notes' and not editor.is_changed()
    state = canvas_state(editor)
    drag(editor, (state['left'] - 10, state['top'] - 10), 0, 0)
    assert editor.selected == '' and editor.panels.currentWidget() is editor.stage_panel


def test_keys_on_the_canvas(editor):
    # GIVEN: A block that was clicked
    block = named(editor, 'Clock')
    mouse(editor.canvas.view, 'press', *place(editor, block))

    # WHEN: The arrow keys are pressed
    mouse(editor.canvas.view, 'release', *place(editor, block))

    # THEN: It moves
    assert until(lambda: editor.selected == block['id'])
    press_key(editor.canvas.view, QtCore.Qt.Key.Key_Right)
    press_key(editor.canvas.view, QtCore.Qt.Key.Key_Down)
    assert until(lambda: (named(editor, 'Clock')['x'], named(editor, 'Clock')['y']) == (1502, 42))


def test_shortcuts_work_everywhere(editor):
    # GIVEN: The buttons with a shortcut
    actions = editor.toolbar.actions

    # WHEN: The window is open
    # THEN: The shortcuts are for the whole window, not only for the toolbar
    for name in ('undo', 'redo', 'duplicate', 'delete', 'front', 'back'):
        assert not actions[name].shortcut().isEmpty()
        assert actions[name].shortcutContext() == QtCore.Qt.ShortcutContext.WindowShortcut


def test_double_click_goes_to_the_text(editor):
    # GIVEN: A block with its own text
    title = named(editor, 'Title and Verse')
    editor.select(named(editor, 'Clock')['id'])
    editor.block_panel.setCurrentIndex(1)
    point = place(editor, title)

    # WHEN: It is double-clicked
    for kind in ('press', 'release', 'double', 'release'):
        mouse(editor.canvas.view, kind, *point)

    # THEN: Its text can be edited
    assert until(lambda: editor.selected == title['id'] and
                 editor.block_panel.currentWidget() is editor.block_panel.content_tab)
    assert editor.block_panel.option_groups['text'].isVisibleTo(editor.block_panel)


def test_the_canvas_shows_changes_and_samples(editor):
    # GIVEN: A block with its own text
    title = named(editor, 'Title and Verse')
    editor.select(title['id'])

    # WHEN: The text and the sample are changed
    editor.block_panel.rich_text.setPlainText('Hello')

    # THEN: The canvas shows both
    assert until(lambda: 'Hello' in canvas_state(editor)['texts'])
    editor.sample_box.setCurrentIndex(editor.sample_box.findData(BIBLE))
    editor.sample_box.activated.emit(0)
    assert until(lambda: any('shepherd' in text for text in canvas_state(editor)['texts']))


# ---- The settings ----------------------------------------------------------------------------------------------------

def test_every_block_can_be_added_and_styled(editor, monkeypatch):
    # GIVEN: The buttons to add blocks
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *_: ('', ''))

    # WHEN: Each is used, and the block gets a style
    # THEN: The block has it
    for kind, name, make in new_blocks():
        editor.toolbar.actions['add_' + kind].trigger()
        block = editor.block()
        assert (block['type'], block['name']) == (kind, name)
        panel = editor.block_panel
        for key, value in (('fill_opacity', 40), ('border', 6), ('radius', 50), ('shadow', 20), ('opacity', 70)):
            panel.fields['style', key][0].spin.setValue(value)
            assert block['style'][key] == value
        panel.fields['style', 'fill_on'][0].edited.emit(True)
        assert block['style']['fill_on']
        assert panel.isTabVisible(0) == (kind != 'shape')
    assert not until(lambda: js(editor.canvas.view.page(), 'document.querySelectorAll(".sd-block").length') !=
                     len(editor.blocks), 0)


def test_loading_a_block_does_not_change_it(editor):
    # GIVEN: A stage
    before = json.dumps(editor.design)
    for block in list(editor.blocks):
        editor.select(block['id'])

    # WHEN: Each of its blocks is selected
    editor.select('')

    # THEN: Nothing has changed
    assert json.dumps(editor.design) == before and not editor.history.can_undo()


def test_a_slider_is_one_step_back(editor):
    # GIVEN: A slider that was moved
    editor.select(named(editor, 'Clock')['id'])

    # WHEN: That is undone
    for value in range(60, 90, 5):
        editor.block_panel.fields['text', 'size'][0].slider.setValue(value)

    # THEN: It is as before the slider was moved
    assert named(editor, 'Clock')['text']['size'] == 85
    editor.undo()
    assert named(editor, 'Clock')['text']['size'] == 60
    assert editor.block_panel.fields['text', 'size'][0].spin.value() == 60


def test_copy_style_and_block(editor):
    # GIVEN: A block with a style
    editor.select(named(editor, 'Message')['id'])
    editor.block_panel.style_copied.emit()
    editor.copy()
    editor.select(named(editor, 'Clock')['id'])

    # WHEN: Its style and the block itself are copied
    editor.block_panel.style_pasted.emit()

    # THEN: Another block has the style, and the new blocks have their own IDs
    assert named(editor, 'Clock')['style'] == named(editor, 'Message')['style']
    assert named(editor, 'Clock')['text']['size'] == 60
    count = len(editor.blocks)
    editor.paste()
    editor.duplicate()
    assert len({block['id'] for block in editor.blocks}) == count + 2
    editor.delete()
    assert len(editor.blocks) == count + 1 and editor.selected == ''


def test_layers(editor):
    # GIVEN: The first block, behind all others
    names = [block['name'] for block in editor.blocks]
    editor.select(named(editor, names[0])['id'])

    # WHEN: It is moved to the front and back, and another gets a name
    editor.move_layer(1)

    # THEN: The order and the list follow
    assert [block['name'] for block in editor.blocks][:2] == [names[1], names[0]]
    assert editor.block_list.item(editor.block_list.count() - 2).text() == names[0]
    editor.move_layer(-1)
    editor.move_layer(-1)
    assert [block['name'] for block in editor.blocks] == names
    editor.block_list.item(0).setText('Alert')
    assert editor.blocks[-1]['name'] == 'Alert'


def test_stage_colours(editor):
    # GIVEN: A block that uses a colour of the stage
    panel = editor.stage_panel

    # WHEN: That colour is changed
    panel._change(0, 'color', '#00ff00')

    # THEN: The block has the new one
    assert editor.design['colors'][0]['color'] == '#00ff00'
    editor.select(named(editor, 'Notes')['id'])
    field = editor.block_panel.fields['text', 'color'][0]
    assert (field.value, field.plain_color(), field.text()) == ('@accent', '#00ff00', 'Accent')
    title = "getComputedStyle(document.querySelector('.sd-content')).color"
    assert until(lambda: js(editor.canvas.view.page(), title) == 'rgb(0, 255, 0)')
    editor.select('')
    panel._add_color()
    panel._remove(0)
    until(lambda: False, .05)
    assert len(editor.design['colors']) == 2 and panel.color_rows.count() == 2


def test_portrait(editor, answer):
    # GIVEN: A stage without a layout for tall screens
    editor.shape_box.setCurrentIndex(editor.shape_box.findData(PORTRAIT))

    # WHEN: The user makes one, changes it and undoes that
    editor.shape_box.activated.emit(1)

    # THEN: The wide layout stays the same
    assert editor.shape == PORTRAIT and len(answer.questions) == 1
    assert until(lambda: js(editor.canvas.view.page(), "document.querySelector('.sd-stage').style.width") == '1080px')
    editor.select(named(editor, 'Clock')['id'])
    editor.block_panel.placed.emit('fill_width')
    assert editor.block()['w'] == 1080
    assert next(b for b in editor.design[LANDSCAPE]['blocks'] if b['name'] == 'Clock')['w'] == 360
    editor.undo()
    editor.undo()
    assert editor.shape == LANDSCAPE and editor.design[PORTRAIT] is None


def test_add_a_picture(editor, tmp_path, monkeypatch):
    # GIVEN: A picture on this computer
    picture = tmp_path / 'logo.png'
    image = QtGui.QImage(20, 10, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor('red'))
    image.save(str(picture))
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *_: (str(picture), ''))

    # WHEN: It is added and the stage is saved
    editor.toolbar.actions['add_image'].trigger()

    # THEN: It is on the canvas at once, but only with the stage after saving
    assert editor.block()['options']['file'] == 'logo.png'
    width = "(document.querySelector('.sd-picture') || {}).naturalWidth"
    assert until(lambda: js(editor.canvas.view.page(), width) == 20)
    assert not (editor.stage.folder / 'images' / 'logo.png').exists(), 'not before it is saved'
    assert editor.save()
    assert (editor.stage.folder / 'images' / 'logo.png').is_file()


def test_save_and_close(editor, store, told, answer):
    # GIVEN: A stage with changes
    editor.name_edit.setText('Singers')
    editor.name_edit.textEdited.emit('Singers')
    answer.answer = Buttons.Cancel

    # WHEN: The user cancels closing, and then saves
    editor.reject()

    # THEN: The window stays open, and then the stage is saved and the screens are told
    assert editor.isVisible()
    answer.answer = Buttons.Save
    editor.reject()
    assert not editor.isVisible()
    assert store.get('band').name == 'Singers' and told == ['band']


def test_without_changes_nothing_is_asked(editor, answer):
    # GIVEN: A stage without changes
    editor.close()

    # WHEN: The window is closed
    # THEN: The user is not asked anything
    assert not editor.isVisible() and not answer.questions


# ---- Text with data --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize('runs', [
    [], [{'text': 'a'}], [{'data': 'title'}], [{'data': 'title'}, {'data': 'title'}],
    [{'text': 'Now:\n\n', 'bold': True}, {'data': 'slide', 'italic': True}, {'text': ' x ', 'color': '@a'}],
    [{'data': name} for name in DATA_NAMES],
])
def test_text_is_the_same_after_loading(qtbot, runs):
    # GIVEN: A text of a design
    edit = RichTextEdit(lambda: [{'id': 'a', 'name': 'A', 'color': '#ff0000'}])
    qtbot.addWidget(edit)
    edited = []
    edit.edited.connect(edited.append)

    # WHEN: It is shown in the text box
    edit.set_value(runs)

    # THEN: It is the same, and does not count as a change
    assert edit.runs() == runs and not edited


def test_type_in_text(qtbot):
    # GIVEN: A text box
    edit = RichTextEdit(lambda: [])
    qtbot.addWidget(edit)
    edit.set_value([{'text': 'By: '}])
    edit.moveCursor(QtGui.QTextCursor.MoveOperation.End)
    edit.insert_data('title')

    # WHEN: Data is inserted, and text is typed and given a look
    # (qtbot.keyClicks() crashes on letters with an accent)
    for letter in '!é':
        QtWidgets.QApplication.sendEvent(edit, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, 0,
                                                               QtCore.Qt.KeyboardModifier.NoModifier, letter))

    # THEN: The text of the design has all of it
    assert edit.runs() == [{'text': 'By: '}, {'data': 'title'}, {'text': '!é'}]
    edit.selectAll()
    qtbot.keyClick(edit, QtCore.Qt.Key.Key_B, QtCore.Qt.KeyboardModifier.ControlModifier)
    edit.set_color('#00ff00')
    assert all(run['bold'] and run['color'] == '#00ff00' for run in edit.runs()) and edit.runs()[1]['data'] == 'title'
    edit.set_color(None)
    assert not any('color' in run for run in edit.runs())
    edit.moveCursor(QtGui.QTextCursor.MoveOperation.End)
    for _ in range(3):
        qtbot.keyClick(edit, QtCore.Qt.Key.Key_Backspace)
    assert edit.toPlainText() == 'By: ', 'a piece of data is deleted in one go'


# ---- The code editor -------------------------------------------------------------------------------------------------

@pytest.fixture
def code(store, hand_made, qtbot, told, answer):
    dialog = CodeDialog(None, store, hand_made)
    qtbot.addWidget(dialog)
    show_hidden(dialog)
    yield dialog
    answer.answer = Buttons.Discard
    dialog.close()


def test_edit_code(code, store, hand_made, told):
    # GIVEN: The code of a stage made by hand
    # WHEN: It is changed and saved
    # THEN: The preview changes first, the file after saving, and the old file is kept
    assert [code.tabs.tabText(index) for index in range(code.tabs.count())] == ['stage.html', 'code.js', 'look.css']
    style = code.files[2]
    before = style.path.read_bytes()
    style.edit.appendPlainText('#text { color: rgb(1, 2, 3); }')
    color = "getComputedStyle(document.getElementById('text') || document.body).color"
    assert until(lambda: js(code.preview.page, color) == 'rgb(1, 2, 3)')
    assert style.path.read_bytes() == before, 'the screens must not change before it is saved'
    assert code.save() and told == ['by-hand'] and not code.is_changed()
    assert style.path.read_bytes() == before + b'\r\n#text { color: rgb(1, 2, 3); }'
    backups = list((store.folder / '_stage-designer' / 'backups' / 'by-hand').glob('*/look.css'))
    assert [path.read_bytes() for path in backups] == [before]
    assert [stage.slug for stage in store.get_stages()] == ['by-hand']


def test_errors_in_code(code):
    # GIVEN: JavaScript with a mistake
    script = code.files[1]
    script.edit.moveCursor(QtGui.QTextCursor.MoveOperation.Start)

    # WHEN: The preview runs it
    script.edit.insertPlainText('\n\nnothing.here();\n')

    # THEN: The mistake is listed, with its line
    assert until(lambda: code.messages.count())
    item = code.messages.item(0)
    assert item.text().startswith('code.js:3') and 'nothing' in item.text() and not item.icon().isNull()
    code._on_message_opened(item)
    assert code.tabs.currentIndex() == 1 and script.edit.textCursor().blockNumber() == 2


def test_files_changed_by_another_program(code, answer):
    # GIVEN: A file that another program changed too
    style = code.files[2]
    style.edit.appendPlainText('x')
    style.path.write_bytes(b'other')

    # WHEN: The user saves
    answer.answer = Buttons.No

    # THEN: It is only replaced when the user agrees
    assert not code.save() and style.path.read_bytes() == b'other'
    answer.answer = Buttons.Yes
    assert code.save() and style.path.read_bytes().endswith(b'x')


def test_code_of_a_designed_stage(store, qtbot, told):
    # GIVEN: A stage from the canvas
    stage = store.create('Band', now_and_next())
    dialog = CodeDialog(None, store, stage)
    qtbot.addWidget(dialog)
    show_hidden(dialog)
    dialog.files[0].edit.insertPlainText('.sd-block[data-type="clock"] { display: none; }')

    # WHEN: It gets own CSS and JavaScript
    dialog.files[1].edit.insertPlainText('document.title = "Mine";')

    # THEN: The preview shows them, and saving the design keeps them
    assert until(lambda: js(dialog.preview.page, 'document.title') == 'Mine')
    clock = "getComputedStyle(document.querySelector('[data-type=clock]')).display"
    assert js(dialog.preview.page, clock) == 'none'
    assert dialog.save()
    dialog.close()
    store.save('band', stage.read_design())
    assert (stage.folder / 'custom.js').read_text() == 'document.title = "Mine";'


@pytest.fixture
def design_code(store, qtbot, told, answer, monkeypatch):
    errors = []
    monkeypatch.setattr(codedialog, 'critical_error_message_box', lambda **options: errors.append(options['message']))
    dialog = CodeDialog(None, store, store.create('Band', now_and_next()))
    dialog.errors = errors
    qtbot.addWidget(dialog)
    show_hidden(dialog)
    yield dialog
    answer.answer = Buttons.Discard
    dialog.close()


def change_design(dialog, change):
    design = json.loads(dialog.design_file.edit.toPlainText())
    change(design)
    dialog.design_file.edit.selectAll()
    dialog.design_file.edit.insertPlainText(json.dumps(design))


def test_files_of_a_designed_stage(design_code):
    # GIVEN: A stage from the canvas
    # WHEN: Its code is opened
    # THEN: The files that are made from the design can only be read
    assert [(file.name, file.edit.isReadOnly()) for file in design_code.files] == [
        ('custom.css', False), ('custom.js', False), ('design.json', False), ('stage.html', True), ('stage.css', True),
        ('stage.js', True)]
    assert not design_code.is_changed()


def test_edit_the_design_as_code(design_code, store, told):
    # GIVEN: The design of a stage
    def change(design):
        design['landscape']['blocks'][0]['runs'] = [{'text': 'From code'}]
        design['landscape']['blocks'][1]['text']['size'] = 99999
        design['unknown'] = 1

    # WHEN: It is changed as code, with something impossible in it
    change_design(design_code, change)

    # THEN: That is pointed out, and the rest is shown and saved
    assert until(lambda: 'From code' in (js(design_code.preview.page, '(document.body || {}).innerText') or ''))
    assert design_code.messages.count() == 1 and 'left out' in design_code.messages.item(0).text()
    assert store.get('band').read_design()['landscape']['blocks'][0]['runs'] != [{'text': 'From code'}]
    assert design_code.save() and told == ['band']
    saved = store.get('band').read_design()
    assert saved['landscape']['blocks'][0]['runs'] == [{'text': 'From code'}]
    text = design_code.design_file.edit.toPlainText()
    assert json.loads(text) == saved and 'unknown' not in text and text.count('\n') > 100
    assert 'From code' in design_code.files[3].edit.toPlainText(), 'the page must be shown as it was made'
    assert not design_code.is_changed()


def test_a_mistake_in_the_design(design_code, store, told):
    # GIVEN: A design with a mistake, and other changes
    before = store.get('band').page.read_bytes()
    edit = design_code.design_file.edit
    edit.go_to_line(3)
    edit.insertPlainText('oops')

    # WHEN: The user saves
    design_code.files[0].edit.insertPlainText('.x {}')

    # THEN: The mistake is shown with its line, and nothing is saved
    assert until(lambda: design_code.messages.count())
    assert design_code.messages.item(0).text().startswith('design.json:3')
    edit.go_to_line(1)
    assert not design_code.save() and len(design_code.errors) == 1 and not told
    assert edit.textCursor().blockNumber() == 2 and design_code.tabs.currentWidget() is edit
    assert store.get('band').page.read_bytes() == before
    assert not (store.get('band').folder / 'custom.css').read_text(), 'nothing is saved'
    change_name = json.dumps(dict(now_and_next(), name=' '))
    edit.selectAll()
    edit.insertPlainText(change_name)
    assert not design_code.save()


def test_repair_a_damaged_design(store, qtbot, told):
    # GIVEN: A stage with a damaged design
    stage = store.create('Band', now_and_next())
    text = json.dumps(stage.read_design())
    (stage.folder / 'design.json').write_text(text[:-1])
    dialog = CodeDialog(None, store, store.get('band'))
    qtbot.addWidget(dialog)
    dialog.design_file.edit.moveCursor(QtGui.QTextCursor.MoveOperation.End)

    # WHEN: It is repaired as code
    dialog.design_file.edit.insertPlainText('}')

    # THEN: The stage can be read again
    assert dialog.save()
    assert store.get('band').read_design()['name'] == 'Band'
    dialog.close()


def test_selector_of_a_block(editor):
    # GIVEN: A selected block
    clock = named(editor, 'Clock')
    editor.select(clock['id'])
    editor.block_panel.selector_copied.emit()

    # WHEN: Its CSS selector is copied
    selector = QtWidgets.QApplication.clipboard().text()

    # THEN: It finds that block
    assert selector == '#block-' + clock['id']
    found = "document.querySelectorAll(" + json.dumps(selector) + ").length"
    assert until(lambda: js(editor.canvas.view.page(), found) == 1)


def test_convert_to_code(manager, monkeypatch):
    # GIVEN: A stage from the canvas
    monkeypatch.setattr(QtWidgets.QDialog, 'show', show_hidden_once(QtWidgets.QDialog.show))
    select(manager, 'band')

    # WHEN: It is converted to code
    manager.on_convert()

    # THEN: The copy can be changed in every file
    assert manager.stage.slug == 'band-code' and not manager.toolbar.actions['convert'].isEnabled()
    dialog = manager.editors['band-code']
    assert not any(file.edit.isReadOnly() for file in dialog.files)
    assert until(lambda: 'Amazing Grace' in (js(dialog.preview.page, 'document.body.innerText') or ''))
    design = next(file for file in dialog.files if file.name == 'design.js')
    design.edit.setPlainText(design.edit.toPlainText().replace('"data": "title"', '"text": "Mine"'))
    assert until(lambda: 'Mine' in (js(dialog.preview.page, 'document.body.innerText') or ''))


def test_typing_code(qtbot):
    # GIVEN: An empty code editor
    edit = CodeEdit('', '.css')
    qtbot.addWidget(edit)
    qtbot.keyClicks(edit, 'a {')
    qtbot.keyClick(edit, QtCore.Qt.Key.Key_Return)
    qtbot.keyClicks(edit, 'b: c;')
    qtbot.keyClick(edit, QtCore.Qt.Key.Key_Return)

    # WHEN: Code is typed, and indented
    qtbot.keyClicks(edit, '}')

    # THEN: The lines are indented as in other editors
    assert edit.toPlainText() == 'a {\n    b: c;\n}'
    edit.selectAll()
    qtbot.keyClick(edit, QtCore.Qt.Key.Key_Tab)
    assert edit.toPlainText() == '    a {\n        b: c;\n    }'
    qtbot.keyClick(edit, QtCore.Qt.Key.Key_Backtab)
    qtbot.keyClick(edit, QtCore.Qt.Key.Key_Backtab)
    assert edit.toPlainText() == 'a {\nb: c;\n}'


@pytest.mark.parametrize('suffix, text, expected', [
    ('.css', '/* a\nb */ .c { color: #fff; }', ['comment', 'comment', 'function', 'name', 'number']),
    ('.js', 'const a = `x\ny`; // no', ['keyword', 'string', 'string', 'comment']),
    ('.html', '<p class="a">if</p><script>if (1) {}</script><b>', None),
    ('.html', '<script>\nvar a = "</script>";\n<!-- x\n-->\n<style>\na{b:c;}\n</style>\n<', None),
    ('.txt', 'const', []),
])
def test_colours_of_code(qtbot, suffix, text, expected):
    # GIVEN: Code in one of the languages
    edit = CodeEdit(text, suffix)
    qtbot.addWidget(edit)
    edit.highlighter.rehighlight()
    names = {value.foreground().color().name(): name for name, value in edit.highlighter.formats.items()}
    found = []
    block = edit.document().begin()

    # WHEN: It is coloured
    while block.isValid():
        found += [(names[part.format.foreground().color().name()], block.text()[part.start:part.start + part.length])
                  for part in block.layout().formats()]
        block = block.next()

    # THEN: Each part has the colour of what it is
    if expected is not None:
        assert [name for name, _ in found] == expected
    elif text.startswith('<p'):
        # (Parts with the same colour are one)
        assert [part for part in found if 'if' in part[1]] == [('keyword', '</p><script>if')]
        assert ('keyword', '</script><b>') in found


# ---- The list of stages ----------------------------------------------------------------------------------------------

@pytest.fixture
def manager(store, hand_made, qtbot, told, answer):
    store.create('Band', now_and_next())
    store.create('Stream', lower_third())
    dialog = ManagerDialog(None, store)
    qtbot.addWidget(dialog)
    show_hidden(dialog)
    yield dialog
    answer.answer = Buttons.Discard
    dialog.close_editors()
    dialog.close()


def select(manager, slug):
    row = [manager.list.item(row).data(managerdialog.SLUG_ROLE) for row in range(manager.list.count())].index(slug)
    manager.list.setCurrentRow(row)


def test_the_list(manager, settings):
    # GIVEN: Two designed stages and one made by hand
    # WHEN: They are listed and selected
    # THEN: The preview has a sample that the stage shows something for
    assert [manager.list.item(row).text() for row in range(3)] == ['Band', 'Stream', 'by-hand\nMade by hand']
    assert until(lambda: 'Amazing Grace' in (js(manager.preview.page, 'document.body.innerText') or ''))
    assert manager.address_box.currentText().endswith(':4316/stage/band/')
    assert not manager.qr_label.pixmap().isNull()
    select(manager, 'by-hand')
    actions = manager.toolbar.actions
    assert not actions['edit'].isEnabled() and not actions['delete'].isEnabled() and actions['code'].isEnabled()
    assert until(lambda: not manager.photographer._waiting and manager.photographer._current is None, 15)
    assert [manager.pictures[slug][1] for slug in ('band', 'stream', 'by-hand')] == [SONG, SONG, BIBLE]
    assert manager.sample_box.currentData() == BIBLE, 'the sample must be one that it shows'
    assert until(lambda: '23:1' in (js(manager.preview.page, 'document.body.innerText') or ''))


def test_the_preview_follows_the_files(manager, hand_made):
    # GIVEN: A stage that is shown
    select(manager, 'by-hand')
    until(lambda: False, .3)

    # WHEN: Another program changes its files
    (hand_made.folder / 'look.css').write_text('body { color: rgb(9, 9, 9); }')

    # THEN: The preview shows that
    assert until(lambda: js(manager.preview.page, 'getComputedStyle(document.body).color') == 'rgb(9, 9, 9)')


def test_editors_are_opened_once(manager, monkeypatch):
    # GIVEN: A stage that is being edited
    monkeypatch.setattr(QtWidgets.QDialog, 'show', show_hidden_once(QtWidgets.QDialog.show))
    select(manager, 'band')
    manager.on_edit()
    first = manager.editors['band']

    # WHEN: It is opened again, and OpenLP closes
    manager.on_code()

    # THEN: There is one editor, which closes too
    assert list(manager.editors.values()) == [first]
    guard = CloseGuard(manager.close_editors)
    event = QtGui.QCloseEvent()
    assert not guard.eventFilter(manager, event) and not manager.editors


def show_hidden_once(show):
    def show_dialog(dialog):
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        show(dialog)
    return show_dialog


def test_openlp_stays_open_when_the_user_cancels(manager, monkeypatch, answer):
    # GIVEN: An editor with changes
    monkeypatch.setattr(QtWidgets.QDialog, 'show', show_hidden_once(QtWidgets.QDialog.show))
    select(manager, 'band')
    manager.on_edit()
    manager.editors['band'].duplicate()
    manager.editors['band'].select(manager.editors['band'].blocks[0]['id'])
    manager.editors['band'].duplicate()
    answer.answer = Buttons.Cancel

    # WHEN: OpenLP closes, and the user cancels
    event = QtGui.QCloseEvent()

    # THEN: OpenLP stays open
    assert CloseGuard(manager.close_editors).eventFilter(manager, event) and not event.isAccepted()


def test_new_duplicate_delete(manager, store, monkeypatch):
    # GIVEN: The list of stages
    monkeypatch.setattr(QtWidgets.QDialog, 'show', show_hidden_once(QtWidgets.QDialog.show))

    def accept(dialog):
        dialog.name_edit.setText('Speaker')
        dialog.list.setCurrentRow(3)
        dialog.done(QtWidgets.QDialog.DialogCode.Accepted)
        return QtWidgets.QDialog.DialogCode.Accepted
    monkeypatch.setattr(NewStageDialog, 'exec', accept)

    # WHEN: A stage is made, copied and deleted
    manager.on_new()

    # THEN: The list follows, and one made by hand is never deleted
    assert manager.stage.slug == 'speaker' and 'speaker' in manager.editors
    assert [block['type'] for block in manager.stage.read_design()['landscape']['blocks']][1] == 'timer'
    manager.close_editors()
    manager.on_duplicate()
    assert manager.stage.slug == 'speaker-copy'
    manager.on_delete()
    assert 'speaker-copy' not in manager.stages and 'speaker' in manager.stages
    select(manager, 'by-hand')
    manager.on_delete()
    assert 'by-hand' in manager.stages


def test_pictures_of_the_layouts(qtbot):
    # GIVEN: The window for a new stage
    dialog = NewStageDialog(None)
    qtbot.addWidget(dialog)
    taken = []

    # WHEN: It is open for a moment
    dialog.photographer.taken.connect(lambda index, pixmap, sample: taken.append((index, pixmap.toImage())))

    # THEN: Each layout has a picture
    assert until(lambda: len(taken) == 6, 20)
    assert not dialog.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).isEnabled()
    colors = {index: len({image.pixel(x, y) for x in range(0, image.width(), 3) for y in range(0, image.height(), 3)})
              for index, image in taken}
    assert all(colors[index] > 5 for index in range(5)) and colors[5] <= 2, colors
    dialog.reject()


def test_live_preview(manager, monkeypatch):
    # GIVEN: A song that is live
    item = types.SimpleNamespace(unique_identifier='1', to_dict=lambda: {
        'name': 'songs', 'title': 'Live song', 'footer': [], 'notes': '', 'slides': [
            {'tag': 'V1', 'text': 'One', 'chords': 'One', 'selected': False},
            {'tag': 'V2', 'text': 'Two', 'chords': 'Two', 'selected': False}]})
    button = types.SimpleNamespace(isChecked=lambda: False)
    live = types.SimpleNamespace(service_item=item, selected_row=1, blank_screen=button, theme_screen=button,
                                 desktop_screen=button)
    Registry().register('live_controller', live)
    Registry().register('service_manager', types.SimpleNamespace(service_items=[]))
    select(manager, 'band')
    manager.sample_box.setCurrentIndex(manager.sample_box.findData(LIVE))

    # WHEN: The preview shows what is live
    manager.on_live_changed()

    # THEN: It shows the current slide
    assert until(lambda: 'Two' in (js(manager.preview.page, 'document.body.innerText') or ''))


# ---- The timer, and the plugin itself --------------------------------------------------------------------------------

def test_stage_control(store, qtbot, monkeypatch):
    # GIVEN: The window for the message and the timer
    sent = []
    monkeypatch.setattr('stagedesigner.lib.control.websocket_send_message', sent.append)
    control = StageControl(store)
    dialog = ControlDialog(None, control)
    qtbot.addWidget(dialog)
    dialog.message_edit.setPlainText('Slower')

    # WHEN: Its buttons are used
    dialog.show_button.click()

    # THEN: The screens are told
    assert sent[-1].value['message'] == 'Slower' and dialog.hide_button.isEnabled()
    dialog.hide_button.click()
    assert sent[-1].value['message'] == ''
    dialog.start_button.click()
    assert control.running and control.duration == 300, 'the time in the boxes is used'
    assert dialog.time_label.text() == '5:00' and dialog.start_button.text() == 'Pause'
    dialog.more_button.click()
    assert control.duration == 360
    dialog.start_button.click()
    assert not control.running
    dialog.mode_box.setCurrentIndex(1)
    dialog.mode_box.activated.emit(1)
    assert dialog.time_label.text() == '0:00' and not dialog.minutes_spin.isEnabled()


@pytest.mark.parametrize('version, supported', [('3.1.7', True), ('3.1.8.dev2', True), ('3.1.6', False),
                                                ('3.2.0', False), ('', False)])
def test_versions(version, supported):
    # GIVEN: A version of OpenLP
    # WHEN: The plugin looks whether it can work with it
    # THEN: Only 3.1.7 and later 3.1.x are supported
    assert is_supported(version) is supported


def test_plugin(state, qtbot, settings, monkeypatch, store):
    # GIVEN: OpenLP with this plugin
    class Signals(QtCore.QObject):
        slidecontroller_changed = QtCore.pyqtSignal()
        servicemanager_changed = QtCore.pyqtSignal()
    signals = Signals()
    window = QtWidgets.QMainWindow()
    qtbot.addWidget(window)
    for name in ('live_controller', 'service_manager'):
        Registry().register(name, signals)
    Registry().register('main_window', window)
    plugin = StageDesignerPlugin()

    # WHEN: It is started, its menu is used, and it is turned off
    plugin.store = store

    # THEN: Its windows open, and are closed again with it
    assert plugin.status == PluginStatus.Active and State().is_module_active('stage_designer')
    menu = QtWidgets.QMenu()
    plugin.add_tools_menu_item(menu)
    plugin.initialise()
    assert [action.isVisible() for action in menu.actions()] == [True, True]
    monkeypatch.setattr(QtWidgets.QDialog, 'show', show_hidden_once(QtWidgets.QDialog.show))
    for action in menu.actions():
        action.trigger()
    assert plugin.manager_dialog.isVisible() and plugin.control_dialog.isVisible()
    signals.slidecontroller_changed.emit()
    plugin.finalise()
    assert not plugin.manager_dialog.isVisible() and not any(action.isVisible() for action in menu.actions())
