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
Tests of the plugin's windows, with a real canvas that OpenLP's own display page draws.
"""
import types
from pathlib import Path

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from web import js, mouse, press_key, show_hidden, until

from openlp.core.common.registry import Registry
from openlp.core.lib.plugin import PluginStatus
from openlp.core.lib.theme import Theme
from openlp.core.state import State
from openlp.core.ui.themeform import ThemeForm
from themedesigner.lib import panel as panels
from themedesigner.lib import themes
from themedesigner.lib.common.library import IMAGE, VIDEO, LibraryFile
from themedesigner.lib.common.samples import LONG_BIBLE
from themedesigner.lib.editordialog import NewThemeDialog, ThemeEditor
from themedesigner.lib.panel import LibraryDialog
from themedesigner.lib.session import CANVAS, MODE_SETTING, WIZARD, Session, WizardGuest
from themedesigner.lib.themes import BACKGROUND, FOOTER, MAIN, TRANSITION
from themedesigner.themedesignerplugin import ThemeDesignerPlugin

Buttons = QtWidgets.QMessageBox.StandardButton
STYLE = "canvas.page().getComputedStyle(canvas.page().document.querySelector('{}')).{}"
SLIDE = '.slides > section'


@pytest.fixture
def answer(monkeypatch):
    """What the user answers to questions, and the questions."""
    asked = types.SimpleNamespace(answer=Buttons.Discard, questions=[])

    def question(parent, title, text, *_):
        asked.questions.append(text)
        return asked.answer
    monkeypatch.setattr(QtWidgets.QMessageBox, 'question', question)
    return asked


@pytest.fixture
def open_editor(manager, qtbot, errors, answer):
    """Opens the editor for a theme, and waits until it shows that."""
    editors = []

    def open_it(name, **settings):
        design = themes.to_design(manager.get_theme_data(name))
        design.update(settings)
        editor = ThemeEditor(None, Session(design, name))
        qtbot.addWidget(editor)
        editor.resize(1280, 760)
        show_hidden(editor)
        assert until(lambda: editor.fit_label.text())
        editors.append(editor)
        return editor
    yield open_it
    answer.answer = Buttons.Discard
    for editor in editors:
        editor.close()


@pytest.fixture
def editor(open_editor):
    return open_editor('Sunset')


def close(editor):
    """Close the window, and end what was edited."""
    editor.accept()
    editor.session.close()


def style(editor, selector, name):
    return js(editor.canvas.view.page(), STYLE.format(selector, name))


def shows(editor, selector, name, value):
    return until(lambda: style(editor, selector, name) == value, 4) or style(editor, selector, name)


def place(editor, area, right=.5, down=.5):
    """A place in an area, in the web view."""
    state = js(editor.canvas.view.page(), 'canvas.state()')
    x, y, width, height = themes.get_place(editor.design, area)
    return state['left'] + (x + width * right) * state['scale'], state['top'] + (y + height * down) * state['scale']


def drag(editor, start, dx, dy, modifiers=QtCore.Qt.KeyboardModifier.AltModifier):
    """Drag by a number of pixels of the screen that the theme is for."""
    view, scale = editor.canvas.view, js(editor.canvas.view.page(), 'canvas.state()')['scale']
    mouse(view, 'press', *start)
    for part in (.4, 1):
        mouse(view, 'move', start[0] + dx * scale * part, start[1] + dy * scale * part, modifiers)
        until(lambda: False, .05)
    mouse(view, 'release', start[0] + dx * scale, start[1] + dy * scale, modifiers)
    until(lambda: False, .15)


def field(editor, name):
    return next(panel.fields[name][0] for panel in editor.part_panels.values() if name in panel.fields)


# ---- The canvas ------------------------------------------------------------------------------------------------------

def test_canvas_shows_the_theme(editor):
    # GIVEN: The editor with a theme that has an image
    # WHEN: The canvas has loaded
    # THEN: OpenLP's display page shows the text, the footer and the image of the theme
    page = editor.canvas.view.page()
    assert 'Amazing grace' in js(page, "canvas.page().document.querySelector('.slides').innerText")
    assert 'John Newton' in js(page, "canvas.page().document.querySelector('.footer-item.active').innerText")
    assert style(editor, SLIDE, 'fontFamily') == 'Georgia'
    assert 'sunset.png' in shows(editor, '.slide-background', 'backgroundImage', None)
    # (The frame is as large as the screen, so sizes are the real ones)
    assert js(page, 'canvas.page().innerWidth') == 1920 and style(editor, SLIDE, 'width') == '1900px'


def test_changes_are_shown_at_once(editor):
    # GIVEN: The editor
    # WHEN: Settings of the text and the footer are changed
    field(editor, 'font_main_size').spin.setValue(30)
    field(editor, 'font_main_color')._choose('#ff0000')
    field(editor, 'font_main_line_adjustment').spin.setValue(150)
    field(editor, 'font_footer_italics').click()

    # THEN: The canvas has them
    assert shows(editor, SLIDE, 'fontSize', '40px') is True
    assert shows(editor, SLIDE, 'color', 'rgb(255, 0, 0)') is True
    assert editor.design['font_main_line_adjustment'] == 50 and shows(editor, SLIDE, 'lineHeight', '60px') is True
    assert shows(editor, '.footer', 'fontStyle', 'italic') is True


def test_a_theme_that_the_wizard_saved(open_editor):
    # GIVEN: A theme with what OpenLP's own wizard makes of the numbers: letter spacing has decimals, places can too
    settings = {'font_main_letter_adjustment': 1.5, 'font_footer_letter_adjustment': 0.0, 'font_main_height': 691.2,
                'font_footer_height': 76.8, 'font_footer_y': 691.2, 'font_footer_size': 0}

    # WHEN: It is opened
    editor = open_editor('Sunset', **settings)

    # THEN: It is shown as it is, and nothing is changed
    assert field(editor, 'font_main_letter_adjustment').spin.value() == 1.5
    assert shows(editor, SLIDE, 'letterSpacing', '1.5px') is True
    assert {name: editor.design[name] for name in settings} == settings
    assert not editor.is_changed()


def test_letter_spacing_has_decimals(editor):
    # GIVEN: The field for letter spacing
    letters = field(editor, 'font_main_letter_adjustment')

    # WHEN: A number with decimals is typed
    letters.spin.setValue(2.75)

    # THEN: The slider next to it does not round it
    assert editor.design['font_main_letter_adjustment'] == letters.spin.value() == 2.75
    assert letters.slider.value() == 3

    # WHEN: The slider is moved
    letters.slider.setValue(5)

    # THEN: The number follows
    assert editor.design['font_main_letter_adjustment'] == letters.spin.value() == 5


def test_drag_an_area(editor):
    # GIVEN: An area with room around it
    editor.edit(themes.make_place(MAIN, 200, 100, 1000, 500))
    # (Changes of the same thing right after each other are undone together)
    until(lambda: False, 1.1)

    # WHEN: It is dragged
    drag(editor, place(editor, MAIN), 120, 60)

    # THEN: The design, the numbers and the canvas have the new place, and it is one change to undo
    x, y, width, height = themes.get_place(editor.design, MAIN)
    assert abs(x - 320) <= 3 and abs(y - 160) <= 3 and (width, height) == (1000, 500)
    assert editor.design['font_main_override'] is True
    assert editor.area_panels[MAIN].place_fields[0].spin.value() == x
    assert shows(editor, SLIDE, 'left', f'{x}px') is True
    editor.undo()
    assert themes.get_place(editor.design, MAIN) == (200, 100, 1000, 500)


def test_resize_the_footer_and_keys(editor):
    # GIVEN: The footer, selected with a click
    editor.edit({**themes.make_place(MAIN, 200, 100, 1000, 500), **themes.make_place(FOOTER, 200, 800, 1000, 200)})
    until(lambda: False, .2)
    for kind in ('press', 'release'):
        mouse(editor.canvas.view, kind, *place(editor, FOOTER))
    assert until(lambda: editor.part == FOOTER)

    # WHEN: Its corner is dragged, and it is moved with a key
    drag(editor, place(editor, FOOTER, 1, 1), -300, -60)
    press_key(editor.canvas.view, QtCore.Qt.Key.Key_Left)

    # THEN: It is smaller, and a bit to the left
    assert until(lambda: editor.design['font_footer_x'] == 198)
    assert abs(editor.design['font_footer_width'] - 700) <= 4 and abs(editor.design['font_footer_height'] - 140) <= 4


def test_an_area_stays_on_the_screen(editor):
    # GIVEN: An area
    editor.edit(themes.make_place(MAIN, 200, 100, 1000, 500))
    until(lambda: False, .2)

    # WHEN: It is dragged off the screen
    drag(editor, place(editor, MAIN), -500, 0)

    # THEN: It is at the edge, also on the canvas
    assert editor.design['font_main_x'] == 0
    assert shows(editor, SLIDE, 'left', '0px') is True


def test_long_text_is_reported(editor):
    # GIVEN: A theme in which the sample fits
    assert until(lambda: 'fits on one slide' in editor.fit_label.text())

    # WHEN: The text is made much too large, and another sample is chosen
    editor.edit({'font_main_size': 300})
    assert until(lambda: 'too long' in editor.fit_label.text())
    editor.edit({'font_main_size': 40})
    editor.sample_box.setCurrentIndex(editor.sample_box.findData(LONG_BIBLE))
    editor._show_sample()

    # THEN: That is told each time, with the number of lines that fit
    assert until(lambda: 'fits on one slide' in editor.fit_label.text())
    assert 'Lines that fit: 18' in editor.fit_label.text()
    assert 'valley' in js(editor.canvas.view.page(), "canvas.page().document.querySelector('.slides').innerText")


def test_transition_is_played(editor):
    # GIVEN: A theme with a transition
    editor.select(TRANSITION)
    field(editor, 'display_slide_transition').edited.emit(True)
    field(editor, 'display_slide_transition_type').edited.emit(1)
    page = editor.canvas.view.page()
    slide = "[].findIndex.call(canvas.page().document.querySelectorAll('.slides > section > section'), " \
            "function (e) { return e.classList.contains('present') })"

    # WHEN: It is played
    editor.canvas.play()

    # THEN: The next slide comes with it, and then the first one again
    assert until(lambda: js(page, slide) == 1)
    transition = f"canvas.page().document.querySelector('{SLIDE} > section').dataset.transition"
    assert js(page, transition) == 'slide-horizontal'
    assert until(lambda: js(page, slide) == 0)


# ---- The background --------------------------------------------------------------------------------------------------

def test_types_of_background(editor):
    # GIVEN: The settings of the background
    editor.select(BACKGROUND)
    panel = editor.background_panel

    # WHEN: Another type is chosen, and its colours are swapped
    panel.kind_buttons['gradient'].click()
    editor.edit({'background_start_color': '#ff0000', 'background_end_color': '#0000ff'})
    panel._swap_colors()

    # THEN: The canvas and the panel show it
    assert until(lambda: 'rgb(0, 0, 255), rgb(255, 0, 0)' in style(editor, '.slide-background', 'backgroundImage'))
    assert not panel.pages['gradient'].isHidden() and panel.pages['image'].isHidden()

    # WHEN: The user goes back to the image
    panel.kind_buttons['image'].click()

    # THEN: It is the same image as before
    assert editor.design['background_filename'].name == 'sunset.png'
    assert until(lambda: 'sunset.png' in style(editor, '.slide-background', 'backgroundImage'))


def test_choose_a_file(editor, picture, monkeypatch):
    # GIVEN: A picture on the computer
    monkeypatch.setattr(QtWidgets.QFileDialog, 'getOpenFileName', lambda *_: (str(picture), ''))

    # WHEN: The user chooses it
    editor.background_panel.choose_file(IMAGE)

    # THEN: It is on the canvas and marked in the list
    assert editor.design['background_filename'] == picture
    assert editor.background_panel.file_lists[IMAGE].currentItem().text() == 'sea'
    assert until(lambda: 'sea.png' in style(editor, '.slide-background', 'backgroundImage'))


def test_choose_from_the_library(editor, picture, monkeypatch, qtbot):
    # GIVEN: OpenLP's library with a picture
    monkeypatch.setattr(panels, 'list_library', lambda kind, suffixes: [LibraryFile(picture, picture)])
    dialog = LibraryDialog(editor, IMAGE)
    qtbot.addWidget(dialog)
    ok = dialog.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
    assert not ok.isEnabled()

    # WHEN: The user chooses it
    dialog.files.setCurrentRow(0)

    # THEN: That is the file
    assert ok.isEnabled() and dialog.path == picture


def test_a_video_shows_its_colour(editor, tmp_path):
    # GIVEN: A video, which the canvas cannot play
    video = tmp_path / 'waves.mp4'
    video.write_bytes(b'video')

    # WHEN: It is chosen, with a colour for before it plays
    editor.background_panel.choose(VIDEO, video)
    editor.background_panel.border_fields[VIDEO]._choose('#123456')

    # THEN: The canvas has the colour, and saving copies the video
    assert shows(editor, '.slide-background', 'backgroundColor', 'rgb(18, 52, 86)') is True
    assert editor.save()
    theme = Registry().get('theme_manager').get_theme_data('Sunset')
    assert theme.background_type == 'video' and theme.background_filename.read_bytes() == b'video'


# ---- The toolbar and settings ----------------------------------------------------------------------------------------

def test_layouts_and_looks(editor):
    # GIVEN: The editor
    # WHEN: A layout is chosen, and the look of another theme
    editor.toolbar.actions['layout_third'].trigger()
    editor._fill_look_menu()
    assert [action.text() for action in editor.look_menu.actions()] == ['Plain']
    editor.look_menu.actions()[0].trigger()

    # THEN: The theme has both, and keeps its name
    assert editor.design['font_main_y'] == 702 and editor.design['background_type'] == 'solid'
    assert editor.design['theme_name'] == 'Sunset'


def test_default_place(editor):
    # GIVEN: An area with a place of its own
    editor.edit(themes.make_place(MAIN, 200, 100, 1000, 500))
    panel = editor.area_panels[MAIN]

    # WHEN: It is centred, made as wide as the screen, and left to OpenLP
    panel._center(0, 1920)
    assert editor.design['font_main_x'] == 460
    panel.place_edited.emit(0, None, 1920, None)
    assert themes.get_place(editor.design, MAIN) == (0, 100, 1920, 500)
    panel.default_place.click()

    # THEN: It has OpenLP's place, and the numbers show that
    assert editor.design['font_main_override'] is False
    assert [field.spin.value() for field in panel.place_fields] == [10, 0, 1900, 972]


def test_undo_and_redo(editor):
    # GIVEN: Two changes, and one without a change
    before = dict(editor.design)
    editor.edit({'font_main_bold': True})
    editor.edit({'font_main_bold': True})
    editor.edit({'font_main_italics': True})

    # WHEN: They are taken back, and done again
    editor.undo()
    editor.undo()

    # THEN: The theme is as it was, and as it became
    assert editor.design == before and not editor.is_changed() and not editor.history.can_undo()
    assert not field(editor, 'font_main_bold').isChecked()
    editor.redo()
    editor.redo()
    assert editor.design['font_main_italics'] and editor.is_changed()


def test_opening_changes_nothing(open_editor):
    # GIVEN: A theme with values that the fields cannot show
    # WHEN: It is opened, and each part is looked at
    editor = open_editor('Sunset', font_main_outline_size=300, font_main_name='No Such Font', font_main_x=10.5)
    before = dict(editor.design)
    for part in editor.part_panels:
        editor.select(part)

    # THEN: Nothing is changed
    assert editor.design == before and not editor.is_changed() and not editor.history.can_undo()


# ---- Saving ----------------------------------------------------------------------------------------------------------

def test_save(editor, manager, picture):
    # GIVEN: A theme with another font size and picture
    editor.edit({'font_main_size': 71})
    editor.background_panel.choose(IMAGE, picture)

    # WHEN: It is saved, and the window is closed
    assert editor.is_changed() and editor.save() and not editor.is_changed()
    old = manager.theme_path / 'Sunset' / 'sunset.png'
    assert old.is_file()
    close(editor)

    # THEN: OpenLP has the theme and a picture of it, and the old background is removed
    theme = manager.get_theme_data('Sunset')
    assert theme.font_main_size == 71 and theme.background_filename.name == 'sea.png'
    assert theme.background_filename.is_file() and not old.exists()
    assert manager.pictured == ['Sunset']


def test_undo_after_saving_another_background(editor, manager, picture):
    # GIVEN: A theme that was saved with another picture
    editor.background_panel.choose(IMAGE, picture)
    assert editor.save()

    # WHEN: That is undone, and saved
    editor.undo()
    assert editor.save()
    close(editor)

    # THEN: The theme has its first picture again, and only that
    folder = manager.theme_path / 'Sunset'
    assert manager.get_theme_data('Sunset').background_filename == folder / 'sunset.png'
    assert sorted(path.name for path in folder.iterdir()) == ['Sunset.json', 'sunset.png']


def test_rename(editor, manager, state, picture):
    # GIVEN: A theme that gets another name and picture
    editor._on_name('Evening ')
    editor.background_panel.choose(IMAGE, picture)

    # WHEN: It is saved, and the picture is undone and saved again
    assert editor.save()
    assert manager.get_theme_names() == ['Evening', 'Plain'] and not (manager.theme_path / 'Sunset').exists()
    editor.undo()
    assert editor.design['background_filename'] == manager.theme_path / 'Evening' / 'sunset.png'
    editor._on_name('Evening')
    assert editor.save()
    close(editor)

    # THEN: The theme has the first picture, in its new folder
    assert manager.get_theme_data('Evening').background_filename.is_file()
    assert sorted(path.name for path in (manager.theme_path / 'Evening').iterdir()) == ['Evening.json', 'sunset.png']


@pytest.mark.parametrize('name', ['', '  ', 'None', '-1', 'Plain'])
def test_names_that_cannot_be_used(editor, manager, errors, name):
    # GIVEN: A theme with a name that is empty, or used
    editor._on_name(name)

    # WHEN: It is saved
    # THEN: That is not done, and the user is told
    assert not editor.save()
    assert len(errors) == 1 and manager.get_theme_names() == ['Plain', 'Sunset']


def test_the_default_theme_keeps_its_name(open_editor):
    # GIVEN: OpenLP's default theme
    # WHEN: It is opened
    editor = open_editor('Plain')

    # THEN: The name cannot be changed, as in OpenLP
    assert not editor.name_edit.isEnabled()


def test_failure_is_told(editor, manager, errors):
    # GIVEN: A type of background without a file
    editor.background_panel.kind_buttons['video'].click()

    # WHEN: It is saved
    # THEN: The user is told why that is not possible, and the changes are still there
    assert not editor.save() and editor.is_changed()
    assert 'Choose a picture or video' in errors[0]
    assert manager.get_theme_data('Sunset').background_type == 'image'


def test_closing_asks_about_changes(editor, manager, answer):
    # GIVEN: A change
    editor.edit({'font_main_size': 71})

    # WHEN: The window is closed, and the user first wants to stay
    answer.answer = Buttons.Cancel
    editor.close()
    assert editor.isVisible()
    answer.answer = Buttons.Save
    editor.close()

    # THEN: The change is saved the second time
    assert not editor.isVisible() and len(answer.questions) == 2
    assert manager.get_theme_data('Sunset').font_main_size == 71


# ---- A new theme and the plugin --------------------------------------------------------------------------------------

def test_new_theme(manager, qtbot, errors, answer):
    # GIVEN: The window for a new theme
    session = Session(themes.to_design(Theme()), None)
    dialog = NewThemeDialog(None, session)
    qtbot.addWidget(dialog)
    taken = []
    dialog.photographer.taken.connect(lambda index, pixmap: taken.append(pixmap.toImage()))
    show_hidden(dialog)
    ok = dialog.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
    assert not ok.isEnabled()

    # WHEN: The pictures are taken, and a look and a name are chosen
    assert until(lambda: len(taken) == dialog.list.count() == 6, 12)
    dialog.name_edit.setText('Plain')
    dialog.accept()
    assert dialog.isVisible() and len(errors) == 1
    dialog.name_edit.setText('Christmas')
    dialog.list.setCurrentRow(3)
    dialog.accept()

    # THEN: Each picture is of its own look, without the marks of the canvas
    colors = [QtGui.QColor(image.pixel(image.width() - 3, 3)).name() for image in taken]
    assert colors[0] == '#000000' and colors[1] == '#c05020' and colors[3] == '#f4efe4'
    assert len({image.bits().asstring(image.byteCount()) for image in taken}) == 6
    # and the editor saves the theme, also without a change
    editor = ThemeEditor(None, session)
    qtbot.addWidget(editor)
    show_hidden(editor)
    assert editor.is_changed() and 'Christmas' not in manager.get_theme_names()
    assert editor.save() and not editor.is_changed()
    assert manager.get_theme_data('Christmas').background_color == '#f4efe4'
    editor.close()


# ---- The switch between the wizard and the canvas --------------------------------------------------------------------

@pytest.fixture
def openlp(manager, state, qtbot, errors, answer, monkeypatch):
    """
    OpenLP with its own wizard and the plugin. ``openlp.steps`` has what the user does in each window that opens: a
    function that gets the window. ``openlp.opened`` has the types of those windows.
    """
    Registry().register('renderer', types.SimpleNamespace(
        width=lambda: 1920, height=lambda: 1080, generate_preview=lambda *_: None, set_theme=lambda theme: None))
    manager.theme_form = ThemeForm(manager)
    manager.theme_form.path = manager.theme_path
    qtbot.addWidget(manager.theme_form)
    assert until(lambda: manager.theme_form.preview_box.is_initialised)
    openlp = types.SimpleNamespace(manager=manager, form=manager.theme_form, steps=[], opened=[])

    def run(window):
        openlp.opened.append(type(window).__name__)
        show_hidden(window)
        openlp.steps.pop(0)(window)
        window.hide()
        return window.result()
    for window_type in (QtWidgets.QWizard, QtWidgets.QDialog):
        monkeypatch.setattr(window_type, 'exec', run)
    monkeypatch.setattr(manager.theme_form.preview_box, 'save_screenshot', lambda: QtGui.QPixmap(64, 36))
    openlp.plugin = ThemeDesignerPlugin()
    openlp.plugin.initialise()
    return openlp


def edit_theme(openlp):
    """Edit the second theme with OpenLP's own code, which leaves nothing selected after that."""
    openlp.manager.theme_list_widget.setCurrentRow(1)
    openlp.manager.on_edit_theme()


def to_canvas(form):
    next(switch for switch in form.findChildren(QtWidgets.QWidget, 'editor_mode_switch')).button(CANVAS).click()


def to_wizard(window):
    window.mode_switch.button(WIZARD).click()


def test_the_wizard_opens_first(openlp):
    # GIVEN: OpenLP with the plugin, and no choice made yet
    openlp.steps = [lambda form: form.reject()]

    # WHEN: A theme is edited with OpenLP's own button
    openlp.manager.theme_list_widget.setCurrentRow(1)
    openlp.manager.toolbar.actions['editTheme'].trigger()

    # THEN: That is the wizard, with the switch at the top right
    assert openlp.opened == ['ThemeForm']
    switch = openlp.plugin.guest.switch
    assert switch.button(WIZARD).isChecked()
    assert openlp.form.rect().contains(switch.geometry()) and switch.geometry().right() > openlp.form.width() - 20


def test_changes_go_along_with_the_switch(openlp):
    # GIVEN: Changes in the wizard, and then on the canvas
    def in_wizard(form):
        form.main_area_page.font_size = 33
        to_canvas(form)

    def on_canvas(editor):
        assert editor.design['font_main_size'] == 33 and editor.is_changed()
        assert editor.mode_switch.button(CANVAS).isChecked()
        editor.edit({'font_main_bold': True, **themes.make_place(MAIN, 200, 100, 1000, 500)})
        to_wizard(editor)

    def in_wizard_again(form):
        assert form.main_area_page.font_size == 33 and form.main_area_page.is_bold
        assert form.area_position_page.main_x == 200 and not form.area_position_page.use_main_default_location
        form.accept()
    openlp.steps = [in_wizard, on_canvas, in_wizard_again]

    # WHEN: The theme is edited, and saved in the wizard
    edit_theme(openlp)

    # THEN: It has all changes, and still its image
    theme = openlp.manager.get_theme_data('Sunset')
    assert openlp.opened == ['ThemeForm', 'ThemeEditor', 'ThemeForm']
    assert theme.font_main_size == 33 and theme.font_main_bold and theme.font_main_x == 200
    assert theme.background_filename.name == 'sunset.png' and theme.background_filename.is_file()


def test_switching_changes_nothing_by_itself(openlp):
    # GIVEN: A theme with values that the wizard cannot show, such as a half pixel
    before = themes.to_design(openlp.manager.get_theme_data('Sunset'))
    before.update(font_main_override=True, font_main_x=10.5, font_main_name='No Such Font')
    openlp.form.theme = themes.to_theme(before)
    designs = []

    def on_canvas(editor):
        designs.append((dict(editor.design), editor.is_changed()))
        editor.reject()
    openlp.steps = [to_canvas, on_canvas]

    # WHEN: The user only switches
    openlp.form.exec(True)

    # THEN: The canvas has the same theme, without changes to save
    assert designs == [(before, False)]


def test_the_choice_is_remembered(openlp, settings):
    # GIVEN: A user who went to the canvas
    openlp.steps = [to_canvas, lambda editor: editor.reject(), lambda editor: editor.reject(), to_wizard,
                    lambda form: form.reject()]
    edit_theme(openlp)

    # WHEN: Themes are edited after that
    edit_theme(openlp)
    assert settings.value(MODE_SETTING)

    # THEN: The canvas opens at once, until the user goes back to the wizard. A new theme starts with the looks
    openlp.manager.toolbar.actions['newTheme'].trigger()
    assert openlp.opened == ['ThemeForm', 'ThemeEditor', 'ThemeEditor', 'NewThemeDialog', 'ThemeForm']
    assert not settings.value(MODE_SETTING)


def test_a_new_theme_from_a_look(openlp, settings):
    # GIVEN: A user of the canvas
    settings.setValue(MODE_SETTING, True)

    def choose(dialog):
        dialog.name_edit.setText('Christmas')
        dialog.list.setCurrentRow(3)
        dialog.accept()

    def save(editor):
        assert editor.is_changed() and editor.save()
        editor.accept()
    openlp.steps = [choose, save]

    # WHEN: A new theme is made
    openlp.manager.on_add_theme()

    # THEN: OpenLP has it
    assert openlp.manager.get_theme_data('Christmas').background_color == '#f4efe4'


def test_a_new_theme_from_the_wizard(openlp):
    # GIVEN: A new theme that was changed in the wizard, with a name
    def in_wizard(form):
        form.next()
        form.background_page.color = '#112233'
        form.theme_name_edit.setText('Advent')
        to_canvas(form)

    def on_canvas(editor):
        assert editor.design['background_color'] == '#112233' and editor.save()
        to_wizard(editor)

    def in_wizard_again(form):
        assert form.edit_mode
        form.accept()
    openlp.steps = [in_wizard, on_canvas, in_wizard_again]

    # WHEN: The user goes to the canvas, saves it there, and goes back
    openlp.manager.on_add_theme()

    # THEN: The looks are skipped, as they would replace the changes, and the theme is saved once
    assert openlp.opened == ['ThemeForm', 'ThemeEditor', 'ThemeForm']
    assert openlp.manager.get_theme_names() == ['Advent', 'Plain', 'Sunset']


def test_another_name_and_image_saved_in_the_wizard(openlp, picture):
    # GIVEN: A theme that got another name and image on the canvas
    def on_canvas(editor):
        editor._on_name('Evening')
        editor.background_panel.choose(IMAGE, picture)
        to_wizard(editor)
    openlp.steps = [to_canvas, on_canvas, lambda form: form.accept()]

    # WHEN: It is saved in the wizard, which cannot give names to themes that exist
    edit_theme(openlp)

    # THEN: It still has the new name, and only the new image
    assert openlp.manager.get_theme_names() == ['Evening', 'Plain']
    folder = openlp.manager.theme_path / 'Evening'
    assert sorted(path.name for path in folder.iterdir()) == ['Evening.json', 'sea.png']


def test_cancel_after_switching(openlp, picture):
    # GIVEN: Changes on the canvas that are taken to the wizard
    before = openlp.manager.get_theme_data('Sunset').export_theme()

    def on_canvas(editor):
        editor.background_panel.choose(IMAGE, picture)
        to_wizard(editor)
    openlp.steps = [to_canvas, on_canvas, lambda form: form.reject()]

    # WHEN: The wizard is cancelled
    edit_theme(openlp)

    # THEN: The theme is as it was, with its image
    assert openlp.manager.get_theme_data('Sunset').export_theme() == before
    assert (openlp.manager.theme_path / 'Sunset' / 'sunset.png').is_file()


def test_plugin(openlp):
    # GIVEN: OpenLP with this plugin, of which the canvas was used last
    plugin = openlp.plugin
    assert plugin.status == PluginStatus.Active and State().is_module_active('theme_designer')
    openlp.steps = [to_canvas, lambda editor: editor.reject(), lambda form: form.reject()]
    edit_theme(openlp)

    # WHEN: It is turned off
    plugin.finalise()
    edit_theme(openlp)

    # THEN: OpenLP has its own wizard again, without the switch
    assert openlp.opened == ['ThemeForm', 'ThemeEditor', 'ThemeForm']
    assert plugin.guest.switch.isHidden() and 'exec' not in vars(openlp.form)
    plugin.initialise()
    plugin.app_startup()
    assert not plugin.guest.switch.isHidden() and openlp.form.exec == plugin.guest.run


def test_without_a_wizard_yet(manager):
    # GIVEN: OpenLP that is still starting
    guest = WizardGuest(ThemeEditor, NewThemeDialog)

    # WHEN: The plugin looks for the wizard
    guest.install()
    guest.remove()

    # THEN: Nothing happens
    assert guest.form is None


def test_library_has_only_usable_files(manager, monkeypatch, tmp_path):
    # GIVEN: OpenLP's Media library with a video, a sound and a file that is gone
    for name in ('b.mp4', 'A.MP4', 'song.mp3'):
        (tmp_path / name).write_bytes(b'x')
    items = [types.SimpleNamespace(file_path=str(tmp_path / name)) for name in ('b.mp4', 'A.MP4', 'song.mp3', 'c.mp4')]
    plugin = types.SimpleNamespace(is_active=lambda: True, media_item=types.SimpleNamespace(item_class=None),
                                   manager=types.SimpleNamespace(get_all_objects=lambda _: items))
    Registry().register('media_plugin', plugin)

    # WHEN: The videos are listed
    files = panels.list_library(VIDEO, panels.suffixes_of(VIDEO))

    # THEN: Only the videos that are there are in it, by name
    assert [Path(file.path).name for file in files] == ['A.MP4', 'b.mp4']
