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
Gives access to WPS Presentation on Linux, in the way pywin32 does on Windows. The work is done by
:mod:`~wpsoffice.lib.wpsserver`, in a process of its own.
"""
import json
import logging
import os
import select
import signal
import subprocess
import sys
from configparser import ConfigParser, Error
from pathlib import Path

from .wpsserver import API, LIBRARY, WpsError

log = logging.getLogger(__name__)

# WPS's own package, and Arch Linux's
FOLDERS = ('/opt/kingsoft/wps-office/office6', '/usr/lib/office6')
CONFIG = Path('.config', 'Kingsoft', 'Office.conf')

# In seconds. Opening a large presentation can take long.
TIME_LIMIT = 60
CLOSING_TIME = 5


def find_wps():
    """
    The folder with WPS's programs, or None if it is not installed. ``WPS_OFFICE_FOLDER`` can name another one.
    """
    for folder in (os.environ.get('WPS_OFFICE_FOLDER'), *FOLDERS):
        if folder and Path(folder, LIBRARY).is_file() and Path(folder, 'wpp').is_file():
            return folder
    return None


def get_obstacle():
    """
    Why WPS cannot be controlled yet, or None if it can. WPS would not answer then, and OpenLP would wait for it.
    """
    config = ConfigParser(interpolation=None, strict=False, delimiters='=')
    try:
        config.read(Path.home() / CONFIG, encoding='utf-8')
    except (Error, UnicodeDecodeError):
        log.exception('Could not read the settings of WPS Office')
    settings = config['6.0'] if config.has_section('6.0') else {}
    if settings.get(r'common\AcceptedEULA') != 'true':
        return 'its license was not accepted yet: open WPS Presentation once'
    if settings.get(r'wpsoffice\Application%20Settings\AppComponentMode') != 'prome_independ':
        return 'it shows all files in one window: switch it to multi-component mode in its settings'
    return None


class WpsObject:
    """
    An object of WPS, such as a presentation. It has the properties and methods named in
    :data:`~wpsoffice.lib.wpsserver.API`.
    """
    def __init__(self, connection, number, type_name):
        """
        :param connection: The :class:`Connection` it is from.
        :param number: Its number there.
        :param type_name: Its type.
        """
        # Not through __setattr__, which sets WPS's properties
        vars(self).update(_connection=connection, _number=number, _type=type_name)

    def __getattr__(self, name):
        if name in API[self._type]['methods']:
            return lambda *arguments: self._connection.ask(self._number, name, 'call', *arguments)
        if name in API[self._type]['properties']:
            return self._connection.ask(self._number, name, 'get')
        raise AttributeError(f'{self._type}.{name}')

    def __setattr__(self, name, value):
        if len(API[self._type]['properties'].get(name, ())) != 3:
            raise AttributeError(f'{self._type}.{name}')
        self._connection.ask(self._number, name, 'set', value)

    def __call__(self, index):
        """One of a collection, from 1."""
        return self.Item(index)

    def __iter__(self):
        for index in range(1, self.Count + 1):
            yield self.Item(index)

    def __del__(self):
        self._connection.released.append(self._number)


class Connection:
    """
    A running WPS.
    """
    def __init__(self, folder):
        """
        :param folder: The folder with WPS's programs.
        """
        self.released = []
        self.wps_process = None
        # Isolated (-I), so nothing in the current folder or the user's settings for Python gets in the way
        self.process = subprocess.Popen([sys.executable, '-I', str(Path(__file__).with_name('wpsserver.py')), folder],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.application = self._read_answer()

    def _read_answer(self):
        """
        Wait for the answer to a request.
        """
        output, line = self.process.stdout, b''
        # Not readline(), which would wait forever. There is never more than the one line.
        while not line.endswith(b'\n'):
            ready = select.select([output], [], [], TIME_LIMIT)[0]
            part = os.read(output.fileno(), 65536) if ready else b''
            if not part:
                self.close()
                raise WpsError('WPS Office was closed' if ready else 'WPS Office does not answer')
            line += part
        answer = json.loads(line)
        if 'error' in answer:
            raise WpsError(answer['error'])
        self.wps_process = answer.get('process', self.wps_process)
        if 'object' in answer:
            return WpsObject(self, answer['object'], answer['type'])
        return answer['value']

    def ask(self, number, name, action, *arguments):
        """
        Have something done, and return the result.

        :param number: The object's number.
        :param name: The name of a property or method.
        :param action: 'get', 'set', 'call' or 'place'.
        :param arguments: The arguments.
        """
        released, self.released = self.released, []
        try:
            self.process.stdin.write(json.dumps([released, number, name, action, arguments]).encode() + b'\n')
            self.process.stdin.flush()
        except (OSError, ValueError) as error:
            raise WpsError('WPS Office was closed') from error
        return self._read_answer()

    def place_show(self, file_name, *geometry):
        """
        Put a show above other windows, filling a screen. WPS itself ignores being told where to show.

        :param file_name: The name of the file that is shown.
        :param geometry: The left, top, width and height of the screen, or nothing to leave it where it is.
        :return: Whether there is such a show.
        """
        return self.ask(0, file_name, 'place', *geometry)

    def close(self):
        """
        End the connection, and WPS with it: it has no window that the user could close.
        """
        self.process.stdout.close()
        try:
            self.process.stdin.close()
        except OSError:
            pass   # It has ended, with a request that it did not read
        try:
            ended_well = self.process.wait(CLOSING_TIME) == 0
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            ended_well = False
        if not ended_well and self.wps_process is not None:
            try:
                os.kill(self.wps_process, signal.SIGTERM)
            except ProcessLookupError:
                pass
        self.wps_process = None
