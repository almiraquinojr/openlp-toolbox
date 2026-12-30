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
Tests for the WPS controller, with a stand-in for WPS that behaves as WPS Office 12.1 was seen to.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from openlp.core.common.registry import Registry
from openlp.plugins.presentations.lib.presentationcontroller import PresentationList
from wpsoffice.lib import wpscontroller
from wpsoffice.lib.wpscontroller import COM_ERRORS, WpsController

pytestmark = pytest.mark.skipif(not (wpscontroller.is_win() or wpscontroller.is_linux()),
                                reason='WPS is only controlled on Windows and Linux')
only_windows = pytest.mark.skipif(not wpscontroller.is_win(), reason='Only Windows has this')
only_linux = pytest.mark.skipif(not wpscontroller.is_linux(), reason='Only Linux has this')

WPS_COMMAND = r'"C:\Users\me\AppData\Local\Kingsoft\WPS Office\12.1\office6\wps.exe" /prometheus /wpp /Automation'
WPS_AS_POWERPOINT = r'C:\Users\me\AppData\Local\Kingsoft\WPSOFF~1\1210~1.303\office6\wpp.exe /Automation'
POWERPOINT_COMMAND = r'C:\Program Files\Microsoft Office\Root\Office16\POWERPNT.EXE /AUTOMATION'


class FakePresentation:
    """A presentation open in WPS. Every property fails once it is closed, as in WPS."""
    def __init__(self, wps, path, with_window):
        self._wps, self._path, self._with_window = wps, path, with_window
        self._closed = False
        self.show = None

    def _check(self):
        if self._closed:
            raise COM_ERRORS[-1]('closed')

    @property
    def FullName(self):
        self._check()
        return self._path

    @property
    def SlideShowWindow(self):
        self._check()
        if self.show is None:
            raise COM_ERRORS[-1]('no show')
        return self.show

    @property
    def Slides(self):
        self._check()
        return MagicMock(Count=0)

    @property
    def SlideShowSettings(self):
        self._check()
        return SimpleNamespace(Run=self._run)

    def _run(self):
        self.show = SimpleNamespace(View=SimpleNamespace(State=1, Exit=self._end_show))
        return self.show

    def _end_show(self):
        self.show = None
        if not self._with_window:
            self.Close()

    def Close(self):
        self._check()
        self._closed = True
        self._wps.open.remove(self)


class FakePresentations:
    def __init__(self, wps):
        self._wps = wps

    @property
    def Count(self):
        if not self._wps.running:
            raise COM_ERRORS[-1]('WPS is gone')
        return len(self._wps.open)

    def __iter__(self):
        return iter(list(self._wps.open))

    def Open(self, path, read_only, untitled, with_window):
        for presentation in self._wps.open:
            if presentation._path == path:
                return presentation
        self._wps.open.append(FakePresentation(self._wps, path, with_window))
        return self._wps.open[-1]


class FakeWps:
    def __init__(self):
        self.open, self.running, self.Visible = [], True, 0
        self.Presentations = FakePresentations(self)
        self.Quit = MagicMock()


@pytest.fixture
def wps(monkeypatch):
    """The WPS that the controller connects to: through Dispatch on Windows, and a connection of its own on Linux."""
    wps = FakeWps()
    dispatch = MagicMock(side_effect=lambda name: wps)
    wps.dispatch = dispatch
    if wpscontroller.is_linux():
        wps.connection = MagicMock()

        def connect(folder):
            wps.connection.application = dispatch(folder)
            return wps.connection
        monkeypatch.setattr(wpscontroller.wpsclient, 'Connection', connect)
        monkeypatch.setattr(wpscontroller.wpsclient, 'find_wps', lambda: '/wps')
        monkeypatch.setattr(wpscontroller.wpsclient, 'get_obstacle', lambda: None)
        monkeypatch.setattr(wpscontroller, 'is_wayland_compositor', lambda: False)
        return wps
    monkeypatch.setattr('openlp.plugins.presentations.lib.powerpointcontroller.Dispatch', dispatch)
    # OpenLP's own also looks for the show's window on the screen
    monkeypatch.setattr('openlp.plugins.presentations.lib.powerpointcontroller.PowerpointDocument.start_presentation',
                        lambda document: document.presentation.SlideShowSettings.Run())
    return wps


@pytest.fixture
def controller(settings, registry, wps, tmp_path, monkeypatch):
    monkeypatch.setattr('openlp.core.common.applocation.AppLocation.get_section_data_path',
                        lambda section: tmp_path / section)
    registry.register('main_window', MagicMock())
    settings.setValue('presentations/thumbnail_scheme', 'sha256file')
    return WpsController(None)


@pytest.fixture
def deck(tmp_path):
    path = tmp_path / 'Deck.pptx'
    path.write_bytes(b'deck')
    return path


def load(controller, path):
    document = controller.add_document(path)
    assert document.load_presentation() is True
    return document


@pytest.mark.parametrize('command, installed', [
    (POWERPOINT_COMMAND, True), (WPS_AS_POWERPOINT, False), (WPS_COMMAND, False), (None, False)])
def test_wps_is_not_mistaken_for_powerpoint(monkeypatch, command, installed):
    # GIVEN: The program that Windows starts for PowerPoint's name
    monkeypatch.setattr(wpscontroller, 'get_server_command', lambda prog_id: command)

    # WHEN: The plugin looks for PowerPoint
    # THEN: It is only installed when that program is not WPS
    assert wpscontroller.is_powerpoint_installed() is installed


@only_windows
def test_unknown_program_is_not_installed():
    # GIVEN: A name that no program has
    # WHEN: Its program is looked up
    # THEN: There is none
    assert wpscontroller.get_server_command('NoSuchProgram.Application') is None


def test_checking_for_wps_does_not_start_or_quit_it(controller, wps, monkeypatch):
    # GIVEN: A computer with WPS
    monkeypatch.setattr(wpscontroller, 'get_server_command', lambda prog_id: WPS_COMMAND)

    # WHEN: The plugin looks whether it can be used
    # THEN: It can, and it was neither started nor quit
    assert controller.is_available() is True
    wps.dispatch.assert_not_called()
    wps.Quit.assert_not_called()


def test_presentation_survives_the_end_of_its_show(controller, deck):
    """Blanking to the desktop ends the show; unblanking starts it again."""
    # GIVEN: A presentation that is shown
    document = load(controller, deck)
    document.start_presentation()
    assert document.is_active()

    # WHEN: Its show ends
    document.stop_presentation()

    # THEN: It is not active, but still open
    assert not document.is_active()
    assert document.is_loaded()

    # WHEN: The show starts again
    document.start_presentation()

    # THEN: It is active
    assert document.is_active()


def test_closing_the_preview_leaves_the_live_show(controller, wps, deck):
    # GIVEN: The same file in the preview and live, where it is shown
    preview = load(controller, deck)
    live = load(controller, deck)
    live.start_presentation()

    # WHEN: The preview is closed
    preview.close_presentation()

    # THEN: The show goes on
    assert live.is_active()

    # WHEN: Live is closed too
    live.close_presentation()

    # THEN: The file is closed
    assert wps.open == []


def test_closing_live_ends_the_show_and_leaves_the_preview(controller, wps, deck):
    # GIVEN: The same file in the preview and live, where it is shown
    preview = load(controller, deck)
    live = load(controller, deck)
    live.start_presentation()

    # WHEN: Live is closed
    live.close_presentation()

    # THEN: The preview still has the file, without a show
    assert preview.is_loaded()
    assert not preview.is_active()

    # WHEN: The preview is closed too
    preview.close_presentation()

    # THEN: The file is closed
    assert wps.open == []


def test_same_file_live_again(controller, deck):
    """OpenLP starts the new live item before it closes the old one."""
    # GIVEN: A presentation that is shown, and the same file shown again as a new item
    old = load(controller, deck)
    old.start_presentation()
    new = load(controller, deck)
    new.start_presentation()

    # WHEN: The old item is closed
    old.close_presentation()

    # THEN: The new one is still shown
    assert new.is_active()


def test_closing_the_preview_leaves_a_live_show_that_was_loaded_again(controller, deck):
    """OpenLP closes and reloads the same document when the live item is processed again."""
    # GIVEN: The same file in the preview and live, where it was closed, loaded again and shown
    preview = load(controller, deck)
    live = load(controller, deck)
    live.close_presentation()
    live.load_presentation()
    live.start_presentation()

    # WHEN: The preview is closed
    preview.close_presentation()

    # THEN: The show goes on
    assert live.is_active()


def test_show_that_is_being_ended_is_not_active(controller, deck, monkeypatch):
    """OpenLP would report an error, and take a picture of the desktop."""
    # GIVEN: A show that is just ending, for which WPS gives an error
    class EndingWindow:
        class View:
            @property
            def State(self):
                raise COM_ERRORS[-1]('ending')
        View = View()
    document = load(controller, deck)
    document.start_presentation()
    message = MagicMock()
    monkeypatch.setattr(document, 'show_error_msg', message)
    changed = MagicMock()
    Registry().register_function('slidecontroller_live_change', changed)
    document.presentation.show = EndingWindow()

    # WHEN: OpenLP asks for the number of the slide
    document.poll_slidenumber(True, None)

    # THEN: There is no message for the user, and the slide does not change
    message.assert_not_called()
    changed.assert_not_called()


def test_slide_picture_is_used_when_the_show_is_not_on_the_screen(controller, deck, monkeypatch):
    # GIVEN: A presentation with a picture of each slide, at the second one
    now = [100]
    monkeypatch.setattr(wpscontroller.time, 'monotonic', lambda: now[0])
    document = load(controller, deck)
    for number in (1, 2):
        (document.get_thumbnail_folder() / f'slide{number}.png').write_bytes(b'')
    document.ui_slidenumber = 2

    # WHEN: OpenLP asks what to show in the place of the screen
    # THEN: It is the picture of that slide
    assert document.get_picture_instead_of_screen().name == 'slide2.png'

    # WHEN: The show has only just started
    document.start_presentation()

    # THEN: It is still the picture
    assert document.get_picture_instead_of_screen().name == 'slide2.png'

    # WHEN: The show has started a second ago
    now[0] += 1

    # THEN: It is the screen itself
    assert document.get_picture_instead_of_screen() is None

    # WHEN: The show ends
    document.stop_presentation()

    # THEN: It is the picture again
    assert document.get_picture_instead_of_screen().name == 'slide2.png'


def test_document_that_is_loaded_again_can_still_be_found(controller, deck):
    # GIVEN: A presentation that is live, and is closed
    live = load(controller, deck)
    PresentationList().add(live, 'item')
    live.close_presentation()
    PresentationList().remove('item')

    # WHEN: It is loaded again
    live.load_presentation()

    # THEN: OpenLP finds it by the number of its item
    assert PresentationList().get_presentation_by_id('item') is live
    PresentationList().remove('item')


def test_file_the_user_has_open_is_not_closed(controller, wps, deck):
    # GIVEN: A file that the user has open in WPS, also in the preview and live
    wps.Presentations.Open(str(deck), False, False, True)
    preview, live = load(controller, deck), load(controller, deck)
    live.start_presentation()

    # WHEN: Both are closed
    preview.close_presentation()
    live.close_presentation()

    # THEN: The user's file is still open, without a show
    assert len(wps.open) == 1
    assert wps.open[0].show is None

    # WHEN: OpenLP closes
    controller.kill()

    # THEN: The file is open even then, and WPS is not quit
    assert len(wps.open) == 1
    wps.Quit.assert_not_called()


def test_wps_is_quit_when_nobody_uses_it(controller, wps, deck):
    # GIVEN: Two presentations that are open
    load(controller, deck)
    load(controller, deck)

    # WHEN: OpenLP closes
    controller.kill()

    # THEN: Both are closed, and WPS is quit
    assert wps.open == [] and controller.docs == []
    wps.Quit.assert_called_once_with()


@only_windows
def test_wps_window_without_files_is_not_quit(controller, wps, deck):
    # GIVEN: A window of WPS that the user has opened, without a file
    load(controller, deck)
    wps.Visible = -1

    # WHEN: OpenLP closes
    controller.kill()

    # THEN: WPS is not quit
    wps.Quit.assert_not_called()


def test_wps_is_started_again_after_it_was_closed(controller, wps, deck):
    # GIVEN: A presentation, and WPS that the user has closed since
    old = load(controller, deck)
    wps.running = False
    replacement = FakeWps()
    wps.dispatch.side_effect = lambda name: replacement

    # WHEN: Another presentation is loaded
    new = load(controller, deck)

    # THEN: It is open in a new WPS, and the old one is no longer used
    assert len(replacement.open) == 1
    assert old.presentation is None

    # WHEN: It is closed
    new.close_presentation()

    # THEN: Its file is closed
    assert replacement.open == []


def test_file_that_cannot_be_opened(controller, wps, deck):
    # GIVEN: A file that WPS cannot open
    wps.Presentations.Open = MagicMock(side_effect=COM_ERRORS[-1]('damaged'))

    # WHEN: It is loaded
    # THEN: OpenLP is told that it failed
    assert controller.add_document(deck).load_presentation() is False


@only_linux
def test_show_is_placed_on_the_screen_of_openlp(controller, wps, deck):
    # GIVEN: A presentation, and the screen that OpenLP uses
    document = load(controller, deck)
    area = wpscontroller.ScreenList().current.display_geometry

    # WHEN: Its show starts
    document.start_presentation()

    # THEN: The show is put there, as WPS does not do that itself
    wps.connection.place_show.assert_called_once_with('Deck.pptx', area.x(), area.y(), area.width(), area.height())


@only_linux
def test_show_stays_where_wps_puts_it_when_the_user_wants_that(controller, wps, deck, settings):
    # GIVEN: The option to let the program choose the screen
    settings.setValue('presentations/powerpoint control window', True)
    document = load(controller, deck)

    # WHEN: The show starts
    document.start_presentation()

    # THEN: It is only put above other windows
    wps.connection.place_show.assert_called_once_with('Deck.pptx')


@only_linux
def test_slide_picture_is_used_on_wayland(controller, deck, monkeypatch):
    # GIVEN: A show that is on the screen, on Wayland
    monkeypatch.setattr(wpscontroller, 'is_wayland_compositor', lambda: True)
    document = load(controller, deck)
    (document.get_thumbnail_folder() / 'slide1.png').write_bytes(b'')
    document.start_presentation()
    document.shown_at -= 10

    # WHEN: OpenLP asks what to show in the place of the screen
    # THEN: It is the picture of the slide, as a picture of the screen would be black
    assert document.get_picture_instead_of_screen().name == 'slide1.png'


@only_linux
def test_wps_that_is_not_ready_is_not_used(controller, monkeypatch):
    # GIVEN: WPS, of which the license was not accepted
    monkeypatch.setattr(wpscontroller.wpsclient, 'get_obstacle', lambda: 'its license was not accepted yet')

    # WHEN: OpenLP looks whether it can be used
    # THEN: It cannot, as it would not answer
    assert controller.is_available() is False


@only_linux
def test_error_of_wps_is_shown_when_a_show_cannot_start(controller, deck, monkeypatch):
    # GIVEN: A presentation that WPS cannot show
    document = load(controller, deck)
    document.presentation._run = MagicMock(side_effect=COM_ERRORS[-1]('failed'))
    message = MagicMock()
    monkeypatch.setattr('openlp.plugins.presentations.lib.powerpointcontroller.critical_error_message_box', message)

    # WHEN: The show starts
    document.start_presentation()

    # THEN: The user is told
    message.assert_called_once()
