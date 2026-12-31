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
Controls WPS Presentation on Linux, for the plugin. It runs as a program of its own: it calls WPS's library directly,
and an error in that would otherwise end OpenLP too. So it uses nothing from OpenLP.

WPS for Linux has no automation that other programs can look up, but it comes with a library with the same objects.
They are COM objects as on Windows: a table of functions, in PowerPoint's order, which is the same in every version.
:data:`API` has the places in that table of what the plugin uses.

It reads a request from each line of its input, and writes the answer to its output, both in JSON:

* A request is ``[released, object, name, action, arguments]``. ``released`` are the objects that are no longer used,
  ``object`` is the number of one, and ``action`` is ``get``, ``set`` or ``call``.
* An answer is ``{"value": ...}``, ``{"object": number, "type": name}`` or ``{"error": text}``.
  The first one, when WPS has started, also has the number of its ``process``.
"""
import ctypes
import ctypes.util
import json
import os
import re
import signal
import sys
import threading
import time
from pathlib import Path

LIBRARY = 'librpcwppapi_wpsqt.so'
QT_LIBRARY = 'libQt5CoreKso.so.5'

# Per type: the name, its place, and what it gives: 'int', 'long', 'float', 'text', None or another type.
API = {
    'Application': {
        'properties': {'Presentations': (7, 'Presentations'), 'Name': (15, 'text'), 'Version': (22, 'text')},
        'methods': {'Quit': (29, None, ())}},
    'Presentations': {
        'properties': {'Count': (9, 'long')},
        'methods': {'Item': (12, 'Presentation', ('variant',)),
                    'Open': (15, 'Presentation', ('text', 'int', 'int', 'int'))}},
    'Presentation': {
        'properties': {'Slides': (17, 'Slides'), 'SlideShowSettings': (21, 'SlideShowSettings'),
                       'FullName': (30, 'text'), 'Name': (31, 'text'), 'SlideShowWindow': (59, 'SlideShowWindow'),
                       'Application': (7, 'Application')},
        'methods': {'Close': (47, None, ())}},
    'Slides': {
        'properties': {'Count': (9, 'long')},
        'methods': {'Item': (12, 'Slide', ('variant',))}},
    'Slide': {
        'properties': {'Shapes': (9, 'Shapes'), 'SlideShowTransition': (11, 'SlideShowTransition'),
                       'SlideIndex': (27, 'long'), 'NotesPage': (33, 'NotesPage')},
        'methods': {'Export': (36, None, ('text', 'text', 'int', 'int'))}},
    'NotesPage': {'properties': {'Shapes': (9, 'Shapes')}, 'methods': {}},
    'SlideShowTransition': {'properties': {'Hidden': (17, 'int')}, 'methods': {}},
    'Shapes': {
        'properties': {'Count': (10, 'long'), 'HasTitle': (26, 'int'), 'Title': (28, 'Shape')},
        'methods': {'Item': (11, 'Shape', ('variant',))}},
    'Shape': {
        'properties': {'TextFrame': (50, 'TextFrame'), 'Type': (54, 'int'),
                       'PlaceholderFormat': (64, 'PlaceholderFormat'), 'HasTextFrame': (73, 'int')},
        'methods': {}},
    'PlaceholderFormat': {'properties': {'Type': (9, 'int')}, 'methods': {}},
    'TextFrame': {'properties': {'HasText': (20, 'int'), 'TextRange': (21, 'TextRange')}, 'methods': {}},
    'TextRange': {'properties': {'Text': (26, 'text')}, 'methods': {}},
    'SlideShowSettings': {
        'properties': {'ShowPresenterView': (32, 'int', 33)},
        'methods': {'Run': (17, 'SlideShowWindow', ())}},
    'SlideShowWindow': {
        'properties': {'View': (9, 'SlideShowView'), 'Left': (12, 'float', 13), 'Top': (14, 'float', 15),
                       'Width': (16, 'float', 17), 'Height': (18, 'float', 19)},
        'methods': {'Activate': (22, None, ())}},
    'SlideShowView': {
        'properties': {'Slide': (10, 'Slide'), 'State': (13, 'int', 14), 'CurrentShowPosition': (37, 'int')},
        'methods': {'Next': (29, None, ()), 'Previous': (30, None, ()), 'GotoSlide': (31, None, ('int', 'int')),
                    'Exit': (35, None, ()), 'GetClickIndex': (39, 'int', ()), 'GetClickCount': (40, 'int', ())}},
}

# What to give for arguments that are left out: 'GotoSlide' starts the slide's animations again
DEFAULTS = {'GotoSlide': [1, True]}

SIMPLE_TYPES = {'int': ctypes.c_int, 'long': ctypes.c_long, 'float': ctypes.c_float}
VT_I4 = 3


class WpsError(Exception):
    """WPS did not do what was asked."""


def call_method(address, place, *arguments):
    """
    Call a function from an object's table, and return its result.

    :param address: The object.
    :param place: Its place in the table.
    :param arguments: Values of ctypes types.
    """
    table = ctypes.cast(address, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    prototype = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, *(type(argument) for argument in arguments))
    return prototype(table[place])(address, *arguments)


class Wps:
    """
    The connection to a WPS Presentation of its own, which it starts.
    """
    def __init__(self, folder):
        """
        :param folder: The folder with WPS's programs and libraries.
        """
        folder = Path(folder)
        # WPS's Qt needs these, which are only found by themselves in WPS's own programs
        for name in ('data', 'uc', 'i18n'):
            for path in folder.glob(f'libicu{name}.so.*'):
                if re.fullmatch(r'libicu\w+\.so\.\d+', path.name):
                    ctypes.CDLL(str(path))
        qt = ctypes.CDLL(str(folder / QT_LIBRARY), mode=ctypes.RTLD_GLOBAL)
        self.library = ctypes.CDLL(str(folder / LIBRARY))
        self.library._XSysAllocString.argtypes = [ctypes.c_void_p]
        self.library._XSysAllocString.restype = ctypes.c_void_p
        self.library._XSysFreeString.argtypes = [ctypes.c_void_p]
        self.library._XSysStringLen.argtypes = [ctypes.c_void_p]
        self.library._XSysStringLen.restype = ctypes.c_uint
        # The library needs an application of WPS's own Qt. All of this has to stay in memory.
        self._application = (ctypes.create_string_buffer(256), ctypes.c_int(1), (ctypes.c_char_p * 2)(b'openlp', None))
        construct = qt._ZN6kso_qt16QCoreApplicationC1ERiPPciPNS_26QPlatformIntegrationConfigE
        construct.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
        construct.restype = None
        construct(self._application[0], ctypes.byref(self._application[1]), self._application[2], 0x050c0c, None)

        client = ctypes.c_void_p()
        self._check(self.library.createWppRpcInstance(ctypes.byref(client)), 'createWppRpcInstance')
        self._check(call_method(client, 5, self._to_text(str(folder / 'wpp'))), 'setProcessPath')
        application = ctypes.c_void_p()
        self._check(call_method(client, 4, ctypes.pointer(application)), 'getWppApplication')
        process_id = ctypes.c_longlong()
        self._check(call_method(client, 7, ctypes.pointer(process_id)), 'getProcessPid')
        self.process_id = process_id.value
        self.objects = {0: (application, 'Application')}
        self.last_number = 0

    @staticmethod
    def _check(result, name):
        if result != 0:
            raise WpsError(f'{name}: 0x{result & 0xffffffff:08x}')

    def _to_text(self, text):
        """A text in WPS's format, which has to be freed."""
        return ctypes.c_void_p(self.library._XSysAllocString(
            ctypes.create_string_buffer(text.encode('utf-16-le') + b'\0\0')))

    def _from_text(self, address):
        """Read a text in WPS's format, and free it."""
        if not address:
            return ''
        text = ctypes.string_at(address, 2 * self.library._XSysStringLen(address)).decode('utf-16-le', 'replace')
        self.library._XSysFreeString(address)
        return text

    def _invoke(self, name, address, place, result_type, arguments):
        """
        Call a function of an object, and return the answer for the plugin.

        :param name: What to call it in errors.
        :param address: The object.
        :param place: The function's place in the object's table.
        :param result_type: What it gives, as in :data:`API`.
        :param arguments: Pairs of a type and a value.
        """
        values, texts = [], []
        for kind, value in arguments:
            if kind == 'text':
                texts.append(self._to_text(value))
                values.append(texts[-1])
            elif kind == 'variant':
                values += [ctypes.c_longlong(VT_I4), ctypes.c_longlong(value)]
            elif kind == 'int':
                # COM's "true" is -1
                values.append(ctypes.c_int(-int(value) if isinstance(value, bool) else value))
            else:
                values.append(SIMPLE_TYPES[kind](value))
        result = SIMPLE_TYPES.get(result_type, ctypes.c_void_p)()
        if result_type is not None:
            values.append(ctypes.pointer(result))
        try:
            self._check(call_method(address, place, *values), name)
        finally:
            for text in texts:
                self.library._XSysFreeString(text)
        if result_type is None or result_type in SIMPLE_TYPES:
            return {'value': result.value}
        if result_type == 'text':
            return {'value': self._from_text(result.value)}
        if not result.value:
            raise WpsError(f'{name}: nothing')
        self.last_number += 1
        self.objects[self.last_number] = (result, result_type)
        return {'object': self.last_number, 'type': result_type}

    def release(self, numbers):
        """
        Forget objects.

        :param numbers: Their numbers.
        """
        for number in numbers:
            address, type_name = self.objects.pop(number)
            # There is one application, which WPS's library gives without counting who uses it
            if type_name != 'Application':
                call_method(address, 2)

    def handle(self, number, name, action, arguments):
        """
        Do what the plugin asks, and return the answer.

        :param number: The object's number.
        :param name: The name of its property or method.
        :param action: 'get', 'set' or 'call'.
        :param arguments: The arguments, or the value to set.
        """
        address, type_name = self.objects[number]
        full_name = f'{type_name}.{name}'
        if action == 'call':
            place, result_type, kinds = API[type_name]['methods'][name]
            arguments = arguments + DEFAULTS.get(name, [])[len(arguments):]
            if len(arguments) != len(kinds):
                raise WpsError(f'{full_name}: {len(kinds)} arguments are needed')
            return self._invoke(full_name, address, place, result_type, list(zip(kinds, arguments)))
        place, result_type, *setter = API[type_name]['properties'][name]
        if action == 'set':
            return self._invoke(full_name, address, setter[0], None, [(result_type, arguments[0])])
        return self._invoke(full_name, address, place, result_type, [])


class Windows:
    """
    The windows of WPS on the screen, which WPS itself does not give. WPS always uses X11, also on Wayland.
    """
    def __init__(self, process_id):
        """
        :param process_id: The process of WPS.
        """
        self.process_id = process_id
        self.x11 = x11 = ctypes.CDLL(ctypes.util.find_library('X11') or 'libX11.so.6')
        for name in ('XOpenDisplay', 'XDefaultRootWindow', 'XInternAtom'):
            getattr(x11, name).restype = ctypes.c_void_p if name == 'XOpenDisplay' else ctypes.c_ulong
        window, pointer = ctypes.c_ulong, ctypes.c_void_p
        x11.XDefaultRootWindow.argtypes = [pointer]
        x11.XInternAtom.argtypes = [pointer, ctypes.c_char_p, ctypes.c_int]
        x11.XQueryTree.argtypes = [pointer, window] + [pointer] * 4
        x11.XGetWindowProperty.argtypes = [pointer, window, window, ctypes.c_long, ctypes.c_long, ctypes.c_int,
                                           window] + [pointer] * 5
        x11.XSendEvent.argtypes = [pointer, window, ctypes.c_int, ctypes.c_long, pointer]
        x11.XRaiseWindow.argtypes = x11.XUnmapWindow.argtypes = [pointer, window]
        x11.XMoveResizeWindow.argtypes = [pointer, window] + [ctypes.c_int] * 4
        x11.XGetGeometry.argtypes = [pointer, window] + [pointer] * 7
        x11.XTranslateCoordinates.argtypes = [pointer, window, window, ctypes.c_int, ctypes.c_int] + [pointer] * 3
        x11.XFree.argtypes = x11.XFlush.argtypes = [pointer]
        # Without this, asking about a window that was just closed would end the program
        self._ignore_errors = ctypes.CFUNCTYPE(ctypes.c_int, pointer, pointer)(lambda display, event: 0)
        x11.XSetErrorHandler(self._ignore_errors)
        self.display = x11.XOpenDisplay(None)
        if not self.display:
            raise WpsError('There is no X11 display')
        self.root = x11.XDefaultRootWindow(self.display)

    def _atom(self, name):
        return self.x11.XInternAtom(self.display, name.encode(), 0)

    def _property(self, window, name):
        """
        A property of a window, as bytes.

        :param window: The window.
        :param name: The property's name.
        """
        actual_type, size, count, left = ctypes.c_ulong(), ctypes.c_int(), ctypes.c_ulong(), ctypes.c_ulong()
        data = ctypes.c_void_p()
        self.x11.XGetWindowProperty(self.display, window, self._atom(name), 0, 1024, 0, 0, ctypes.byref(actual_type),
                                    ctypes.byref(size), ctypes.byref(count), ctypes.byref(left), ctypes.byref(data))
        if not data.value:
            return b''
        # Numbers of 32 bits are given as longs
        item_size = ctypes.sizeof(ctypes.c_long) if size.value == 32 else size.value // 8
        content = ctypes.string_at(data, count.value * item_size)
        self.x11.XFree(data)
        return content

    def _children(self, window):
        root, parent, count = ctypes.c_ulong(), ctypes.c_ulong(), ctypes.c_uint()
        children = ctypes.POINTER(ctypes.c_ulong)()
        self.x11.XQueryTree(self.display, window, ctypes.byref(root), ctypes.byref(parent), ctypes.byref(children),
                            ctypes.byref(count))
        found = children[:count.value] if children else []
        if children:
            self.x11.XFree(children)
        return found

    def find(self, matches):
        """
        A window of WPS, or None.

        :param matches: A function that is given a window's title, and returns whether it is the one.
        """
        # Window managers put a window in one of their own
        for window in [window for outer in self._children(self.root) for window in [outer] + self._children(outer)]:
            process_id = self._property(window, '_NET_WM_PID')
            if process_id and int.from_bytes(process_id, sys.byteorder) == self.process_id and \
                    matches(self._property(window, '_NET_WM_NAME').decode('utf-8', 'replace')):
                return window
        return None

    def _send(self, window, target, message, *values):
        """
        Send a message about a window.

        :param window: The window.
        :param target: The window to send it to: itself, or the root for the window manager.
        :param message: The message's name.
        :param values: Its values.
        """
        class Message(ctypes.Structure):
            _fields_ = [('type', ctypes.c_int), ('serial', ctypes.c_ulong), ('send_event', ctypes.c_int),
                        ('display', ctypes.c_void_p), ('window', ctypes.c_ulong), ('message_type', ctypes.c_ulong),
                        ('format', ctypes.c_int), ('data', ctypes.c_long * 5), ('padding', ctypes.c_long * 12)]
        event = Message(type=33, window=window, message_type=self._atom(message), format=32,
                        data=(ctypes.c_long * 5)(*values))
        # What window managers listen to
        mask = 0 if target == window else 0x180000
        self.x11.XSendEvent(self.display, target, 0, mask, ctypes.byref(event))
        self.x11.XFlush(self.display)

    def close(self, window):
        """
        Close a window, as with the cross in its corner.

        :param window: The window.
        """
        self._send(window, window, 'WM_PROTOCOLS', self._atom('WM_DELETE_WINDOW'), 0)

    def hide(self, window):
        """
        Take a window off the screen. It stays that way until WPS shows it again.

        :param window: The window.
        """
        self.x11.XUnmapWindow(self.display, window)
        self.x11.XFlush(self.display)

    def _set_state(self, window, add, state):
        """
        Have the window manager change a window's state.

        :param window: The window.
        :param add: Whether to add the state or to remove it.
        :param state: The state's name.
        """
        self._send(window, self.root, '_NET_WM_STATE', int(add), self._atom(state), 0, 1)

    def get_geometry(self, window):
        """
        The left, top, width and height of a window on the screen.

        :param window: The window.
        """
        other = ctypes.c_ulong()
        x, y, width, height = ctypes.c_int(), ctypes.c_int(), ctypes.c_uint(), ctypes.c_uint()
        unused = ctypes.c_uint()
        self.x11.XGetGeometry(self.display, window, ctypes.byref(other), ctypes.byref(x), ctypes.byref(y),
                              ctypes.byref(width), ctypes.byref(height), ctypes.byref(unused), ctypes.byref(unused))
        # That is the place in its parent, which can be a window of the window manager
        self.x11.XTranslateCoordinates(self.display, window, self.root, 0, 0, ctypes.byref(x), ctypes.byref(y),
                                       ctypes.byref(other))
        return [x.value, y.value, width.value, height.value]

    def place(self, window, geometry):
        """
        Put a window above other ones, filling a screen. It does not get the focus.

        :param window: The window.
        :param geometry: The left, top, width and height of the screen, or nothing to leave it where it is.
        """
        # The window manager does this in its own time, and can miss a step that comes too soon
        for pause in (.05, .1, .2, .4):
            # OpenLP's screens can be a pixel smaller than the real ones
            if not geometry or all(abs(is_now - wanted) <= 1
                                   for is_now, wanted in zip(self.get_geometry(window), geometry)):
                break
            # A window that fills a screen cannot be moved
            self._set_state(window, False, '_NET_WM_STATE_FULLSCREEN')
            time.sleep(pause)
            self.x11.XMoveResizeWindow(self.display, window, *geometry)
            self.x11.XFlush(self.display)
            time.sleep(pause)
            self._set_state(window, True, '_NET_WM_STATE_FULLSCREEN')
            time.sleep(pause)
        self.x11.XRaiseWindow(self.display, window)
        # Window managers can ignore that from a program that is not in use
        for add in (True, False):
            self._set_state(window, add, '_NET_WM_STATE_ABOVE')


def keep_out_of_sight(process_id):
    """
    Hide what WPS shows besides the show, as it would be on the screen of the audience when a show ends:

    * Its main window. WPS has no way to do that itself on Linux, unlike on Windows.
    * The question whether to make it the default office program, which it asks each time it starts unless it is that
      already. While the question is there WPS does not close files.

    :param process_id: The process of WPS.
    """
    windows = Windows(process_id)
    while True:
        question = windows.find(lambda title: title == 'WPS Office')
        if question:
            windows.close(question)
        main_window = windows.find(lambda title: 'WPS' in title and title != 'WPS Office' and not title.endswith(']'))
        if main_window:
            windows.hide(main_window)
        time.sleep(.25)


def end_process(process_id, seconds=3):
    """
    Wait until WPS has quit, and end it if it does not: it ignores being told to during a show.

    :param process_id: The process of WPS.
    :param seconds: How long to wait.
    """
    status = Path('/proc', str(process_id), 'stat')
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            # After its name in brackets. A process that has ended is a zombie (Z) while its parent did not notice.
            if status.read_text().rpartition(')')[2].split()[0] == 'Z':
                return
        except OSError:
            return
        time.sleep(.05)
    try:
        os.kill(process_id, signal.SIGTERM)
    except ProcessLookupError:
        pass


def main():
    """
    Start WPS, and do what the plugin asks until it closes the input.
    """
    # WPS writes messages to the output that it gets from this program, so keep the real one apart
    answers = os.fdopen(os.dup(1), 'w', encoding='utf-8')
    requests = os.fdopen(os.dup(0), encoding='utf-8')
    nowhere = os.open(os.devnull, os.O_RDWR)
    for number in (0, 1):
        os.dup2(nowhere, number)

    def answer(content):
        answers.write(json.dumps(content) + '\n')
        answers.flush()

    try:
        wps = Wps(sys.argv[1])
        windows = Windows(wps.process_id)
    except (WpsError, OSError, AttributeError) as error:
        answer({'error': f'{type(error).__name__}: {error}'})
        os._exit(1)
    threading.Thread(target=keep_out_of_sight, args=(wps.process_id,), daemon=True).start()
    answer({'object': 0, 'type': 'Application', 'process': wps.process_id})
    for line in requests:
        released, number, name, action, arguments = json.loads(line)
        try:
            wps.release(released)
            if action == 'place':
                window = windows.find(lambda title: title.endswith(f'[{name}]'))
                if window:
                    windows.place(window, arguments)
                answer({'value': bool(window)})
            else:
                answer(wps.handle(number, name, action, arguments))
        except Exception as error:
            answer({'error': str(error) if isinstance(error, WpsError) else f'{type(error).__name__}: {error}'})
    # OpenLP has closed, or crashed. Nobody can see this WPS, so do not leave it behind.
    try:
        wps.handle(0, 'Quit', 'call', [])
    except WpsError:
        pass   # It was told to already, or it has crashed
    end_process(wps.process_id)
    # Not the normal way: that would also clean up WPS's library, which was not made for it
    os._exit(0)


if __name__ == '__main__':
    main()
