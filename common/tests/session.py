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
Runs a plugin in an installed OpenLP on Windows, which must not be running. OpenLP gets its own temporary data folder,
settings and ports, so it does not touch the installed plugins. With SESSION_SCREENSHOTS set to a folder, pictures of
the windows are kept there. With SESSION_WAIT set to a number of seconds, OpenLP stays open that long at the end.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / 'installer'))
from bundle import copy_plugin  # noqa: E402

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
# Before and after the scenario. Loaded by OpenLP as if it were a plugin, so that it also works in an installed OpenLP
DRIVER_START = r'''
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


'''
DRIVER_END = r'''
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


def play(sandbox, openlp_exe, plugin, scenario):
    """
    :param sandbox: A folder for everything.
    :param openlp_exe: The path of OpenLP.exe.
    :param plugin: The folder of the plugin in the repository.
    :param scenario: Code with a function scenario(), that uses what is in DRIVER_START.
    :return: Whether everything went well.
    """
    for folder in ('portable/Data', 'portable/Other'):
        (sandbox / folder).mkdir(parents=True)
    (sandbox / 'portable' / 'Data' / 'OpenLP.ini').write_text(SETTINGS)
    plugins = sandbox / 'home' / 'openlp' / 'data' / 'contrib' / 'plugins'
    copy_plugin(plugin, plugins / plugin.name)
    (plugins / 'driver').mkdir()
    (plugins / 'driver' / 'driverplugin.py').write_text(DRIVER_START + scenario + DRIVER_END, encoding='utf-8')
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


def main(usage, plugin, scenario):
    """
    Run it with the OpenLP.exe that was given on the command line.
    """
    if len(sys.argv) != 2:
        sys.exit(usage)
    sandbox = Path(tempfile.mkdtemp(prefix='openlp-session-'))
    try:
        ok = play(sandbox, sys.argv[1], plugin, scenario)
    finally:
        if os.environ.get('SESSION_SCREENSHOTS'):
            for log in (*sandbox.rglob('openlp.log'), *sandbox.rglob('stack.log')):
                shutil.copy(log, os.environ['SESSION_SCREENSHOTS'])
        shutil.rmtree(sandbox, ignore_errors=True)
    sys.exit(0 if ok else 1)
