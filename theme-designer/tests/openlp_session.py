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
Makes and edits themes in a real OpenLP, and shows a song with one.

    python theme-designer/tests/openlp_session.py <OpenLP.exe>

It needs Windows and an installed OpenLP, which must not be running. See common/tests/session.py for its settings. It
takes about half a minute.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'common' / 'tests'))
from session import main  # noqa: E402

SCENARIO = r'''
from PyQt5 import QtGui


def hidden(window):
    """Show a window without it being on the screen."""
    window.setAttribute(QtCore.Qt.WA_DontShowOnScreen)
    window.show()
    return window


def keep(window, name):
    until(lambda: False, .5)
    window.grab().save(str(pictures / name))


def difference(first, second):
    """How different two pictures are: 0 is the same, 1 is black and white."""
    first, second = (picture.toImage().scaled(96, 54, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
                     for picture in (first, second))
    return sum(abs(QtGui.qGray(first.pixel(x, y)) - QtGui.qGray(second.pixel(x, y)))
               for x in range(96) for y in range(54)) / (96 * 54 * 255)


def on_canvas(editor, samples):
    """The screen on the canvas, without the marks, and as OpenLP's own renderer makes it."""
    page, state = editor.canvas.view, js(editor.canvas.view, 'canvas.state()')
    js(page, 'canvas.hideMarks()')
    until(lambda: False, .8)
    renderer = Registry().get('renderer')
    width, height = renderer.width(), renderer.height()
    area = QtCore.QRect(round(state['left']), round(state['top']), round(width * state['scale']),
                        round(height * state['scale']))
    picture = page.grab(area)
    js(page, "document.body.className = ''")
    # It is black while it is hidden
    hidden(renderer)
    renderer.set_theme(themes.to_theme(editor.design), is_sync=True)
    renderer.load_verses(samples, is_sync=True)
    until(lambda: False, 1)
    theirs = renderer.grab()
    renderer.hide()
    return picture, theirs


def in_windows(plugin, *steps):
    """Do something in each window that opens, while OpenLP waits for that. They are not on the screen."""
    guest, steps = plugin.guest, list(steps)
    makers = guest.make_editor, guest.make_new_dialog
    timer = QtCore.QTimer()

    def off_screen(make):
        def make_it(*arguments):
            window = make(*arguments)
            window.setAttribute(QtCore.Qt.WA_DontShowOnScreen)
            return window
        return make_it

    def step():
        window = QtWidgets.QApplication.activeModalWidget()
        if window and steps and type(window).__name__ == steps[0][0]:
            steps.pop(0)[1](window)
    guest.make_editor, guest.make_new_dialog = (off_screen(make) for make in makers)
    guest.form.setAttribute(QtCore.Qt.WA_DontShowOnScreen)
    timer.timeout.connect(step)
    timer.start(300)
    get = Registry().get('theme_manager')
    get.theme_list_widget.setCurrentRow(0)
    get.toolbar.actions['editTheme'].trigger()
    timer.stop()
    guest.make_editor, guest.make_new_dialog = makers
    return not steps


def switch_there_and_back(plugin, manager):
    """Edit with OpenLP's own button: in the wizard, on the canvas, and in the wizard again."""
    def in_wizard(form):
        form.grab().save(str(pictures / '5-wizard.png'))
        form.main_area_page.font_size = 39
        plugin.guest.switch.button(1).click()

    def on_canvas(editor):
        until(lambda: 'fits' in editor.fit_label.text())
        editor.grab().save(str(pictures / '6-switched.png'))
        editor.edit({'font_main_italics': True})
        editor.mode_switch.button(0).click()

    def in_wizard_again(form):
        form.next()
        form.grab().save(str(pictures / '7-wizard-font.png'))
        form.accept()
    name = manager.get_theme_names()[0]
    done = in_windows(plugin, ('ThemeForm', in_wizard), ('ThemeEditor', on_canvas), ('ThemeForm', in_wizard_again))
    theme = manager.get_theme_data(name)
    check(done and theme.font_main_size == 39 and theme.font_main_italics,
          "changes go along between OpenLP's wizard and the canvas", (done, theme.font_main_size))
    check(theme.background_filename.is_file(), 'and the background stays', theme.background_filename)


def show_custom_areas(package, main_window, manager):
    """A theme with areas of its own, with a song and a Bible verse that are live."""
    editors, session, samples = (__import__(f'{package}.lib.{name}', fromlist=['x']) for name in (
        'editordialog', 'session', 'common.samples'))
    looks = dict(themes.get_looks())
    design = dict(looks['Gradient'], theme_name='Areas')
    editor = hidden(editors.ThemeEditor(main_window, session.Session(design, None)))
    editor.resize(1280, 760)
    editor.edit(themes.make_layout('margins'))
    editor.sample_box.setCurrentIndex(editor.sample_box.findData(samples.BIBLE))
    editor._show_sample()
    for name in ('Shape', 'Bible Reference', 'Bible Version', 'Title', 'Authors', 'Clock'):
        next(action for action in editor.add_menu.actions() if action.text() == name).trigger()
    logo = QtGui.QImage(300, 120, QtGui.QImage.Format_ARGB32)
    logo.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(logo)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    painter.setBrush(QtGui.QColor('#ffd479'))
    painter.setPen(QtCore.Qt.NoPen)
    painter.drawRoundedRect(4, 4, 292, 112, 56, 56)
    painter.setPen(QtGui.QColor('#16324f'))
    font = painter.font()
    font.setPixelSize(54)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(logo.rect(), QtCore.Qt.AlignCenter, 'LOGO')
    painter.end()
    logo.save(str(sandbox / 'logo.png'))
    make = next(make for _icon, name, make in __import__(f'{package}.lib.blocks', fromlist=['x']).new_blocks(
        *themes.screen_size(), 'Arial') if name == 'Picture')
    editor.set_picture(sandbox / 'logo.png', dict(make(), x=round(themes.screen_size()[0] * .05)))
    (sandbox / 'logo.png').unlink()
    editor.edit({'designer_hide_footer': True})
    editor.select(next(block['id'] for block in editor.blocks if block['name'] == 'Bible Reference'))
    until(lambda: False, .6)
    editor.grab().save(str(pictures / '10-areas.png'))
    check(editor.save(), 'a theme with areas is saved')
    editor.accept()

    bible = ServiceItem()
    bible.name, bible.title, bible.theme = 'bibles', 'Psalm 23:1-2 King James Version', 'Areas'
    bible.raw_footer = ['Psalm 23:1-2', 'King James Version, Public Domain']
    bible.data_string = {'bibles': [{'version': 'King James Version', 'copyright': '', 'permissions': ''}]}
    bible.add_icon()
    bible.add_from_text('{su}23:1&nbsp;{/su}The LORD is my shepherd')
    bible.add_from_text('{su}23:2&nbsp;{/su}He maketh me to lie down')
    song = ServiceItem()
    song.name, song.title, song.theme = 'songs', 'Amazing Grace', 'Areas'
    song.raw_footer, song.audit = ['Amazing Grace'], ['Amazing Grace', ['John Newton'], 'Public Domain', '22025']
    song.add_icon()
    song.add_from_text('Amazing grace! How sweet the sound', 'v1')
    get = Registry().get
    services, live = get('service_manager'), get('live_controller')
    first = len(services.service_items)
    for item in (bible, song):
        services.add_service_item(item)
    view = live.preview_display.webview
    shown = """[].filter.call(document.querySelectorAll('.theme-blocks .sd-block'), function (e) {
        return getComputedStyle(e).visibility !== 'hidden' && e.innerText.trim() && e.dataset.type === 'text'
    }).map(function (e) { return e.innerText.trim() })"""
    services.set_item(first)
    check(until(lambda: js(view, shown) == ['Psalm 23:1', 'King James Version']), 'a live Bible verse is in the areas',
          js(view, shown))
    until(lambda: False, .5)
    view.grab().save(str(pictures / '11-live-bible.png'))
    width = "(document.querySelector('.sd-picture') || {}).naturalWidth"
    check(js(view, width) == 300, 'with the picture', js(view, width))
    live.on_slide_selected_index([1])
    check(until(lambda: (js(view, shown) or [''])[0] == 'Psalm 23:2'), 'which follow the slides', js(view, shown))
    services.set_item(first + 1)
    check(until(lambda: js(view, shown) == ['Amazing Grace', 'John Newton']), 'and so is a live song', js(view, shown))
    services.set_item(0)
    check(until(lambda: js(view, shown) == []), 'an item with another theme has none', js(view, shown))
    made = QtGui.QPixmap(str(manager.theme_path / 'Areas.png'))
    made.save(str(pictures / '12-picture.png'))
    manager.clone_theme_data(manager.get_theme_data('Areas'), 'Copy of Areas')
    check(len(manager.get_theme_data('Copy of Areas').designer_pictures) == 1, 'a copy has the picture')
    archive = sandbox / 'Areas.otz'
    manager._export_theme(archive, 'Areas')
    manager.delete_theme('Areas')
    manager.unzip_theme(archive)
    manager.load_themes()
    found = manager.get_theme_data('Areas')
    check(len(found.designer_blocks) == 7 and len(found.designer_pictures) == 1,
          'the areas and the picture are exported and imported')


def scenario():
    global themes
    get = Registry().get
    plugin, manager, live = get('theme_designer_plugin'), get('theme_manager'), get('live_controller')
    check(plugin and plugin.is_active(), 'the plugin is active')
    package = type(plugin).__module__.rpartition('.')[0]
    themes, editors, canvas, samples = (__import__(f'{package}.lib.{name}', fromlist=['x']) for name in (
        'themes', 'editordialog', 'canvas', 'common.samples'))
    Session = __import__(f'{package}.lib.session', fromlist=['x']).Session
    check(plugin.guest.form is manager.theme_form, "it is in OpenLP's wizard")
    main_window = get('main_window')

    session = Session(themes.to_design(manager.get_theme_data('')), None)
    new = hidden(editors.NewThemeDialog(main_window, session))
    taken = []
    new.photographer.taken.connect(lambda index, picture: taken.append(index))
    check(until(lambda: len(taken) == new.list.count(), 15), 'the looks have pictures', taken)
    new.name_edit.setText('Evening')
    new.list.setCurrentRow([new.list.item(row).text() for row in range(new.list.count())].index('Gradient'))
    keep(new, '1-new.png')
    new.accept()

    editor = hidden(editors.ThemeEditor(main_window, session))
    editor.resize(1280, 760)
    check(until(lambda: 'fits' in editor.fit_label.text()), 'the canvas shows the theme', editor.fit_label.text())
    keep(editor, '2-main.png')
    ours, theirs = on_canvas(editor, canvas.get_slides(samples.get_state(samples.SONG)))
    ours.save(str(pictures / '9-canvas.png'))
    theirs.save(str(pictures / '9-openlp.png'))
    found = difference(ours, theirs)
    check(found < .02, 'the canvas is the same as what OpenLP shows', found)
    editor.select('background')
    keep(editor, '3-background.png')
    check(editor.save(), 'the theme is saved')
    check('Evening' in manager.get_theme_names(), "and in OpenLP's list", manager.get_theme_names())
    made = QtGui.QPixmap(str(manager.theme_path / 'Evening.png'))
    check(not made.isNull() and difference(made, theirs) < .1, 'with a picture that OpenLP made')
    editor.accept()

    image = QtGui.QImage(640, 360, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor('#205080'))
    image.save(str(sandbox / 'sea é.png'))
    session = Session(themes.to_design(manager.get_theme_data('Evening')), 'Evening')
    editor = hidden(editors.ThemeEditor(main_window, session))
    editor.resize(1280, 760)
    until(lambda: 'fits' in editor.fit_label.text())
    editor.background_panel.choose('image', sandbox / 'sea é.png')
    editor.edit(dict(themes.make_layout('third'), font_main_size=44))
    editor._on_name('Morning')
    check(editor.save(), 'a theme gets another name, layout and image')
    check(manager.get_theme_names().count('Morning') == 1 and 'Evening' not in manager.get_theme_names(),
          'the old name is gone', manager.get_theme_names())
    ours, theirs = on_canvas(editor, canvas.get_slides(samples.get_state(samples.SONG)))
    found = difference(ours, theirs)
    check(found < .02, 'the canvas is still the same as what OpenLP shows', found)
    keep(editor, '4-third.png')
    editor.accept()

    song = ServiceItem()
    song.name, song.title, song.theme = 'songs', 'Amazing Grace', 'Morning'
    song.raw_footer = ['Amazing Grace']
    song.add_icon()
    song.add_from_text('Amazing grace! How sweet the sound', 'v1')
    get('settings').setValue('themes/theme level', 3)
    Registry().execute('theme_level_changed')
    get('service_manager').add_service_item(song)
    get('service_manager').set_item(0)
    until(lambda: False, .8)
    view = live.preview_display.webview
    size = js(view, "getComputedStyle(document.querySelector('.slides > section')).top + ' ' + "
                    "getComputedStyle(document.querySelector('.slides > section')).fontSize")
    shown = js(view, "getComputedStyle(document.querySelector('.slide-background')).backgroundImage")
    check(size, 'a song is shown', size)
    check(shown and 'sea' in shown, 'with the theme', shown)
    check(abs(float(size.split()[1][:-2]) - 44 * 4 / 3) < 1, 'and its font size', size)

    switch_there_and_back(plugin, manager)
    show_custom_areas(package, main_window, manager)
    until(lambda: False, float(os.environ.get('SESSION_WAIT') or 0))


'''

if __name__ == '__main__':
    main(__doc__, REPO / 'theme-designer' / 'themedesigner', SCENARIO)
