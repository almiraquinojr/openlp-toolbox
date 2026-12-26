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
Tests for the plugin: what happens when an item ends, choosing it, and keeping it in the service file.

They use OpenLP's own service manager and service items. The live controller is a stand-in.
"""
import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt5 import QtCore, QtWidgets

from serviceautomation import serviceautomationplugin
from serviceautomation.serviceautomationplugin import ServiceAutomationPlugin, is_supported
from serviceautomation.lib import countdown as countdowns
from serviceautomation.lib.automationdialog import AutomationDialog
from serviceautomation.lib.countdown import Countdown, format_seconds, get_countdown, replace_time
from serviceautomation.lib.countdowndialog import CountdownDialog
from serviceautomation.lib.ending import Action, Ending, ensure_ending, get_ending, get_start, set_start
from serviceautomation.lib.clock import next_moment, show_time
from openlp.core.common.actions import ActionList
from openlp.core.lib import ItemCapabilities
from openlp.core.lib.plugin import PluginStatus
from openlp.core.lib.serviceitem import ServiceItem, ServiceItemType
from openlp.core.ui import HideMode
from openlp.core.ui.servicemanager import ServiceManager


class LiveController(QtCore.QObject):
    """What the plugin uses of OpenLP's live controller"""
    slidecontroller_changed = QtCore.pyqtSignal()
    is_live = True
    controller_type = 'live'

    def __init__(self):
        super().__init__()
        self.service_item = None
        self.current_hide_mode = None
        self.row = 0
        self.media_info = SimpleNamespace(is_playing=False)
        self.displays = [MagicMock()]
        self.preview_display = MagicMock()
        self.screen_capture = 'old'
        self.play_slides_loop = MagicMock(**{'isChecked.return_value': False})
        self.preview_widget = SimpleNamespace(current_slide_number=lambda: self.row,
                                              slide_count=lambda: len(self.service_item.slides))

    def add_service_manager_item(self, item, row):
        if row >= 0 and item == self.service_item:
            self.go_to(row)
        else:
            self.process_item(item, row)

    def process_item(self, item, row):
        # OpenLP makes a copy too
        self.service_item = copy_of(item)
        self.go_to(max(row, 0))

    def output_has_changed(self):
        self.slidecontroller_changed.emit()

    def replace_service_manager_item(self, item):
        if item == self.service_item:
            self.process_item(item, 0)

    def go_to(self, row):
        self.row = row
        self.slidecontroller_changed.emit()

    def set_hide_mode(self, hide_mode):
        self.current_hide_mode = hide_mode
        self.slidecontroller_changed.emit()


class MediaController(QtCore.QObject):
    """What the plugin uses of OpenLP's media controller"""
    vlc_live_media_stop = QtCore.pyqtSignal()

    def __init__(self, live):
        super().__init__()
        self.live = live
        self.current_media_players = {'live': None}
        self.shown = []
        self.vlc_live_media_stop.connect(self.stop)

    def media_unblank(self, message):
        self.shown.append(message[0])

    def media_play(self, live):
        live.media_info.is_playing = True
        live.set_hide_mode(None)

    def stop(self):
        self.live.media_info.is_playing = False
        self.live.set_hide_mode(HideMode.Blank)


def copy_of(item):
    copied = ServiceItem()
    copied.__dict__.update(item.__dict__)
    return copied


def make_item(title, slides=1, capability=None):
    item = ServiceItem()
    item.title = title
    item.name = 'media' if capability else 'custom'
    item.service_item_type = ServiceItemType.Command if capability else ServiceItemType.Text
    item.slides = [{'title': title, 'text': str(number), 'verse': str(number)} for number in range(slides)]
    item.unique_identifier = title
    item.add_icon()
    if capability:
        item.add_capability(capability)
    item.is_valid = True
    return item


@pytest.fixture
def openlp(settings, state, registry, qtbot, monkeypatch):
    """OpenLP with a service: a video, slides, a welcome image and a presentation, and the plugin."""
    monkeypatch.setattr(serviceautomationplugin, 'get_version', lambda: {'version': '3.1.7'})
    # It has the actions of the test before
    monkeypatch.setattr(ActionList, 'instance', None)
    monkeypatch.setattr(ActionList, 'shortcut_map', {})
    main_window = QtWidgets.QMainWindow()
    qtbot.addWidget(main_window)
    registry.register('main_window', main_window)
    registry.register('preview_controller', MagicMock())
    registry.register('theme_manager', MagicMock(**{'get_theme_names.return_value': ['Red', 'Blue']}))
    live = LiveController()
    registry.register('live_controller', live)
    media = MediaController(live)
    registry.register('media_controller', media)
    for name in ('add_media_suffixes', 'set_modified'):
        monkeypatch.setattr(ServiceManager, name, MagicMock())
    monkeypatch.setattr('openlp.core.ui.servicemanager.AppLocation.get_section_data_path', lambda section: None)
    manager = ServiceManager(main_window)
    manager.setup_ui(manager)
    items = [make_item('Video', capability=ItemCapabilities.RequiresMedia), make_item('Slides', 3),
             make_item('Welcome'), make_item('Talk')]
    items[3].service_item_type = ServiceItemType.Command

    def create_slides(self):
        self._rendered_slides = [{'text': slide['text'].replace('\n', '<br>'), 'chords': slide['text']}
                                 for slide in self.slides]
    monkeypatch.setattr(ServiceItem, '_create_slides', create_slides)
    monkeypatch.setattr(ServiceItem, 'get_frames', lambda self: self.slides)
    monkeypatch.setattr(ServiceItem, 'get_rendered_frame', lambda self, row, clean=False: str(row))
    manager.service_items = [{'service_item': item, 'order': number, 'expanded': False, 'selected': False}
                             for number, item in enumerate(items, start=1)]
    manager.repaint_service_list(0, -1)
    plugin = ServiceAutomationPlugin()
    plugin.initialise()
    yield SimpleNamespace(live=live, media=media, manager=manager, items=items, plugin=plugin, registry=registry)
    if plugin.advancer:
        plugin.countdown_runner.stop()
        plugin.scheduler.stop()
        plugin.advancer.stop()


def choose(item, action, target=None, seconds=0):
    ending = ensure_ending(item)
    ending.action, ending.seconds = action, seconds
    ending.target = ensure_ending(target).id if target else None


def play_to_end(openlp):
    openlp.manager.set_item(0)
    openlp.media.media_play(openlp.live)
    openlp.media.vlc_live_media_stop.emit()


def is_live(openlp, item):
    return openlp.live.service_item.unique_identifier == item.unique_identifier


def pass_time(openlp):
    """Have the time that is running be over"""
    assert openlp.plugin.advancer.timer.isActive()
    openlp.plugin.advancer.timer.stop()
    openlp.plugin.advancer.on_timeout()


@pytest.mark.parametrize('version, supported', [
    ('3.1.7', True), ('3.1.8.dev2', True), ('3.1.6', False), ('3.2.0', False), ('4.0.0', False), (None, False)])
def test_supported_versions(version, supported):
    # GIVEN: A version of OpenLP
    # WHEN: The plugin looks whether it can work with it
    # THEN: Only 3.1.7 and later 3.1.x are supported
    assert is_supported(version) is supported


def test_other_versions_disable_the_plugin(openlp, monkeypatch):
    # GIVEN: Another OpenLP than 3.1.x
    monkeypatch.setattr(serviceautomationplugin, 'get_version', lambda: {'version': '3.2.0'})
    openlp.registry.remove('service_automation_plugin')

    # WHEN: The plugin is made
    # THEN: It is disabled
    assert ServiceAutomationPlugin().status == PluginStatus.Disabled


def test_video_goes_to_chosen_item(openlp, qtbot):
    # GIVEN: A video that goes to another item when it ends
    choose(openlp.items[0], Action.Item, openlp.items[2])

    # WHEN: It ends
    play_to_end(openlp)

    # THEN: That item is live, and the screen is shown
    qtbot.waitUntil(lambda: is_live(openlp, openlp.items[2]), timeout=1000)
    # OpenLP blanked the screen at the end of the video
    assert openlp.live.current_hide_mode is None


def test_video_goes_to_next_item(openlp, qtbot):
    # GIVEN: A video that goes to the next item when it ends
    choose(openlp.items[0], Action.Next)

    # WHEN: It ends
    play_to_end(openlp)

    # THEN: The next item is live
    qtbot.waitUntil(lambda: is_live(openlp, openlp.items[1]), timeout=1000)


def test_next_item_after_moving_it(openlp):
    # GIVEN: A video that goes to the next item, which is moved after that
    choose(openlp.items[0], Action.Next)
    service = openlp.manager.service_items
    service.insert(1, service.pop(2))
    openlp.manager.repaint_service_list(0, -1)

    # WHEN: The video ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: What comes after it now is live
    assert is_live(openlp, openlp.items[2])


def test_next_item_does_not_depend_on_the_selection(openlp):
    # GIVEN: A video that goes to the next item after a wait
    choose(openlp.items[0], Action.Next, seconds=5)

    # WHEN: Another item is selected during the wait
    play_to_end(openlp)
    openlp.manager.repaint_service_list(2, -1)
    pass_time(openlp)

    # THEN: The item after the video is live, not the one after the selection
    assert is_live(openlp, openlp.items[1])


def test_next_item_skips_what_cannot_be_shown(openlp):
    # GIVEN: A video before an item that cannot be shown
    choose(openlp.items[0], Action.Next)
    openlp.items[1].is_valid = False

    # WHEN: The video ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: The item after that one is live
    assert is_live(openlp, openlp.items[2])


def test_next_video_plays(openlp):
    # GIVEN: Two videos after each other
    second = make_item('Second', capability=ItemCapabilities.RequiresMedia)
    openlp.manager.service_items.insert(1, {'service_item': second, 'order': 2, 'expanded': False, 'selected': False})
    openlp.manager.repaint_service_list(0, -1)
    choose(openlp.items[0], Action.Next)

    # WHEN: The first ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: The second is live, and plays
    assert is_live(openlp, second)
    assert openlp.live.media_info.is_playing


def test_video_plays_again(openlp):
    # GIVEN: A video that plays again when it ends
    choose(openlp.items[0], Action.Again)

    # WHEN: It ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: It is live, and plays
    assert is_live(openlp, openlp.items[0]) and openlp.live.media_info.is_playing


@pytest.mark.parametrize('action', [None, Action.Nothing, Action.Blank])
def test_video_without_a_choice(openlp, action):
    # GIVEN: A video without a choice, or with the choice to do nothing
    if action:
        choose(openlp.items[0], action)

    # WHEN: It ends
    play_to_end(openlp)

    # THEN: Nothing is going to happen
    assert not openlp.plugin.advancer.timer.isActive()


def test_looping_video_does_not_end(openlp, settings):
    # GIVEN: A video that goes to the next item, with OpenLP's loop button on
    settings.setValue('media/live loop', True)
    choose(openlp.items[0], Action.Next)

    # WHEN: It gets to its end
    play_to_end(openlp)

    # THEN: Nothing is going to happen, as it goes on
    assert not openlp.plugin.advancer.timer.isActive()


def test_stopping_a_video_by_hand(openlp):
    # GIVEN: A video that goes to the next item when it ends
    choose(openlp.items[0], Action.Next)
    openlp.manager.set_item(0)
    openlp.media.media_play(openlp.live)

    # WHEN: The user stops it
    openlp.media.stop()

    # THEN: Nothing is going to happen
    assert not openlp.plugin.advancer.timer.isActive()


def test_theme_video_is_no_item(openlp):
    # GIVEN: Slides that play in a loop, with a video in their theme
    choose(openlp.items[2], Action.Item, openlp.items[1], seconds=5)
    openlp.manager.set_item(2)
    openlp.live.play_slides_loop.isChecked.return_value = True
    openlp.live.slidecontroller_changed.emit()

    # WHEN: The theme's video ends
    openlp.media.vlc_live_media_stop.emit()

    # THEN: Nothing is going to happen
    assert not openlp.plugin.advancer.timer.isActive()


@pytest.mark.parametrize('change', [
    lambda openlp: openlp.manager.set_item(3),
    lambda openlp: openlp.media.media_play(openlp.live),
])
def test_user_is_faster_than_the_wait(openlp, change):
    # GIVEN: A video that has ended, and goes on after a wait
    choose(openlp.items[0], Action.Next, seconds=5)
    play_to_end(openlp)
    assert openlp.plugin.advancer.timer.isActive()

    # WHEN: The user does something else during the wait
    change(openlp)

    # THEN: Nothing is going to happen any more
    assert not openlp.plugin.advancer.timer.isActive()


def test_removed_target(openlp):
    # GIVEN: A video that goes to another item when it ends
    choose(openlp.items[0], Action.Item, openlp.items[2])

    # WHEN: That item is removed from the service
    del openlp.manager.service_items[2]
    openlp.manager.repaint_service_list(0, -1)

    # THEN: The list says so
    assert 'removed' in openlp.manager.service_manager_list.topLevelItem(0).text(0)

    # WHEN: The video ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: It stays live
    assert is_live(openlp, openlp.items[0])


def test_last_item_has_no_next(openlp):
    # GIVEN: A video that goes to the next item, but is the last one
    del openlp.manager.service_items[1:]
    openlp.manager.repaint_service_list(0, -1)
    choose(openlp.items[0], Action.Next)

    # WHEN: It ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: It stays live
    assert is_live(openlp, openlp.items[0])


def test_slides_end_after_the_last_one(openlp):
    # GIVEN: Slides that go to the next item after 7 seconds on the last one
    timer = openlp.plugin.advancer.timer
    choose(openlp.items[1], Action.Next, seconds=7)
    openlp.manager.set_item(1)

    # WHEN: A slide before the last is shown
    openlp.live.go_to(1)

    # THEN: Nothing is going to happen
    assert not timer.isActive()

    # WHEN: The last slide is shown
    openlp.live.go_to(2)

    # THEN: The time runs
    assert timer.isActive() and timer.interval() == 7000

    # WHEN: The user goes back
    openlp.live.go_to(1)

    # THEN: The time is stopped
    assert not timer.isActive()

    # WHEN: The last slide is shown for its whole time
    openlp.live.go_to(2)
    pass_time(openlp)

    # THEN: The next item is live
    assert is_live(openlp, openlp.items[2])


def test_last_slide_again_does_not_start_the_time_over(openlp, qtbot):
    # GIVEN: A last slide of which the time runs
    # OpenLP selects the last slide again and again after "Play Slides to End"
    choose(openlp.items[2], Action.Theme, seconds=5)
    openlp.manager.set_item(2)
    timer = openlp.plugin.advancer.timer
    qtbot.wait(60)
    remaining = timer.remainingTime()

    # WHEN: OpenLP selects it again
    openlp.live.go_to(0)

    # THEN: The time runs on
    assert timer.remainingTime() <= remaining


def test_blanking_holds_the_slides(openlp):
    # GIVEN: A last slide of which the time runs
    choose(openlp.items[2], Action.Next, seconds=5)
    openlp.manager.set_item(2)

    # WHEN: The screen is blanked
    openlp.live.set_hide_mode(HideMode.Blank)

    # THEN: The time is stopped
    assert not openlp.plugin.advancer.timer.isActive()

    # WHEN: The screen is shown
    openlp.live.set_hide_mode(None)

    # THEN: The time runs again
    assert openlp.plugin.advancer.timer.isActive()


@pytest.mark.parametrize('action, hide_mode', [(Action.Blank, HideMode.Blank), (Action.Theme, HideMode.Theme)])
def test_slides_hide(openlp, action, hide_mode):
    # GIVEN: Slides that hide the screen when they end
    choose(openlp.items[2], action, seconds=5)
    openlp.manager.set_item(2)

    # WHEN: They end
    pass_time(openlp)

    # THEN: The screen is hidden in the chosen way, and nothing else is going to happen
    assert openlp.live.current_hide_mode == hide_mode
    assert not openlp.plugin.advancer.timer.isActive()


def test_item_that_is_not_in_the_service(openlp):
    # GIVEN: An item that is not in the service
    item = make_item('From the library')

    # WHEN: It goes live
    openlp.live.add_service_manager_item(item, 0)

    # THEN: Nothing is going to happen
    assert not openlp.plugin.advancer.timer.isActive()


def test_edited_live_item_with_a_theme(openlp):
    # GIVEN: An item with a theme that is live, and edited since
    choose(openlp.items[2], Action.Theme, seconds=5)
    openlp.items[2].theme = 'my_theme'
    openlp.manager.set_item(2)
    edited = make_item('Welcome!')
    edited.merge(openlp.items[2])
    openlp.manager.service_items[2]['service_item'] = edited
    assert edited.unique_identifier != openlp.live.service_item.unique_identifier

    # WHEN: The plugin looks for the live item in the service
    # THEN: It is the edited one, although that has another identifier
    assert openlp.plugin.advancer.find_live_item() == 2


def test_dialog(openlp, qtbot):
    # GIVEN: The window for a video without a choice
    video, slides, welcome, talk = openlp.items
    dialog = AutomationDialog(None, openlp.items, 0, 5)
    qtbot.addWidget(dialog)

    # THEN: It does nothing yet, and only offers what a video can do
    assert dialog.buttons[Action.Nothing].isChecked() and not dialog.seconds_spin_box.isEnabled()
    assert set(dialog.buttons) == {Action.Nothing, Action.Next, Action.Item, Action.Again}

    # WHEN: An item to go to is chosen, with a wait
    dialog.item_combo_box.setCurrentIndex(1)
    dialog.item_combo_box.activated.emit(1)
    assert dialog.buttons[Action.Item].isChecked() and dialog.seconds_spin_box.isEnabled()
    dialog.seconds_spin_box.setValue(3)
    dialog.accept()

    # THEN: The video goes to that item after that wait
    ending = get_ending(video)
    assert (ending.action, ending.target, ending.seconds) == (Action.Item, get_ending(welcome).id, 3)

    # WHEN: The window is opened again
    again = AutomationDialog(None, openlp.items, 0, 5)
    qtbot.addWidget(again)

    # THEN: It shows the same choice
    assert again.item_combo_box.currentData() is welcome
    assert again.buttons[Action.Item].isChecked() and again.seconds_spin_box.value() == 3


def test_dialog_for_slides(openlp, qtbot):
    # GIVEN: An item with slides
    # WHEN: Its window opens
    dialog = AutomationDialog(None, openlp.items, 1, 8)
    qtbot.addWidget(dialog)

    # THEN: It only offers what slides can do, after 8 seconds and at least 1
    assert set(dialog.buttons) == {Action.Nothing, Action.Next, Action.Item, Action.Blank, Action.Theme}
    assert dialog.seconds_spin_box.value() == 8 and dialog.seconds_spin_box.minimum() == 1


def test_dialog_keeps_both_choices(openlp, qtbot):
    # GIVEN: The window for a video
    video = openlp.items[0]
    dialog = AutomationDialog(None, openlp.items, 0, 5)
    qtbot.addWidget(dialog)

    # WHEN: A time to start and an action for the end are chosen
    dialog.check_box.setChecked(True)
    dialog.time_edit.setTime(QtCore.QTime(9, 55))
    dialog.buttons[Action.Next].setChecked(True)
    dialog.accept()

    # THEN: The video has both, and the window shows them the next time
    assert get_start(video) == '09:55' and get_ending(video).action == Action.Next
    again = AutomationDialog(None, openlp.items, 0, 5)
    qtbot.addWidget(again)
    assert again.check_box.isChecked() and again.buttons[Action.Next].isChecked()

    # WHEN: The time is taken away
    again.check_box.setChecked(False)
    again.accept()

    # THEN: The action is still there
    assert get_start(video) is None and get_ending(video).action == Action.Next


def test_dialog_when_the_item_to_go_to_was_removed(openlp, qtbot):
    # GIVEN: A video that goes to an item that is no longer in the service
    video = openlp.items[0]
    setattr(video, 'auto_advance', Ending(action=Action.Item, target='gone'))

    # WHEN: Its window opens
    dialog = AutomationDialog(None, openlp.items, 0, 5)
    qtbot.addWidget(dialog)

    # THEN: No item is chosen
    assert dialog.item_combo_box.currentData() is None

    # WHEN: Something else is changed
    dialog.check_box.setChecked(True)
    dialog.accept()

    # THEN: The video keeps the item, which may come back
    assert (get_ending(video).action, get_ending(video).target) == (Action.Item, 'gone')


def test_menu(openlp, monkeypatch):
    # GIVEN: A service list with an item of every kind
    manager, action = openlp.manager, openlp.plugin.service_list.action

    # WHEN: The menu of each opens
    for position in range(4):
        manager.repaint_service_list(position, -1)
        manager.menu.aboutToShow.emit()

        # THEN: It has the action of the plugin
        assert action.isVisible()

    # WHEN: The user chooses to go to the next item
    def answer(dialog):
        dialog.buttons[Action.Next].setChecked(True)
        dialog.accept()
        return True
    monkeypatch.setattr(AutomationDialog, 'exec', answer)
    manager.repaint_service_list(0, -1)
    action.trigger()

    # THEN: The list shows it, and the service has changed
    assert manager.service_manager_list.topLevelItem(0).text(0) == 'Video  \u2192 next'
    manager.set_modified.assert_called()


def test_switching_the_plugin_off_and_on(openlp):
    # GIVEN: A video that goes to the next item when it ends
    choose(openlp.items[0], Action.Next)

    # WHEN: The plugin is switched off
    openlp.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: The list is OpenLP's own again, and the video does nothing when it ends
    row = openlp.manager.service_manager_list.topLevelItem(0)
    assert row.text(0) == 'Video'
    assert '_repaint_service_list' not in vars(openlp.manager)
    play_to_end(openlp)
    assert is_live(openlp, openlp.items[0])

    # WHEN: A choice is saved while the plugin is off
    # Saving still keeps it
    choose(openlp.items[1], Action.Next)

    # THEN: The service file still has it
    assert openlp.items[1].get_service_repr(False)['header']['auto_advance']['action'] == Action.Next

    # WHEN: The plugin is switched on again
    openlp.plugin.toggle_status(PluginStatus.Active)

    # THEN: The list shows the choice, and the video goes on when it ends
    assert 'next' in openlp.manager.service_manager_list.topLevelItem(0).text(0)
    play_to_end(openlp)
    assert openlp.plugin.advancer.timer.isActive()


def test_service_file(openlp):
    # GIVEN: An item that goes to another one after 4 seconds
    choose(openlp.items[1], Action.Item, openlp.items[2], seconds=4)

    # WHEN: Both are saved in a service file, and loaded again
    loaded = []
    for item in openlp.items[1:3]:
        loaded.append(ServiceItem())
        loaded[-1].set_from_service({'serviceitem': json.loads(json.dumps(item.get_service_repr(True)))}, version=3)

    # THEN: The choice is the same, and still for that item
    assert get_ending(loaded[0]).to_dict() == get_ending(openlp.items[1]).to_dict()
    assert get_ending(loaded[0]).target == get_ending(loaded[1]).id


def test_service_file_without_the_plugin(openlp):
    # GIVEN: An item without a choice
    data = openlp.items[1].get_service_repr(True)

    # THEN: Nothing is added to the service file
    assert 'auto_advance' not in data['header']

    # WHEN: It is loaded again
    item = ServiceItem()
    item.set_from_service({'serviceitem': json.loads(json.dumps(data))}, version=3)

    # THEN: It has no choice
    assert get_ending(item) is None


@pytest.mark.parametrize('data', [None, 'x', [], {}, {'id': 3}])
def test_useless_data_in_a_service_file(data):
    # GIVEN: Data in a service file that is not the plugin's
    # WHEN: It is read
    # THEN: There is no choice
    assert Ending.from_dict(data) is None


def test_wrong_data_in_a_service_file():
    # GIVEN: Data with values of the wrong kind and size
    # WHEN: It is read
    ending = Ending.from_dict({'id': 'a', 'action': ['x'], 'target': 5, 'seconds': 10 ** 9})

    # THEN: It does nothing at the end, and the number is within its limits
    assert ending.to_dict() == {'id': 'a', 'action': Action.Nothing, 'target': None, 'seconds': 3600}


class Clock:
    """The time for the schedule. Its own timer does not run, so that only ``at()`` looks at the clock."""
    def __init__(self, openlp, time):
        self.scheduler = openlp.plugin.scheduler
        self.scheduler.timer.stop()
        self.scheduler.now = lambda: self.time
        self.time = self.scheduler.last = self.read(time)

    @staticmethod
    def read(time):
        return datetime.fromisoformat(f'2026-12-27 {time}')

    def at(self, time):
        self.time = time if isinstance(time, datetime) else self.read(time)
        self.scheduler.on_tick()

    def is_announcing(self):
        return not self.scheduler.notice.isHidden()


def test_item_starts_at_its_time(openlp):
    # GIVEN: An item that starts at 09:55
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:00:00')

    # WHEN: It is a second before that
    clock.at('09:54:59')

    # THEN: Nothing is live
    assert openlp.live.service_item is None

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The item is live
    assert is_live(openlp, openlp.items[2])

    # WHEN: Another item goes live, and a second passes
    # Only once
    openlp.manager.set_item(1)
    clock.at('09:55:01')

    # THEN: The item does not start again
    assert is_live(openlp, openlp.items[1])


def test_video_starts_at_its_time(openlp):
    # GIVEN: A video that starts at 09:55, and another item that is live
    set_start(openlp.items[0], '09:55')
    clock = Clock(openlp, '09:54:59')
    openlp.manager.set_item(1)

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The video is live, and plays
    assert is_live(openlp, openlp.items[0]) and openlp.live.media_info.is_playing


def test_schedule_ends_a_loop_and_shows_the_screen(openlp):
    # GIVEN: Slides that play in a loop on a blank screen, and an item that starts at 09:55
    openlp.live.play_slides_loop.isChecked.return_value = True
    openlp.manager.set_item(1)
    openlp.live.set_hide_mode(HideMode.Blank)
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:54:59')

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The item is live, and the screen is shown
    assert is_live(openlp, openlp.items[2]) and openlp.live.current_hide_mode is None


def test_schedule_cancels_a_wait(openlp):
    # GIVEN: A video that goes on after a long wait, and an item that starts at 09:55
    choose(openlp.items[0], Action.Next, seconds=600)
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:54:59')

    # WHEN: The video ends, and it is that time during the wait
    play_to_end(openlp)
    clock.at('09:55:00')

    # THEN: The item is live, and the wait is over
    assert is_live(openlp, openlp.items[2]) and not openlp.plugin.advancer.timer.isActive()


def test_notice(openlp):
    # GIVEN: An item that starts at 09:55
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:00:00')

    # WHEN: It is more than a minute before that
    clock.at('09:53:59')

    # THEN: There is no notice
    assert not clock.is_announcing()

    # WHEN: It is a minute before that
    clock.at('09:54:00')

    # THEN: The notice says how long it takes
    assert clock.is_announcing() and '60 s' in clock.scheduler.notice.label.text()

    # WHEN: It is 10 seconds before that
    clock.at('09:54:50')

    # THEN: The notice has the time that is left, and the name of the item
    assert '"Welcome"' in clock.scheduler.notice.label.text() and '11 s' in clock.scheduler.notice.label.text()

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The notice is gone
    assert not clock.is_announcing()


def test_cancelling(openlp):
    # GIVEN: A notice of an item that starts at 09:55
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:54:00')
    clock.at('09:54:30')

    # WHEN: The user chooses not to start it
    clock.scheduler.notice.cancel_button.click()

    # THEN: The notice is gone and stays away, and the item does not start
    assert not clock.is_announcing()
    clock.at('09:54:31')
    assert not clock.is_announcing()
    clock.at('09:55:00')
    assert openlp.live.service_item is None

    # WHEN: It is the same time on the next day
    # Only this time
    clock.at(clock.read('09:54:59') + timedelta(days=1))
    clock.at(clock.read('09:55:00') + timedelta(days=1))

    # THEN: The item starts
    assert is_live(openlp, openlp.items[2])


def test_time_that_is_over(openlp):
    # GIVEN: An item that starts at 09:55, when it is a second later
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:55:01')

    # WHEN: A minute passes
    clock.at('09:56:00')

    # THEN: Nothing starts or is announced
    assert openlp.live.service_item is None and not clock.is_announcing()


def test_computer_that_slept(openlp):
    # GIVEN: An item that starts at 09:55
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:00:00')

    # WHEN: The computer sleeps from before that time until long after it
    clock.at('10:30:00')

    # THEN: Nothing starts
    assert openlp.live.service_item is None


def test_clock_that_is_set_back(openlp):
    # GIVEN: An item that starts at 09:55, when it is 10:30
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '10:30:00')

    # WHEN: The clock is set back to just before that time
    clock.at('09:54:59')

    # THEN: Nothing starts yet
    assert openlp.live.service_item is None

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The item is live
    assert is_live(openlp, openlp.items[2])


def test_midnight(openlp):
    # GIVEN: An item that starts at midnight
    set_start(openlp.items[2], '00:00')
    clock = Clock(openlp, '23:59:30')

    # WHEN: It is a second before that
    clock.at('23:59:59')

    # THEN: It is announced
    assert clock.is_announcing()

    # WHEN: It is midnight
    clock.at(clock.read('00:00:00') + timedelta(days=1))

    # THEN: The item is live
    assert is_live(openlp, openlp.items[2])


def test_items_with_the_same_time(openlp):
    # GIVEN: Two items that start at 09:55
    set_start(openlp.items[1], '09:55')
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:54:59')

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The first one is live
    assert is_live(openlp, openlp.items[1])


def test_scheduled_item_that_cannot_be_shown(openlp):
    # GIVEN: An item that starts at 09:55, but cannot be shown
    set_start(openlp.items[2], '09:55')
    openlp.items[2].is_valid = False
    clock = Clock(openlp, '09:54:59')

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: Nothing is live
    assert openlp.live.service_item is None


@pytest.mark.parametrize('is_playing', [True, False])
def test_item_that_is_live_already(openlp, is_playing):
    # GIVEN: A video that starts at 09:55, but is live already, playing or not
    set_start(openlp.items[0], '09:55')
    clock = Clock(openlp, '09:54:59')
    openlp.manager.set_item(0)
    openlp.live.media_info.is_playing = is_playing
    before = openlp.live.service_item

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: It is not started over, but plays
    # It is not started over, but plays
    assert openlp.live.service_item is before and openlp.live.media_info.is_playing


def test_next_moment():
    # GIVEN: Five to ten on the last day of the year
    now = datetime(2026, 12, 31, 9, 55)

    # WHEN: The next moment of a time is asked for
    # THEN: It is today for a later time, and tomorrow for the time it is now
    assert next_moment('09:56', now) == datetime(2026, 12, 31, 9, 56)
    assert next_moment('09:55', now) == datetime(2027, 1, 1, 9, 55)


def test_start_dialog(openlp, qtbot, monkeypatch):
    # GIVEN: The window for a presentation
    manager, item = openlp.manager, openlp.items[3]
    dialog = AutomationDialog(None, openlp.items, 3, 5)
    qtbot.addWidget(dialog)

    # THEN: It offers a time, but no action for the end, which OpenLP is not told of
    assert dialog.time_edit.time().minute() % 5 == 0 and not dialog.time_edit.isEnabled()
    # OpenLP is not told when a presentation ends
    assert not dialog.buttons

    # WHEN: The window is closed without a choice
    dialog.accept()

    # THEN: The item has none
    assert get_start(item) is None and get_ending(item) is None

    # WHEN: A time is chosen from the menu
    def answer(dialog):
        dialog.check_box.setChecked(True)
        dialog.time_edit.setTime(QtCore.QTime(9, 55))
        assert dialog.time_edit.isEnabled() and ' h ' in dialog.hint_label.text()
        dialog.accept()
        return True
    monkeypatch.setattr(AutomationDialog, 'exec', answer)
    manager.repaint_service_list(3, -1)
    manager.menu.aboutToShow.emit()
    assert openlp.plugin.service_list.action.isVisible()
    openlp.plugin.service_list.action.trigger()

    # THEN: The item has that time, and the list shows it
    assert get_start(item) == '09:55'
    assert manager.service_manager_list.topLevelItem(3).text(0) == f'{show_time("09:55")}  Talk'

    # WHEN: An item has both a time and an action for the end
    choose(openlp.items[0], Action.Next)
    set_start(openlp.items[0], '10:00')
    manager.repaint_service_list(0, -1)

    # THEN: The list shows both
    assert manager.service_manager_list.topLevelItem(0).text(0) == f'{show_time("10:00")}  Video  \u2192 next'


def test_start_in_a_service_file(openlp):
    # GIVEN: An item that starts at 09:55
    set_start(openlp.items[1], '09:55')

    # WHEN: It is saved in a service file, and loaded again
    data = json.loads(json.dumps(openlp.items[1].get_service_repr(True)))
    item = ServiceItem()
    item.set_from_service({'serviceitem': data}, version=3)

    # THEN: It has the same time
    assert get_start(item) == '09:55'

    # WHEN: The loaded item is edited
    edited = make_item('Edited')
    edited.merge(item)

    # THEN: The edited one has the time too
    assert get_start(edited) == '09:55'


@pytest.mark.parametrize('start', ['24:00', '9:55', '09:60', '09:55\n', 'x', 955, None, ['09:55']])
def test_wrong_start_in_a_service_file(start):
    # GIVEN: A new item
    item = ServiceItem()

    # WHEN: It gets something that is not a time from a service file
    set_start(item, start)

    # THEN: It has no time
    assert get_start(item) is None


def test_switching_off_stops_the_schedule(openlp):
    # GIVEN: The plugin, switched on
    scheduler = openlp.plugin.scheduler

    # WHEN: It is switched off
    openlp.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: Nothing looks at the clock, and there is no notice
    assert not scheduler.timer.isActive() and scheduler.notice is None and openlp.plugin.scheduler is None

    # WHEN: It is switched on again
    openlp.plugin.toggle_status(PluginStatus.Active)

    # THEN: The clock is looked at again
    assert openlp.plugin.scheduler.timer.isActive()


class CountdownClock:
    """The time for a countdown, which is live from 09:55. Its own timer does not run."""
    def __init__(self, openlp, countdown, time='09:55:00'):
        self.openlp = openlp
        self.runner = openlp.plugin.countdown_runner
        self.runner.now = lambda: self.time
        self.time = Clock.read(time)
        self.item = countdowns.make_item(countdown)
        openlp.manager.service_items.insert(
            0, {'service_item': self.item, 'order': 1, 'expanded': False, 'selected': False})
        openlp.manager.repaint_service_list(0, -1)

    def go_live(self):
        self.openlp.manager.set_item(0)
        self.runner.timer.setInterval(10 ** 6)

    def at(self, time):
        self.time = Clock.read(time)
        self.runner.on_tick()

    def shown(self):
        """What the display was told last"""
        script = self.openlp.live.displays[0]._run_javascript.call_args.args[0]
        return json.loads(script[script.rindex('(') + 1:-1])


def test_countdown_of_a_time(openlp):
    # GIVEN: A countdown of 5 minutes
    clock = CountdownClock(openlp, Countdown('We start in', 300))

    # THEN: The slide in the service has the whole time
    assert clock.item.slides[0]['text'] == 'We start in\n05:00'

    # WHEN: It goes live, and a second passes
    clock.go_live()
    clock.at('09:55:00.500000')
    clock.at('09:55:01')

    # THEN: A second less is shown
    assert clock.shown() == '04:59'

    # WHEN: Less than a second is left
    clock.at('09:59:59.100000')

    # THEN: It still shows a second
    assert clock.shown() == '00:01'

    # WHEN: The time is over
    clock.at('10:00:00')

    # THEN: It stays at zero
    assert clock.shown() == '00:00' and not clock.runner.timer.isActive()


def test_countdown_until_a_time_of_the_day(openlp):
    # GIVEN: A countdown until 11:00
    clock = CountdownClock(openlp, Countdown('', until='11:00'))

    # THEN: The slide in the service has no time, as that depends on when it goes live
    assert clock.item.slides[0]['text'] == '--:--'

    # WHEN: It goes live
    clock.go_live()

    # THEN: The time until then is shown
    assert clock.shown() == '1:05:00'

    # WHEN: It is 10:30
    clock.at('10:30:00')

    # THEN: Half an hour is shown
    assert clock.shown() == '30:00'


def test_countdown_only_tells_when_the_time_changes(openlp):
    # GIVEN: A countdown that is live
    clock = CountdownClock(openlp, Countdown('', 300))
    clock.go_live()
    clock.at('09:55:01')
    display = openlp.live.displays[0]._run_javascript
    count = display.call_count

    # WHEN: Parts of a second pass
    clock.at('09:55:01.300000')
    clock.at('09:55:01.900000')

    # THEN: The display is told nothing, as it would show the same
    assert display.call_count == count


def test_stage_view_gets_the_time(openlp):
    # GIVEN: A countdown of 5 minutes
    clock = CountdownClock(openlp, Countdown('We start in', 300))

    # WHEN: It goes live, and a second passes
    clock.go_live()
    clock.at('09:55:01')

    # THEN: The live item, which the stage view shows, has the time that is left, and the one in the service the whole
    # time
    live_item = openlp.live.service_item
    assert live_item.slides[0]['text'] == 'We start in\n04:59'
    assert live_item.rendered_slides[0]['text'] == 'We start in<br>04:59'
    assert openlp.live.screen_capture is None
    # The service still has the whole time
    assert clock.item.slides[0]['text'] == 'We start in\n05:00'
    assert clock.item.rendered_slides[0]['text'] == 'We start in<br>05:00'


def test_countdown_goes_on_at_zero(openlp):
    # GIVEN: A countdown that goes to another item when it ends
    clock = CountdownClock(openlp, Countdown('', 300))
    choose(clock.item, Action.Item, openlp.items[2])
    clock.go_live()

    # WHEN: There is a second left
    clock.at('09:59:59')

    # THEN: Nothing is going to happen yet
    assert not openlp.plugin.advancer.timer.isActive()

    # WHEN: The time is over
    clock.at('10:00:00')
    pass_time(openlp)

    # THEN: The other item is live
    assert is_live(openlp, openlp.items[2]) and not clock.runner.timer.isActive()


def test_countdown_that_is_over_already_goes_on(openlp, qtbot):
    # GIVEN: A countdown until a time that is over, which goes to the next item
    clock = CountdownClock(openlp, Countdown('', until='09:50'))
    choose(clock.item, Action.Next)

    # WHEN: It goes live
    clock.go_live()

    # THEN: It shows zero, and the next item is live soon after
    assert clock.shown() == '00:00'
    qtbot.waitUntil(lambda: is_live(openlp, openlp.items[0]), timeout=1000)


def test_blanking_holds_a_countdown_at_zero(openlp):
    # GIVEN: A countdown that goes to the next item, on a blank screen
    clock = CountdownClock(openlp, Countdown('', 300))
    choose(clock.item, Action.Next)
    clock.go_live()
    openlp.live.set_hide_mode(HideMode.Blank)

    # WHEN: The time is over
    clock.at('10:00:00')

    # THEN: It does not go on
    assert not openlp.plugin.advancer.timer.isActive()

    # WHEN: The screen is shown
    openlp.live.set_hide_mode(None)

    # THEN: It goes on
    assert openlp.plugin.advancer.timer.isActive()


def test_countdown_starts_again(openlp):
    # GIVEN: A countdown that is live, and is halfway
    clock = CountdownClock(openlp, Countdown('', 300))
    clock.go_live()
    clock.at('09:57:00')

    # WHEN: Another item goes live
    openlp.manager.set_item(1)

    # THEN: The countdown is stopped
    assert clock.runner.item is None and not clock.runner.timer.isActive()

    # WHEN: It goes live again
    clock.go_live()
    clock.at('09:57:01')

    # THEN: It starts with the whole time
    assert clock.shown() == '04:59'


@pytest.mark.parametrize('now, end', [
    ('09:00:00', '2026-12-27 10:00'), ('10:00:00', '2026-12-27 10:00'), ('10:20:00', '2026-12-27 10:00'),
    ('23:00:00', '2026-12-28 10:00')])
def test_end_of_a_countdown_to_a_time(now, end):
    # GIVEN: A countdown until 10:00, and the time it is now
    # WHEN: The moment it ends is asked for
    # THEN: It is the 10:00 that is closest
    assert Countdown(until='10:00').end(Clock.read(now)) == datetime.fromisoformat(end)


@pytest.mark.parametrize('seconds, text', [(0, '00:00'), (59, '00:59'), (300, '05:00'), (3600, '1:00:00')])
def test_format_seconds(seconds, text):
    # GIVEN: A number of seconds
    # WHEN: It is written as a time
    # THEN: Hours are only there when they are needed
    assert format_seconds(seconds) == text


def test_replace_time():
    # GIVEN: A text with a time of its own above the time that is left
    # WHEN: The time that is left is replaced
    # THEN: The user's own time is not
    assert replace_time('At 05:00<br>05:00', '05:00', '04:59') == 'At 05:00<br>04:59'


def test_countdown_dialog(openlp, qtbot):
    # GIVEN: The window for a new countdown
    dialog = CountdownDialog(None, ['Red', 'Blue'])
    qtbot.addWidget(dialog)
    ok = dialog.button_box.button(QtWidgets.QDialogButtonBox.Ok)

    # THEN: It is until a time of the day
    assert dialog.countdown().until and dialog.time_edit.isEnabled() and not dialog.minutes_spin_box.isEnabled()

    # WHEN: A number of minutes is chosen
    dialog.for_button.setChecked(True)

    # THEN: It is for 5 minutes, unless another number is chosen
    assert dialog.countdown().to_dict() == {'text': 'We start in', 'seconds': 300, 'until': None}

    # WHEN: The number is zero
    dialog.minutes_spin_box.setValue(0)

    # THEN: That cannot be chosen
    assert not ok.isEnabled()

    # WHEN: Seconds are added
    dialog.seconds_spin_box.setValue(30)

    # THEN: It can
    assert ok.isEnabled() and dialog.countdown().seconds == 30

    # WHEN: The window opens for a countdown that exists
    again = CountdownDialog(None, ['Red', 'Blue'], Countdown('Soon', 90))
    qtbot.addWidget(again)

    # THEN: It shows its text and time
    assert again.countdown().to_dict() == {'text': 'Soon', 'seconds': 90, 'until': None}


def test_adding_and_editing_a_countdown(openlp, monkeypatch):
    # GIVEN: The window for a countdown, in which the user chooses a number of minutes
    manager, service_list = openlp.manager, openlp.plugin.service_list

    def answer(dialog):
        dialog.for_button.setChecked(True)
        dialog.minutes_spin_box.setValue(answer.minutes)
        dialog.accept()
        return True
    answer.minutes = 3
    monkeypatch.setattr(CountdownDialog, 'exec', answer)
    monkeypatch.setattr(ServiceItem, 'render_text_items', lambda self: None)

    # WHEN: The button for a countdown is pressed
    service_list.add_action.trigger()

    # THEN: The countdown is at the end of the service
    item = manager.service_items[-1]['service_item']
    assert get_countdown(item).seconds == 180
    assert item != countdowns.make_item(Countdown('', 180))
    assert manager.service_manager_list.topLevelItem(4).text(0) == 'Countdown of 03:00: We start in'

    # WHEN: The menu of the countdown opens
    manager.menu.aboutToShow.emit()

    # THEN: It can be edited, and automated
    assert service_list.edit_action.isVisible() and service_list.action.isVisible()

    # WHEN: It is edited while it is live
    manager.set_item(4)
    answer.minutes = 7
    service_list.edit_action.trigger()

    # THEN: The new time is in the service and on live
    # Also when it is live
    assert item.slides[0]['text'] == openlp.live.service_item.slides[0]['text'] == 'We start in\n07:00'

    # WHEN: The menu of another item opens
    manager.repaint_service_list(1, -1)
    manager.menu.aboutToShow.emit()

    # THEN: That cannot be edited as a countdown
    assert not service_list.edit_action.isVisible()


def test_dialog_for_the_end_of_a_countdown(openlp, qtbot):
    # GIVEN: A countdown
    item = countdowns.make_item(Countdown('', 300))

    # WHEN: The window for its automation opens
    dialog = AutomationDialog(None, [item, *openlp.items], 0, 5)
    qtbot.addWidget(dialog)

    # THEN: It goes on at zero, without a wait
    assert dialog.seconds_spin_box.minimum() == dialog.seconds_spin_box.value() == 0


def test_countdown_in_a_service_file(openlp):
    # GIVEN: A countdown until 10:00
    item = countdowns.make_item(Countdown('We start in', until='10:00'))

    # WHEN: It is saved in a service file, and loaded again
    data = json.loads(json.dumps(item.get_service_repr(True)))
    loaded = ServiceItem()
    loaded.set_from_service({'serviceitem': data}, version=3)

    # THEN: It is the same countdown, and a custom slide for an OpenLP without the plugin
    assert get_countdown(loaded).to_dict() == {'text': 'We start in', 'seconds': 0, 'until': '10:00'}
    assert loaded.name == 'custom' and loaded.slides[0]['text'] == 'We start in\n--:--'


@pytest.mark.parametrize('data', [None, 'x', {}, {'seconds': 0}, {'seconds': -5}, {'seconds': True},
                                  {'seconds': 10 ** 9}, {'seconds': '5'}, {'until': '25:00'}])
def test_useless_countdown_in_a_service_file(data):
    # GIVEN: Data in a service file that is not a countdown's
    # WHEN: It is read
    # THEN: There is no countdown
    assert Countdown.from_dict(data) is None


def test_switching_off_removes_the_button(openlp):
    # GIVEN: The plugin, switched on, with its button above the service
    toolbar = openlp.manager.toolbar
    assert 'addCountdown' in toolbar.actions

    # WHEN: It is switched off
    openlp.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: The button is gone
    assert 'addCountdown' not in toolbar.actions and openlp.plugin.countdown_runner is None

    # WHEN: It is switched on again
    openlp.plugin.toggle_status(PluginStatus.Active)

    # THEN: The button is back
    assert 'addCountdown' in toolbar.actions


@pytest.mark.parametrize('has_video', [True, False])
def test_theme_video_is_shown_with_the_screen(openlp, has_video):
    # GIVEN: An item with a theme that has a video or not, that starts at 09:55 when the screen is blank
    if has_video:
        openlp.items[2].add_capability(ItemCapabilities.HasBackgroundVideo)
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:54:59')
    openlp.manager.set_item(1)
    openlp.live.set_hide_mode(HideMode.Blank)

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The screen is shown, with the theme's video when there is one
    assert openlp.live.current_hide_mode is None
    assert openlp.media.shown == ([openlp.live.service_item] if has_video else [])


def has_own_theme(item):
    return item.is_capable(ItemCapabilities.ProvidesOwnTheme)


def test_theme_of_a_countdown(openlp):
    # GIVEN: A countdown without a theme, and one with
    plain, red = countdowns.make_item(Countdown('', 300)), countdowns.make_item(Countdown('', 300), 'Red')

    # THEN: Only the second has a theme of its own
    assert plain.theme is None and not has_own_theme(plain)
    assert red.theme == 'Red' and has_own_theme(red)

    # WHEN: Another theme is chosen for it in the service list
    # "Change Item Theme"
    red.update_theme('Blue')

    # THEN: It has that theme
    assert red.theme == 'Blue' and red.capabilities.count(ItemCapabilities.ProvidesOwnTheme) == 1

    # WHEN: Its theme is taken away
    red.update_theme(None)

    # THEN: It has none
    assert not has_own_theme(red)

    # WHEN: A theme is chosen for an item that is no countdown
    openlp.items[1].update_theme('Red')

    # THEN: It is not the plugin's to look after
    assert not has_own_theme(openlp.items[1])


@pytest.mark.parametrize('theme, is_known', [('Red', True), ('Gone', False), (None, False)])
def test_theme_of_a_countdown_in_a_service_file(openlp, theme, is_known):
    # GIVEN: A countdown with a theme that this computer has, one that it does not have, or none
    item = countdowns.make_item(Countdown('', 300), theme)
    # Saved on a computer that has the theme
    if theme and not is_known:
        item.add_capability(ItemCapabilities.ProvidesOwnTheme)

    # WHEN: It is loaded from a service file
    loaded = ServiceItem()
    loaded.set_from_service({'serviceitem': json.loads(json.dumps(item.get_service_repr(True)))}, version=3)

    # THEN: It keeps the name of the theme, which is only used when the computer has it
    assert loaded.theme == theme and has_own_theme(loaded) is is_known


def test_choosing_the_theme_of_a_countdown(openlp, qtbot, monkeypatch):
    # GIVEN: The window for a countdown with a theme that is gone
    manager, service_list = openlp.manager, openlp.plugin.service_list
    dialog = CountdownDialog(None, ['Red'], Countdown('', 300), 'Gone')
    qtbot.addWidget(dialog)

    # THEN: It still names that theme
    assert dialog.theme() == 'Gone'
    monkeypatch.setattr(ServiceItem, 'render_text_items', lambda self: None)

    def answer(dialog):
        answer.before = dialog.theme()
        dialog.theme_combo_box.setCurrentIndex(answer.index)
        dialog.accept()
        return True
    monkeypatch.setattr(CountdownDialog, 'exec', answer)

    # WHEN: A countdown is added with a theme
    answer.index = 2
    service_list.add_action.trigger()
    item = manager.service_items[-1]['service_item']

    # THEN: The countdown has it
    assert answer.before is None and item.theme == 'Blue'

    # WHEN: Its theme is taken away while it is live
    manager.set_item(4)
    answer.index = 0
    service_list.edit_action.trigger()

    # THEN: It has none, in the service and on live
    assert answer.before == 'Blue' and item.theme is None and openlp.live.service_item.theme is None


@pytest.mark.parametrize('hide_mode', [HideMode.Blank, HideMode.Theme, HideMode.Screen])
def test_countdown_shows_the_screen(openlp, hide_mode):
    # GIVEN: A countdown, when the screen is hidden
    clock = CountdownClock(openlp, Countdown('', 300))
    openlp.live.set_hide_mode(hide_mode)

    # WHEN: It goes live
    clock.go_live()

    # THEN: The screen is shown
    assert openlp.live.current_hide_mode is None

    # WHEN: The screen is hidden after that
    # Hidden after that, it stays so
    openlp.live.set_hide_mode(hide_mode)
    clock.at('09:55:01')
    openlp.live.add_service_manager_item(clock.item, 0)
    openlp.live.replace_service_manager_item(clock.item)

    # THEN: It stays so while the countdown runs or is edited
    assert openlp.live.current_hide_mode == hide_mode

    # WHEN: The countdown goes live again
    # Until it goes live again
    clock.go_live()

    # THEN: The screen is shown
    assert openlp.live.current_hide_mode is None


def test_other_items_leave_the_screen_as_it_is(openlp):
    # GIVEN: A blank screen
    openlp.live.set_hide_mode(HideMode.Blank)

    # WHEN: An item goes live that is no countdown
    openlp.manager.set_item(1)

    # THEN: The screen is still blank
    assert openlp.live.current_hide_mode == HideMode.Blank


def test_switching_off_uncovers_the_live_controller(openlp):
    # GIVEN: The plugin, switched on
    assert 'add_service_manager_item' in vars(openlp.live)

    # WHEN: It is switched off
    openlp.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: The live controller is OpenLP's own again
    assert 'add_service_manager_item' not in vars(openlp.live)
