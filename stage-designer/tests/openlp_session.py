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
Makes stages in a real OpenLP, and looks at them as a screen on the network does.

    python stage-designer/tests/openlp_session.py <OpenLP.exe>

It needs Windows and an installed OpenLP, which must not be running. OpenLP gets its own temporary data folder, settings
and ports, so it does not touch the installed plugins and stages. It takes about half a minute. With SESSION_SCREENSHOTS
set to a folder, pictures of the windows are kept there. With SESSION_WAIT set to a number of seconds, OpenLP stays open
that long at the end, with its stages at http://127.0.0.1:4326/stage/band/.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TIME_LIMIT = 55
SETTINGS = """[core]
application%20version=3.1.7
has%20run%20wizard=true
show%20splash=false
update%20check=false
display%20on%20monitor=false
[advanced]
enable%20exit%20confirmation=false
[settings]
version=3
[api]
update%20check=false
port=4326
websocket%20port=4327
ip%20address=127.0.0.1
"""
# Loaded by OpenLP as if it were a plugin, so that it also works in an installed OpenLP
DRIVER = r'''
import faulthandler, json, os, time, traceback
from pathlib import Path
from PyQt5 import QtCore, QtWebEngineWidgets, QtWidgets
from openlp.core.common.registry import Registry
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.ui import HideMode

sandbox = Path(os.environ['SESSION_SANDBOX'])
pictures = Path(os.environ.get('SESSION_SCREENSHOTS') or sandbox)
said = {'steps': []}
stack_file = open(sandbox / 'stack.log', 'w')
faulthandler.dump_traceback_later(int(os.environ['SESSION_TIME_LIMIT']) - 15, file=stack_file)
timer = QtCore.QTimer()
VISIBLE = """[].filter.call(document.querySelectorAll('.sd-block'), function (e) {
    return getComputedStyle(e).visibility !== 'hidden' && getComputedStyle(e.parentNode).opacity !== '0'
}).map(function (e) { return e.innerText.trim() })"""


def until(condition, seconds=6):
    end = time.time() + seconds
    while True:
        # Without a pause, as the web engine needs many rounds to load a page
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        value = condition()
        if value or time.time() > end:
            return value


def check(ok, what, found=''):
    said['steps'].append([bool(ok), what, str(found)])
    (sandbox / 'said.json').write_text(json.dumps(said))


def js(view, code):
    answers = []
    view.page().runJavaScript(f'JSON.stringify({code})', answers.append)
    until(lambda: answers, 3)
    return json.loads(answers[0]) if answers and answers[0] else None


def open_screen(slug):
    """A browser on the network."""
    view = QtWebEngineWidgets.QWebEngineView()
    view.setAttribute(QtCore.Qt.WA_DontShowOnScreen)
    view.resize(960, 540)
    view.load(QtCore.QUrl(f'http://127.0.0.1:4326/stage/{slug}/'))
    view.show()
    return view


def shows(view, text):
    return until(lambda: any(text in shown for shown in js(view, VISIBLE) or []))


def add_items(manager):
    song = ServiceItem()
    song.name, song.title, song.notes = 'songs', 'Amazing Grace', 'Slowly'
    song.raw_footer = ['Amazing Grace']
    song.add_icon()
    song.add_from_text('A[G]mazing grace! How [C]sweet the sound\nThat {st}saved{/st} a wretch like me', 'v1')
    song.add_from_text("'Twas grace that taught my heart", 'v2')
    bible = ServiceItem()
    bible.name, bible.title = 'bibles', 'Psalm 23:1-2 King James Version'
    bible.raw_footer = ['Psalm 23:1-2', 'King James Version, Public Domain']
    bible.data_string = {'bibles': [{'version': 'King James Version', 'copyright': '', 'permissions': ''}]}
    bible.add_icon()
    bible.add_from_text('{su}23:1&nbsp;{/su}The LORD is my shepherd')
    bible.add_from_text('{su}23:2&nbsp;{/su}He maketh me to lie down')
    for item in (song, bible):
        manager.add_service_item(item)


def scenario():
    get = Registry().get
    plugin, manager, live = get('stage_designer_plugin'), get('service_manager'), get('live_controller')
    check(plugin and plugin.is_active(), 'the plugin is active')
    actions = {action.objectName(): action for action in get('main_window').tools_menu.actions()}
    check(actions['toolsStageDesigner'].isVisible() and actions['toolsStageControl'].isVisible(), 'its menu is there')
    package = type(plugin).__module__.rpartition('.')[0]
    layouts = __import__(package + '.lib.layouts', fromlist=['x'])
    store = plugin.store
    store.create('Band', layouts.now_and_next())
    store.create('Musicians', layouts.chords())
    store.create('Speaker', layouts.speaker())
    store.create('Stream', layouts.lower_third())
    add_items(manager)
    manager.set_item(0)
    until(lambda: False, .5)
    band, musicians, stream, speaker = (open_screen(name) for name in ('band', 'musicians', 'stream', 'speaker'))
    # OpenLP's web server and the web engine are slow the first time
    until(lambda: shows(band, 'That saved'), 10)
    check(shows(band, 'That saved a wretch like me'), 'a screen shows the live slide', js(band, VISIBLE))
    check(shows(band, "'Twas grace that taught my heart"), 'and the next one', js(band, VISIBLE))
    check(shows(band, 'Slowly'), 'and the notes', js(band, VISIBLE))
    check(until(lambda: 'C' in (js(musicians, "[].map.call(document.querySelectorAll('.sd-chord'), "
                                   "function (c) { return c.textContent })") or [])), 'chords are shown',
          js(musicians, VISIBLE))
    check(shows(stream, 'Amazing grace'), 'a lower third shows a song', js(stream, VISIBLE))
    check(shows(speaker, 'Next: Psalm 23'), 'the next item of the service is shown', js(speaker, VISIBLE))
    began = time.time()
    live.on_slide_selected_index([1])
    check(until(lambda: (js(band, VISIBLE) or ['', '', ''])[2].startswith("'Twas")), 'it follows the slides',
          js(band, VISIBLE))
    check(time.time() - began < 1.5, 'quickly', time.time() - began)
    live.set_hide_mode(HideMode.Blank)
    check(until(lambda: js(stream, VISIBLE) == []), 'the stream is hidden with the screen', js(stream, VISIBLE))
    check(shows(band, "'Twas"), 'the band still sees the words')
    live.set_hide_mode(None)
    manager.set_item(1)
    check(shows(stream, 'The LORD is my shepherd'), 'a lower third shows a Bible verse', js(stream, VISIBLE))
    texts = js(stream, VISIBLE)
    check('23:1 ' not in ' '.join(texts[:2]) and any('23:1' in text for text in texts), 'its number is in the label',
          texts)

    control = plugin.control
    control.set_message('Slower <please>')
    check(shows(band, 'Slower <please>'), 'a message comes on the screens', js(band, VISIBLE))
    control.set_timer('down', 65)
    control.start()
    check(shows(speaker, '1:0'), 'and a timer', js(speaker, VISIBLE))
    began = time.time()
    late = open_screen('band')
    check(shows(late, 'Slower <please>'), 'also on a screen that is opened later', js(late, VISIBLE))
    check(time.time() - began < 2, 'which does not take long', time.time() - began)
    control.set_message('')
    check(until(lambda: not any('Slower' in text for text in js(band, VISIBLE))), 'the message goes away')

    js(band, 'window.old = 1')
    design = store.get('band').read_design()
    design['landscape']['blocks'][0]['runs'] = [{'text': 'Changed!'}]
    store.save('band', design)
    __import__(package + '.lib.control', fromlist=['x']).tell_saved('band')
    check(shows(band, 'Changed!') and js(band, 'window.old || 0') == 0, 'screens load a stage that was saved again',
          js(band, VISIBLE))
    check(js(musicians, 'window.old || 0') == 0 and shows(musicians, 'LORD'), 'other stages are left alone')

    # The connection is lost, as when OpenLP closes
    js(band, 'window.old = 1')
    server = get('web_socket_server')
    sockets = __import__('openlp.core.api.websockets', fromlist=['x'])
    for user in list(sockets.USERS):
        server.worker.event_loop.call_soon_threadsafe(server.worker.event_loop.create_task, user.close())
    # (Looking at the page all the time would hold up its timer)
    until(lambda: False, 4)
    check(until(lambda: js(band, 'window.old || 0') == 0 and any('Changed!' in t for t in js(band, VISIBLE) or [])),
          'screens connect again', js(band, VISIBLE))

    actions['toolsStageDesigner'].trigger()
    window = plugin.manager_dialog
    check(until(lambda: len(window.stages) == 4), 'the window lists the stages', list(window.stages))
    window.sample_box.setCurrentIndex(window.sample_box.findData('live'))
    window._show_sample()
    preview = window.preview.view
    check(until(lambda: 'LORD' in (js(preview, 'document.body.innerText') or '')), 'its preview can show what is live')
    until(lambda: not window.photographer._waiting and window.photographer._current is None, 12)
    window.grab().save(str(pictures / '1-stages.png'))
    window.on_edit()
    editor = window.editors['band']
    check(until(lambda: editor.canvas.is_ready), 'the editor opens')
    editor.select(editor.blocks[2]['id'])
    until(lambda: False, .6)
    editor.grab().save(str(pictures / '2-editor.png'))
    editor.block_panel.setCurrentIndex(1)
    until(lambda: False, .3)
    editor.grab().save(str(pictures / '3-style.png'))
    editor.select('')
    until(lambda: False, .3)
    editor.grab().save(str(pictures / '4-stage.png'))
    editor.reject()
    window.on_code()
    window.editors['band'].tabs.setCurrentIndex(2)
    until(lambda: False, 1.2)
    window.editors['band'].grab().save(str(pictures / '5-code.png'))
    window.editors['band'].reject()
    store.convert(store.get('musicians'), 'Converted')
    converted = open_screen('converted')
    check(shows(converted, 'LORD'), 'a stage that was converted to code follows OpenLP too', js(converted, VISIBLE))
    converted.close()
    converted.deleteLater()
    actions['toolsStageControl'].trigger()
    until(lambda: False, .3)
    plugin.control_dialog.grab().save(str(pictures / '6-control.png'))
    for number, view in enumerate((band, musicians, stream, speaker)):
        view.grab().save(str(pictures / f'7-screen-{number}.png'))
    until(lambda: False, float(os.environ.get('SESSION_WAIT') or 0))
    for view in (band, musicians, stream, speaker, late):
        view.close()
        view.deleteLater()


def drive():
    if not getattr(Registry().get('application'), 'is_event_loop_active', False):
        # OpenLP's own messages while it starts
        message = QtWidgets.QApplication.activeModalWidget()
        if isinstance(message, QtWidgets.QMessageBox):
            message.accept()
        return
    timer.stop()
    try:
        until(lambda: False, 1)
        scenario()
    except Exception:
        said['error'] = traceback.format_exc()
    (sandbox / 'said.json').write_text(json.dumps(said))
    Registry().get('service_manager').set_modified(False)
    Registry().get('main_window').close()


timer.timeout.connect(drive)
timer.start(200)
'''


def play(sandbox, openlp_exe):
    """
    :return: Whether everything went well.
    """
    for folder in ('portable/Data', 'portable/Other'):
        (sandbox / folder).mkdir(parents=True)
    (sandbox / 'portable' / 'Data' / 'OpenLP.ini').write_text(SETTINGS)
    plugins = sandbox / 'home' / 'openlp' / 'data' / 'contrib' / 'plugins'
    shutil.copytree(REPO / 'stage-designer' / 'stagedesigner', plugins / 'stagedesigner',
                    ignore=shutil.ignore_patterns('__pycache__'))
    (plugins / 'driver').mkdir()
    (plugins / 'driver' / 'driverplugin.py').write_text(DRIVER)
    limit = TIME_LIMIT + int(float(os.environ.get('SESSION_WAIT') or 0))
    env = dict(os.environ, SESSION_SANDBOX=str(sandbox), SESSION_TIME_LIMIT=str(limit), APPDATA=str(sandbox / 'home'),
               LOCALAPPDATA=str(sandbox / 'home'))
    openlp = subprocess.Popen([openlp_exe, '-p', '-P', str(sandbox / 'portable'), '-l', 'info'], env=env,
                              cwd=sandbox)
    try:
        code = openlp.wait(limit)
    except subprocess.TimeoutExpired:
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(openlp.pid)], capture_output=True)
        print('Out of time: OpenLP is stuck here\n' + (sandbox / 'stack.log').read_text())
        code = 'out of time'
    if not (sandbox / 'said.json').exists():
        raise SystemExit(f'OpenLP stopped with code {code}\n' + (sandbox / 'stack.log').read_text())
    said = json.loads((sandbox / 'said.json').read_text())
    steps = said['steps'] + [[code == 0, 'OpenLP closes normally', code],
                             ['error' not in said, 'no errors', said.get('error')]]
    for ok, what, found in steps:
        print(f'ok    {what}' if ok else f'FAIL  {what}: {found}')
    print(f'{sum(step[0] for step in steps)} of {len(steps)} checks passed')
    return all(step[0] for step in steps)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sandbox = Path(tempfile.mkdtemp(prefix='openlp-session-'))
    try:
        ok = play(sandbox, sys.argv[1])
    finally:
        if os.environ.get('SESSION_SCREENSHOTS'):
            for log in (*sandbox.rglob('openlp.log'), *sandbox.rglob('stack.log')):
                shutil.copy(log, os.environ['SESSION_SCREENSHOTS'])
        shutil.rmtree(sandbox, ignore_errors=True)
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
