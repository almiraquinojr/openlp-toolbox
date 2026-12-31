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
from PyQt5 import QtCore, QtGui, QtWidgets

from serviceautomation import serviceautomationplugin
from serviceautomation.serviceautomationplugin import ServiceAutomationPlugin, is_supported
from serviceautomation.lib import countdown as countdowns
from serviceautomation.lib import runner as runners
from serviceautomation.lib.actions import START, STOP, ItemAction, Kind, get_actions, load_actions, set_actions
from serviceautomation.lib.actionsitem import is_actions_item, make_actions_item
from serviceautomation.lib.automationdialog import AutomationDialog
from serviceautomation.lib.countdown import Countdown, format_seconds, get_countdown, replace_time
from serviceautomation.lib.countdowndialog import CountdownDialog
from serviceautomation.lib.ending import Action, Ending, ensure_ending, get_ending, get_start, set_start
from serviceautomation.lib.clock import next_moment, show_time
from serviceautomation.lib.obs import ObsClient, ObsError, ObsState
from serviceautomation.lib.obsdialog import ObsDialog, get_password
from serviceautomation.lib.rowmarks import drawing_font, text_colour
from serviceautomation.lib.templates import SETTING, delete_template, load_templates, save_template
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
        plugin.action_runner.stop()
        plugin.scheduler.stop()
        plugin.advancer.stop()


def choose(item, action, target=None, seconds=0):
    ending = ensure_ending(item)
    ending.action, ending.seconds = action, seconds
    ending.target = ensure_ending(target).id if target else None


def open_dialog(openlp, qtbot, position, default_seconds=5, items=None):
    dialog = AutomationDialog(None, items or openlp.items, position, default_seconds, openlp.plugin.action_runner)
    qtbot.addWidget(dialog)
    return dialog


def choose_end(dialog, action, target=None):
    dialog.end_combo_box.setCurrentIndex(dialog.end_combo_box.findData(action))
    if target:
        dialog.item_combo_box.setCurrentIndex([
            dialog.item_combo_box.itemData(index) for index in range(dialog.item_combo_box.count())].index(target))


def offered_ends(dialog):
    return {dialog.end_combo_box.itemData(index) for index in range(dialog.end_combo_box.count())}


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
    assert 'removed' in row_text(openlp, 0)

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
    dialog = open_dialog(openlp, qtbot, 0, 5)

    # THEN: It does nothing yet, and only offers what a video can do
    assert dialog.end_combo_box.currentData() == Action.Nothing and dialog.seconds_spin_box.isHidden()
    assert offered_ends(dialog) == {Action.Nothing, Action.Next, Action.Item, Action.Again}

    # WHEN: An item to go to is chosen, with a wait
    choose_end(dialog, Action.Item, welcome)
    assert not dialog.item_combo_box.isHidden() and not dialog.seconds_spin_box.isHidden()
    dialog.seconds_spin_box.setValue(3)
    dialog.accept()

    # THEN: The video goes to that item after that wait
    ending = get_ending(video)
    assert (ending.action, ending.target, ending.seconds) == (Action.Item, get_ending(welcome).id, 3)

    # WHEN: The window is opened again
    again = open_dialog(openlp, qtbot, 0, 5)

    # THEN: It shows the same choice
    assert again.item_combo_box.currentData() is welcome
    assert again.end_combo_box.currentData() == Action.Item and again.seconds_spin_box.value() == 3


def test_dialog_for_slides(openlp, qtbot):
    # GIVEN: An item with slides
    # WHEN: Its window opens
    dialog = open_dialog(openlp, qtbot, 1, 8)

    # THEN: It only offers what slides can do, after 8 seconds and at least 1
    assert offered_ends(dialog) == {Action.Nothing, Action.Next, Action.Item, Action.Blank, Action.Theme}
    assert dialog.seconds_spin_box.value() == 8 and dialog.seconds_spin_box.minimum() == 1


def test_dialog_keeps_both_choices(openlp, qtbot):
    # GIVEN: The window for a video
    video = openlp.items[0]
    dialog = open_dialog(openlp, qtbot, 0, 5)

    # WHEN: A time to start and an action for the end are chosen
    dialog.check_box.setChecked(True)
    dialog.time_edit.setTime(QtCore.QTime(9, 55))
    choose_end(dialog, Action.Next)
    dialog.accept()

    # THEN: The video has both, and the window shows them the next time
    assert get_start(video) == '09:55' and get_ending(video).action == Action.Next
    again = open_dialog(openlp, qtbot, 0, 5)
    assert again.check_box.isChecked() and again.end_combo_box.currentData() == Action.Next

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
    dialog = open_dialog(openlp, qtbot, 0, 5)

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
        choose_end(dialog, Action.Next)
        dialog.accept()
        return True
    monkeypatch.setattr(AutomationDialog, 'exec', answer)
    manager.repaint_service_list(0, -1)
    action.trigger()

    # THEN: The list shows it, and the service has changed
    assert row_text(openlp, 0) == 'Video  \u2192 next'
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
    assert 'next' in row_text(openlp, 0)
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
    clock.scheduler.notice.button.click()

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
    dialog = open_dialog(openlp, qtbot, 3, 5)

    # THEN: It offers a time, but no action for the end, which OpenLP is not told of
    assert dialog.time_edit.time().minute() % 5 == 0 and not dialog.time_edit.isEnabled()
    # OpenLP is not told when a presentation ends
    assert dialog.end_combo_box.isHidden() and not dialog.no_end_label.isHidden()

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
    assert row_text(openlp, 3) == f'{show_time("09:55")}  Talk'

    # WHEN: An item has both a time and an action for the end
    choose(openlp.items[0], Action.Next)
    set_start(openlp.items[0], '10:00')
    manager.repaint_service_list(0, -1)

    # THEN: The list shows both
    assert row_text(openlp, 0) == f'{show_time("10:00")}  Video  \u2192 next'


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
    dialog = open_dialog(openlp, qtbot, 0, 5, [item, *openlp.items])
    choose_end(dialog, Action.Next)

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
    assert 'automationList' in toolbar.actions

    # WHEN: It is switched off
    openlp.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: The button is gone
    assert 'automationList' not in toolbar.actions and openlp.plugin.countdown_runner is None

    # WHEN: It is switched on again
    openlp.plugin.toggle_status(PluginStatus.Active)

    # THEN: The button is back
    assert 'automationList' in toolbar.actions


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


class Obs(ObsClient):
    """OBS, without the connection. It answers when a test says so."""
    def __init__(self):
        super().__init__()
        self.sent = []

    def is_connected(self, scenes=('Camera', 'Slides')):
        self.state, self.scenes, self.current_scene = ObsState.Connected, list(scenes), scenes[0]
        self.changed.emit()

    def send(self, request, data=None):
        self.sent.append((request, *(data or {}).values()))
        return len(self.sent)

    def answer(self, error=None):
        """To the last request"""
        self.answered.emit(len(self.sent), error)

    def streams(self, is_streaming):
        """It began, or it ended or could not begin"""
        self.is_streaming = is_streaming
        self.stream_changed.emit()


@pytest.fixture
def obs(openlp):
    """An OBS that is connected."""
    runner = openlp.plugin.action_runner
    runner.obs = Obs()
    runner.obs.answered.connect(runner.on_answered)
    runner.obs.stream_changed.connect(runner.on_stream_changed)
    runner.obs.is_connected()
    return runner.obs


def notice_text(openlp):
    notice = openlp.plugin.action_runner.notice
    return None if notice.isHidden() else notice.label.text()


def camera(name='Camera'):
    return ItemAction(Kind.Scene, name)


def test_actions_of_an_item_that_goes_live(openlp, obs):
    # GIVEN: An item that switches the scene, starts the recording and shows an alert
    alerts = []
    openlp.registry.register_function('alerts_text', alerts.append)
    set_actions(openlp.items[2], [camera(), ItemAction(Kind.Recording, START), ItemAction(Kind.Alert, 'Hello')])

    # WHEN: Another item goes live
    openlp.manager.set_item(1)

    # THEN: Nothing is done
    assert not obs.sent and not alerts

    # WHEN: The item goes live
    openlp.manager.set_item(2)

    # THEN: All of it is done, in that order
    assert obs.sent == [('SetCurrentProgramScene', 'Camera'), ('StartRecord',)] and alerts == [['Hello']]


def test_actions_only_when_the_item_goes_live(openlp, obs):
    # GIVEN: An item with slides that is live, and switched the scene
    set_actions(openlp.items[1], [camera()])
    openlp.manager.set_item(1)
    assert len(obs.sent) == 1

    # WHEN: Another slide is chosen, the screen is blanked, or the item is edited
    openlp.live.add_service_manager_item(openlp.live.service_item, 2)
    openlp.live.set_hide_mode(HideMode.Blank)
    openlp.live.replace_service_manager_item(openlp.items[1])

    # THEN: The scene is not switched again
    assert len(obs.sent) == 1


def test_actions_when_the_plugin_goes_to_an_item(openlp, obs):
    # GIVEN: A video that goes to an item that switches the scene
    choose(openlp.items[0], Action.Item, openlp.items[2])
    set_actions(openlp.items[2], [camera()])

    # WHEN: It ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: The scene is switched
    assert obs.sent == [('SetCurrentProgramScene', 'Camera')]


@pytest.mark.parametrize('error, text', [
    (ObsError.NoAnswer, 'OBS did not answer'), (ObsError.NoScene, 'OBS has no scene "Camera"'),
    (ObsError.Refused, 'OBS could not do it')])
def test_notice_when_obs_does_not_do_it(openlp, obs, error, text):
    # GIVEN: An item that switches the scene
    set_actions(openlp.items[2], [camera()])
    openlp.manager.set_item(2)
    assert notice_text(openlp) is None

    # WHEN: OBS does not do that
    obs.answer(error)

    # THEN: A notice says why
    assert notice_text(openlp) == text

    # WHEN: The user tries it again, and it works
    openlp.plugin.action_runner.notice.button.click()
    assert obs.sent[1:] == [('SetCurrentProgramScene', 'Camera')] and notice_text(openlp) is None
    obs.answer()

    # THEN: There is no notice anymore
    assert notice_text(openlp) is None


def test_closing_the_notice(openlp, obs):
    # GIVEN: A notice
    openlp.plugin.action_runner.run([camera()])
    obs.answer(ObsError.NoAnswer)

    # WHEN: The user closes it
    openlp.plugin.action_runner.notice.close_button.click()

    # THEN: It is gone, and nothing is done
    assert notice_text(openlp) is None and len(obs.sent) == 1


def test_newer_scene_replaces_one_that_failed(openlp, obs):
    # GIVEN: A scene that could not be switched to, and a recording that did not start
    runner = openlp.plugin.action_runner
    runner.run([ItemAction(Kind.Recording, START)])
    obs.answer(ObsError.Refused)
    runner.run([camera()])
    obs.answer(ObsError.NoAnswer)
    assert notice_text(openlp) == 'OBS could not do it\nOBS did not answer'

    # WHEN: The next item switches to another scene
    runner.item_is_live([camera('Slides')], is_by_hand=True)
    obs.answer()

    # THEN: The notice is only about the recording, and only that is tried again
    assert notice_text(openlp) == 'OBS could not do it'
    runner.try_again()
    assert obs.sent[-1] == ('StartRecord',)


def test_late_answer_about_an_older_scene(openlp, obs):
    # GIVEN: Two scenes that were asked for right after each other
    runner = openlp.plugin.action_runner
    runner.run([camera(), camera('Slides')])

    # WHEN: Only the first did not work
    obs.answered.emit(1, ObsError.NoAnswer)
    obs.answered.emit(2, None)

    # THEN: That does not matter anymore
    assert notice_text(openlp) is None


def test_actions_without_obs(openlp):
    # GIVEN: A computer on which OBS was not set up
    set_actions(openlp.items[2], [camera()])

    # WHEN: An item goes live that switches the scene
    openlp.manager.set_item(2)

    # THEN: There is no notice, as the service may only be prepared here
    assert notice_text(openlp) is None and not openlp.plugin.action_runner.pending


@pytest.mark.parametrize('address, is_ok, is_asked, text', [
    ('http://lights/dim', True, True, None), ('https://lights/dim', False, True, 'The web address did not work'),
    ('file:///C:/secret', True, False, 'The web address did not work')])
def test_web_address(openlp, qtbot, monkeypatch, address, is_ok, is_asked, text):
    # GIVEN: An action for a web address
    asked = []

    def get(url, **arguments):
        asked.append(url)
        answer = MagicMock(ok=is_ok)
        answer.__enter__.return_value = answer
        return answer
    monkeypatch.setattr(runners.requests, 'get', get)
    runner = openlp.plugin.action_runner

    # WHEN: It is done
    with qtbot.waitSignal(runner._called, timeout=2000):
        runner.run([ItemAction(Kind.Web, address)])
    qtbot.waitUntil(lambda: not runner.pending, timeout=1000)

    # THEN: The address is asked for if it is a web address, and a notice says when it did not work
    assert asked == ([address] if is_asked else []) and notice_text(openlp) == text


def test_actions_in_a_service_file(openlp):
    # GIVEN: An item with actions
    actions = [camera(), ItemAction(Kind.Alert, 'Hello')]
    set_actions(openlp.items[1], actions)

    # WHEN: It is saved in a service file, and loaded again
    data = json.loads(json.dumps(openlp.items[1].get_service_repr(True)))
    loaded = ServiceItem()
    loaded.set_from_service({'serviceitem': data}, version=3)

    # THEN: It has the same actions, and an item without them has nothing about it in the file
    assert get_actions(loaded) == actions
    assert 'auto_actions' not in openlp.items[2].get_service_repr(True)['header']

    # WHEN: It is edited, so that another item takes its place
    edited = make_item('Edited')
    edited.merge(loaded)

    # THEN: That has the actions too
    assert get_actions(edited) == actions


def test_wrong_actions_in_a_service_file():
    # GIVEN: Data in a service file, of which only the last entry is right
    data = [None, 'x', {}, {'kind': 'later'}, {'kind': Kind.Alert}, {'kind': Kind.Alert, 'value': 5},
            {'kind': Kind.Alert, 'value': ''}, {'kind': Kind.Recording, 'value': 'x'},
            *({'kind': Kind.Wait, 'value': value} for value in ('0', '-5', '1.5', 'x', '\u00b2', '9' * 5000, 5)),
            {'kind': Kind.Scene, 'value': 'Camera'}]

    # WHEN: It is read
    # THEN: Only that is used
    assert load_actions(data) == [camera()]
    assert load_actions('x') == load_actions(None) == []


def test_actions_in_the_dialog(openlp, obs, qtbot):
    # GIVEN: The window for an item without actions
    item = openlp.items[2]
    dialog = open_dialog(openlp, qtbot, 2)
    assert not dialog.no_actions_label.isHidden() and dialog.test_button.isHidden()

    # WHEN: A scene is added
    dialog.add_menu_actions[Kind.Scene].trigger()

    # THEN: It is the one that OBS shows, and the others are offered
    editor = dialog.rows[0].editor
    assert editor.currentText() == 'Camera' and editor.findText('Slides') == 1
    assert dialog.no_actions_label.isHidden() and dialog.actions_step.is_used

    # WHEN: Another one is chosen, an alert is added, and one that stays empty
    editor.setCurrentIndex(1)
    dialog.add_menu_actions[Kind.Alert].trigger()
    dialog.rows[1].editor.setText('Hello')
    dialog.add_menu_actions[Kind.Alert].trigger()

    # THEN: The item only changes with OK, and does not get the empty one
    assert not get_actions(item)
    dialog.accept()
    assert get_actions(item) == [camera('Slides'), ItemAction(Kind.Alert, 'Hello')]

    # WHEN: The window opens again, and the scene is removed
    again = open_dialog(openlp, qtbot, 2)
    again.rows[0].remove_button.click()
    again.accept()

    # THEN: Only the alert is left
    assert get_actions(item) == [ItemAction(Kind.Alert, 'Hello')]


def test_dialog_changes_several_items(openlp, obs, qtbot):
    # GIVEN: The window, in which something is chosen for one item
    dialog = open_dialog(openlp, qtbot, 0)
    choose_end(dialog, Action.Next)

    # WHEN: Another item is selected in it, and gets an action
    dialog.item_list.setCurrentRow(3)
    dialog.add_menu_actions[Kind.Recording].trigger()

    # THEN: The list shows what is chosen for each
    summaries = [dialog.item_list.item(row).toolTip() for row in range(4)]
    assert summaries == ['\u2192 next', 'Nothing by itself', 'Nothing by itself', '1 action']

    # WHEN: The first one is selected again
    dialog.item_list.setCurrentRow(0)

    # THEN: It still has its choice
    assert dialog.end_combo_box.currentData() == Action.Next and not dialog.rows
    assert dialog.has_changed()

    # WHEN: The user chooses OK
    dialog.accept()

    # THEN: Both items have what was chosen, and the others are left alone
    assert get_ending(openlp.items[0]).action == Action.Next
    assert get_actions(openlp.items[3]) == [ItemAction(Kind.Recording, START)]
    assert get_ending(openlp.items[1]) is None


def test_looking_at_items_changes_nothing(openlp, qtbot):
    # GIVEN: Items with choices
    choose(openlp.items[0], Action.Item, openlp.items[2], seconds=4)
    choose(openlp.items[1], Action.Theme, seconds=9)
    set_start(openlp.items[3], '09:55')
    dialog = open_dialog(openlp, qtbot, 0)

    # WHEN: Each is selected in the window
    for row in (3, 1, 2, 0, 1):
        dialog.item_list.setCurrentRow(row)

    # THEN: Nothing has changed
    assert not dialog.has_changed()


def test_unknown_scene_in_the_dialog(openlp, obs, qtbot):
    # GIVEN: An item with a scene that was renamed in OBS
    set_actions(openlp.items[2], [camera('Old')])

    # WHEN: Its window opens
    dialog = open_dialog(openlp, qtbot, 2)

    # THEN: It keeps the name, and warns about it
    assert dialog.rows[0].editor.currentText() == 'Old' and not dialog.scene_label.isHidden()
    assert '"Old"' in dialog.scene_label.text()

    # WHEN: OBS has that scene again
    obs.is_connected(('Old', 'Slides'))

    # THEN: The warning is gone, and the choice is the same
    assert dialog.scene_label.isHidden() and not dialog.has_changed()


def test_trying_the_actions_from_the_dialog(openlp, obs, qtbot):
    # GIVEN: The window, with a scene that is not saved yet
    dialog = open_dialog(openlp, qtbot, 2)
    dialog.add_menu_actions[Kind.Scene].trigger()

    # WHEN: The user tries it, and OBS does not answer
    dialog.test_button.click()
    obs.answer(ObsError.NoAnswer)

    # THEN: OBS was asked, the window says that it did not work, and nothing went live
    assert obs.sent == [('SetCurrentProgramScene', 'Camera')]
    assert dialog.test_label.text() == 'OBS did not answer' and openlp.live.service_item is None


def test_address_without_its_beginning(openlp, qtbot):
    # GIVEN: The window, with an action for a web address
    dialog = open_dialog(openlp, qtbot, 2)
    dialog.add_menu_actions[Kind.Web].trigger()

    # WHEN: The user types it as in a browser
    dialog.rows[0].editor.setText('192.168.1.50/dim')
    dialog.rows[0].editor.editingFinished.emit()

    # THEN: It gets its beginning
    assert dialog.chosen.actions == [ItemAction(Kind.Web, 'http://192.168.1.50/dim')]


def test_actions_in_the_service_list(openlp, obs):
    # GIVEN: An item with a start, two actions and an end
    set_start(openlp.items[2], '09:55')
    set_actions(openlp.items[2], [camera(), ItemAction(Kind.Alert, '<b>')])
    choose(openlp.items[2], Action.Next)

    # WHEN: The list is drawn
    openlp.manager.repaint_service_list(2, -1)

    # THEN: It has all of them, and the tooltip says which actions
    row = openlp.manager.service_manager_list.topLevelItem(2)
    assert row.text(0) == 'Welcome'
    assert row_text(openlp, 2) == f'{show_time("09:55")}  Welcome  \u2022 2 actions  \u2192 next'
    assert 'Switch OBS scene: Camera<br>Show an alert: &lt;b&gt;' in row.toolTip(0)


def marks(openlp, position):
    """The icons and texts at the right of a row, and the line under its title"""
    found = openlp.plugin.service_list.marks_of(openlp.items[position], openlp.items)
    return [text for _, text, _ in found.pieces()], found.busy_line


def test_marks_in_the_service_list(openlp, obs):
    # GIVEN: Items that start, do actions, and end in several ways
    set_start(openlp.items[0], '09:55')
    set_actions(openlp.items[0], [camera()])
    choose(openlp.items[0], Action.Item, openlp.items[2])
    choose(openlp.items[1], Action.Next)
    choose(openlp.items[2], Action.Blank)

    # WHEN: Their rows are drawn
    # THEN: Each has its icons, and one without automation has none
    assert marks(openlp, 0) == ([show_time('09:55'), 'mdi.flash', 'mdi.subdirectory-arrow-right', '3'], None)
    assert marks(openlp, 1) == (['mdi.arrow-down'], None)
    assert marks(openlp, 2) == (['mdi.monitor-off'], None)
    assert marks(openlp, 3) == ([], None)

    # WHEN: The item that the first one goes to is gone
    openlp.items.pop(2)

    # THEN: The icon warns about that
    assert marks(openlp, 0)[0][-1] == 'mdi.alert-outline'


def test_second_line_while_actions_run(openlp, obs, waits):
    # GIVEN: The service, with an item that waits between its actions
    tree = openlp.manager.service_manager_list
    set_actions(openlp.items[2], [wait(60), STREAM, wait(10), camera()])
    openlp.manager.repaint_service_list(2, -1)

    def height():
        return tree.visualItemRect(tree.topLevelItem(2)).height()
    before = height()

    # WHEN: It goes live
    openlp.manager.set_item(2)

    # THEN: Its row is higher, and says what comes next
    assert marks(openlp, 2) == (['mdi.flash'], 'In 01:00: OBS stream: Start')
    assert height() == before + tree.fontMetrics().height()

    # WHEN: Time passes
    waits.passes(20)

    # THEN: The line follows
    assert marks(openlp, 2)[1].startswith('In 00:40')

    # WHEN: It is the turn of the stream, about which the user has not answered
    waits.passes(40)

    # THEN: The line says so
    assert marks(openlp, 2)[1] == 'Go on air?'

    # WHEN: Everything is done
    openlp.plugin.action_runner.stream_notice.button.click()
    waits.passes(10)

    # THEN: The row is as it was
    assert marks(openlp, 2)[1] is None and height() == before


@pytest.mark.parametrize('is_selected, colour', [(False, '#123456'), (True, '#fedcba')])
def test_colour_of_the_marks(openlp, qtbot, is_selected, colour):
    # GIVEN: A list with colours that are not in its palette, as with the dark style sheet of OpenLP
    tree = openlp.manager.service_manager_list
    # Windows' own style takes the colour of a selected row from the item, and the other styles from the list
    tree.setStyleSheet('QTreeWidget {selection-color: #fedcba;} QTreeWidget::item {color: #123456;}'
                       'QTreeWidget::item:selected {color: #fedcba;}')
    option = QtWidgets.QStyleOptionViewItem()
    option.initFrom(tree)
    option.widget, option.features = tree, QtWidgets.QStyleOptionViewItem.HasDisplay
    option.state |= QtWidgets.QStyle.State_Enabled
    if is_selected:
        option.state |= QtWidgets.QStyle.State_Selected

    # WHEN: The colour of the icons is chosen
    # THEN: It is that of the title
    assert text_colour(option).name() == colour


def test_font_of_the_marks(openlp):
    # GIVEN: The list, and the larger font that OpenLP gives the application on a screen with scaling
    tree = openlp.manager.service_manager_list
    large = QtGui.QFont('Arial', 40)

    # WHEN: A painter fills in what the font to draw with does not have
    font = drawing_font(tree).resolve(large)

    # THEN: It still has the size of the list
    assert font.pointSizeF() == QtGui.QFontInfo(tree.font()).pointSizeF()


def test_button_above_the_service(openlp, monkeypatch):
    # GIVEN: A service without a selected item
    positions = []
    monkeypatch.setattr(AutomationDialog, 'exec', lambda dialog: positions.append(dialog.position))
    manager, button = openlp.manager, openlp.plugin.service_list.open_action
    manager.service_manager_list.setCurrentItem(None)
    manager.set_modified.reset_mock()

    # WHEN: The user clicks the button, and cancels the window
    button.trigger()

    # THEN: It began with the first item, and the service has not changed
    assert positions == [0]
    manager.set_modified.assert_not_called()

    # WHEN: The service is empty
    manager.service_items = []
    manager.repaint_service_list(-1, -1)

    # THEN: There is nothing to choose for
    assert not button.isEnabled()


def test_setting_up_obs(openlp, qtbot, settings, monkeypatch):
    # GIVEN: The window about OBS, for the first time
    runner = openlp.plugin.action_runner
    started = []
    monkeypatch.setattr(runner.obs, 'start', lambda *arguments: started.append(arguments))
    dialog = ObsDialog(None, settings)
    qtbot.addWidget(dialog)
    assert dialog.address_edit.text() == 'localhost' and dialog.port_spin_box.value() == 4455

    # WHEN: The user types the password, and chooses OK
    dialog.password_edit.setText('secret')
    dialog.accept()
    runner.connect_obs()

    # THEN: The plugin connects with that
    assert started == [('localhost', 4455, 'secret')]

    # WHEN: The user does not want to use OBS anymore
    again = ObsDialog(None, settings)
    qtbot.addWidget(again)
    again.use_check_box.setChecked(False)
    again.accept()
    runner.connect_obs()

    # THEN: It does not connect, and still knows the password
    assert started[1][0] is None and get_password(settings) == 'secret'


@pytest.mark.parametrize('password', ['', 'secret', '{x', '{"a": 5}', '1234', 'a, b', '\u00e9 "'])
def test_any_password(settings, password):
    # GIVEN: A password, also one that OpenLP's settings would take for something else
    # WHEN: It is saved
    settings.setValue('service_automation/obs password', password)
    settings.sync()

    # THEN: It is the same when it is read
    assert get_password(settings) == password


STREAM = ItemAction(Kind.Stream, START)
NOT_ON_AIR = 'OBS is not on air. Look there why.'


def is_asking(openlp):
    return not openlp.plugin.action_runner.stream_notice.isHidden()


def test_stream_by_hand_is_confirmed(openlp, obs):
    # GIVEN: An item that switches the scene and starts the stream
    set_actions(openlp.items[2], [camera(), STREAM])

    # WHEN: The user makes it live
    openlp.manager.set_item(2)

    # THEN: The scene is switched, and the stream only starts after a question
    assert obs.sent == [('SetCurrentProgramScene', 'Camera')] and is_asking(openlp)

    # WHEN: Another item goes live, and the user confirms after that
    openlp.manager.set_item(1)
    assert is_asking(openlp)
    openlp.plugin.action_runner.stream_notice.button.click()

    # THEN: The stream starts
    assert obs.sent[1:] == [('StartStream',)] and not is_asking(openlp)


def test_not_going_on_air(openlp, obs):
    # GIVEN: The question whether to start the stream
    set_actions(openlp.items[2], [STREAM])
    openlp.manager.set_item(2)

    # WHEN: The user closes it
    openlp.plugin.action_runner.stream_notice.close_button.click()

    # THEN: There is no stream
    assert not obs.sent and not is_asking(openlp)


def test_question_about_the_stream_is_outdated(openlp, obs):
    # GIVEN: The question whether to start the stream
    set_actions(openlp.items[2], [STREAM])
    openlp.manager.set_item(2)

    # WHEN: The user starts it in OBS
    obs.streams(True)

    # THEN: The question is gone, and does not come back with the item
    assert not is_asking(openlp)
    openlp.manager.set_item(2)
    assert not is_asking(openlp)


def test_stream_starts_by_itself(openlp, obs):
    # GIVEN: An item that starts the stream, after a video and at a time of the day
    choose(openlp.items[0], Action.Item, openlp.items[2])
    set_actions(openlp.items[2], [STREAM])

    # WHEN: The video ends
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: The stream starts without a question, as nobody may be there
    assert obs.sent == [('StartStream',)] and not is_asking(openlp)

    # WHEN: It is that time
    openlp.manager.set_item(1)
    set_start(openlp.items[2], '09:55')
    clock = Clock(openlp, '09:54:59')
    clock.at('09:55:00')

    # THEN: That is the same
    assert is_live(openlp, openlp.items[2]) and obs.sent == 2 * [('StartStream',)] and not is_asking(openlp)

    # WHEN: The user makes it live after that
    openlp.manager.set_item(2)

    # THEN: There is a question
    assert len(obs.sent) == 2 and is_asking(openlp)


def test_ending_the_stream(openlp, obs):
    # GIVEN: An OBS that streams, and an item that ends that
    obs.streams(True)
    set_actions(openlp.items[2], [ItemAction(Kind.Stream, STOP)])

    # WHEN: The user makes it live
    openlp.manager.set_item(2)

    # THEN: The stream ends
    assert obs.sent == [('StopStream',)] and not is_asking(openlp)
    obs.answer()
    obs.streams(False)
    assert notice_text(openlp) is None


@pytest.mark.parametrize('is_told', [True, False])
def test_stream_that_does_not_start(openlp, obs, is_told):
    # GIVEN: An OBS that said yes to starting the stream
    runner = openlp.plugin.action_runner
    runner.run([STREAM])
    obs.answer()
    assert notice_text(openlp) is None and runner.stream_timer.isActive()

    # WHEN: It could not reach the server, or says nothing for a while
    if is_told:
        obs.streams(False)
    else:
        runner.on_stream_late()

    # THEN: The user knows that nobody is watching
    assert notice_text(openlp) == NOT_ON_AIR and not runner.stream_timer.isActive()

    # WHEN: The stream starts after all
    obs.streams(True)

    # THEN: The notice is gone
    assert notice_text(openlp) is None


@pytest.mark.parametrize('is_first', [True, False])
def test_stream_that_starts(openlp, obs, is_first):
    # GIVEN: An OBS that was asked to stream
    runner = openlp.plugin.action_runner
    runner.run([STREAM])

    # WHEN: It is on air, before or after it answered
    for step in ([True, False] if is_first else [False, True]):
        obs.streams(True) if step else obs.answer()

    # THEN: That is all
    assert notice_text(openlp) is None and not runner.pending and not runner.stream_timer.isActive()

    # WHEN: The stream ends
    obs.streams(False)

    # THEN: That is no failure of the action
    assert notice_text(openlp) is None


@pytest.mark.parametrize('value, is_streaming, is_asked', [
    (START, False, True), (START, True, False), (STOP, True, True), (STOP, False, False)])
@pytest.mark.parametrize('answer', [QtWidgets.QMessageBox.Yes, QtWidgets.QMessageBox.No])
def test_trying_the_stream_from_the_dialog(openlp, obs, qtbot, monkeypatch, value, is_streaming, is_asked, answer):
    # GIVEN: The window, with an action that starts or ends the stream
    questions = []

    def question(*arguments):
        questions.append(arguments)
        return answer
    monkeypatch.setattr(QtWidgets.QMessageBox, 'question', question)
    obs.streams(is_streaming)
    set_actions(openlp.items[2], [ItemAction(Kind.Stream, value)])
    dialog = open_dialog(openlp, qtbot, 2)

    # WHEN: The user tries it
    dialog.test_button.click()

    # THEN: There is a question when it changes what others see, and No does nothing
    assert bool(questions) == is_asked
    assert bool(obs.sent) == (not is_asked or answer == QtWidgets.QMessageBox.Yes)


def wait(seconds):
    return ItemAction(Kind.Wait, str(seconds))


@pytest.fixture
def waits(openlp, obs):
    """Lets time pass for the actions of the live item, and says what they wait for."""
    sequence = openlp.plugin.action_runner.sequence
    time = [100.0]
    sequence.now = lambda: time[0]
    notice = openlp.plugin.action_runner.wait_notice

    def passes(seconds):
        time[0] += seconds
        if sequence.timer.isActive():
            sequence.on_tick()

    def text():
        return None if notice.isHidden() else notice.label.text()
    return SimpleNamespace(passes=passes, text=text, notice=notice, sequence=sequence)


def requests_of(obs):
    return [' '.join(request) for request in obs.sent]


def test_waits_between_actions(openlp, obs, waits):
    # GIVEN: An item that waits, shows a scene, streams, waits, and shows another scene. It goes live by itself.
    set_actions(openlp.items[2], [wait(120), camera('Starting Soon'), STREAM, wait(10), camera()])
    choose(openlp.items[0], Action.Item, openlp.items[2])
    play_to_end(openlp)
    pass_time(openlp)

    # THEN: Nothing is done yet, and a notice says what comes
    assert is_live(openlp, openlp.items[2]) and not obs.sent
    assert waits.text() == 'In 02:00: Switch OBS scene: Starting Soon'

    # WHEN: Almost all of the first wait is over
    waits.passes(119.5)

    # THEN: It still waits
    assert not obs.sent and waits.text().startswith('In 00:01')

    # WHEN: It is over
    waits.passes(.5)

    # THEN: The scene and the stream follow, and then the next wait
    assert requests_of(obs) == ['SetCurrentProgramScene Starting Soon', 'StartStream']
    assert waits.text() == 'In 00:10: Switch OBS scene: Camera'

    # WHEN: That is over too
    waits.passes(10)

    # THEN: Everything is done
    assert requests_of(obs)[2:] == ['SetCurrentProgramScene Camera'] and waits.text() is None


def test_another_item_ends_the_waiting(openlp, obs, waits):
    # GIVEN: An item that waits before it switches the scene
    set_actions(openlp.items[2], [wait(60), camera()])
    openlp.manager.set_item(2)

    # WHEN: Its slides are chosen, or it is edited
    openlp.live.add_service_manager_item(openlp.live.service_item, 0)
    openlp.live.replace_service_manager_item(openlp.items[2])

    # THEN: It still waits
    assert waits.text() is not None

    # WHEN: Another item goes live
    openlp.manager.set_item(1)
    waits.passes(100)

    # THEN: The scene is not switched
    assert not obs.sent and waits.text() is None


def leave_by_itself(openlp, actions, next_actions=()):
    """Have a video with actions end, and go to the welcome image by itself"""
    set_actions(openlp.items[0], actions)
    set_actions(openlp.items[2], list(next_actions))
    choose(openlp.items[0], Action.Item, openlp.items[2])
    play_to_end(openlp)
    pass_time(openlp)
    assert is_live(openlp, openlp.items[2])


def test_waiting_goes_on_when_the_item_ends(openlp, obs, waits):
    # GIVEN: A video that is shorter than the waits between its scenes
    # WHEN: It ends, and goes to an item with actions of its own
    leave_by_itself(openlp, [camera(), wait(10), camera('Slides'), wait(10), camera('End')], [wait(60), camera('Next')])

    # THEN: Both items wait, each with a notice
    runner = openlp.plugin.action_runner
    assert requests_of(obs) == ['SetCurrentProgramScene Camera']
    assert waits.text() == 'Video  \u2022 In 00:10: Switch OBS scene: Slides'
    assert runner.wait_notice.label.text() == 'In 01:00: Switch OBS scene: Next' and not runner.wait_notice.isHidden()

    # AND: The service shows both as running, also after it is drawn again
    assert row_text(openlp, 0) == 'Video  \u2022 running...' and row_text(openlp, 2) == 'Welcome  \u2022 running...'
    openlp.manager.repaint_service_list(0, -1)
    assert row_text(openlp, 0) == 'Video  \u2022 running...' and row_text(openlp, 2) == 'Welcome  \u2022 running...'

    # WHEN: The waits of the video are over
    waits.passes(10)
    assert requests_of(obs)[1:] == ['SetCurrentProgramScene Slides']
    waits.passes(10)

    # THEN: It has done everything, and the other item still waits
    assert requests_of(obs)[2:] == ['SetCurrentProgramScene End']
    assert not runner.left_runs and waits.notice.isHidden() and runner.sequence.left() is not None
    assert row_text(openlp, 0) == 'Video  \u2022 5 actions  \u2192 3. Welcome'
    assert row_text(openlp, 2) == 'Welcome  \u2022 running...'


@pytest.mark.parametrize('way', ['choose', 'close', 'switch off'])
def test_ending_what_an_ended_item_left(openlp, obs, waits, way):
    # GIVEN: A video that ended while its actions wait
    leave_by_itself(openlp, [wait(10), camera()])
    runner = openlp.plugin.action_runner
    assert runner.left_runs

    # WHEN: The user chooses another item, closes the notice, or switches the plugin off
    {'choose': lambda: openlp.manager.set_item(1), 'close': waits.notice.close_button.click,
     'switch off': lambda: openlp.plugin.toggle_status(PluginStatus.Inactive)}[way]()
    waits.passes(100)

    # THEN: The rest is not done
    assert not obs.sent and not runner.left_runs and not runner.busy_names


def test_ended_item_that_is_live_again(openlp, obs, waits):
    # GIVEN: A video that ended while its actions wait
    leave_by_itself(openlp, [wait(10), camera()])
    runner = openlp.plugin.action_runner

    # WHEN: It goes live again by itself
    openlp.plugin.advancer.go_to(openlp.items[0])

    # THEN: It began again, and does not do its actions twice
    assert not runner.left_runs and runner.sequence.left() == 10
    waits.passes(100)
    assert not obs.sent


def test_question_of_an_ended_item(openlp, obs, waits):
    # GIVEN: A video that ended while the user is asked about its stream
    leave_by_itself(openlp, [STREAM, wait(10), camera()])
    assert is_asking(openlp) and not obs.sent

    # WHEN: The user confirms
    openlp.plugin.action_runner.stream_notice.button.click()

    # THEN: The stream starts, and the rest follows
    assert requests_of(obs) == ['StartStream'] and not is_asking(openlp)
    waits.passes(10)
    assert requests_of(obs)[1:] == ['SetCurrentProgramScene Camera']


def test_showing_the_item_again_begins_again(openlp, obs, waits):
    # GIVEN: An item that has waited for a while
    set_actions(openlp.items[2], [wait(60), camera()])
    openlp.manager.set_item(2)
    waits.passes(50)

    # WHEN: The user makes it live again
    openlp.manager.set_item(2)

    # THEN: The wait is as long as before
    assert waits.text().startswith('In 01:00')
    waits.passes(50)
    assert not obs.sent


def test_skipping_and_stopping_a_wait(openlp, obs, waits):
    # GIVEN: An item with two waits
    set_actions(openlp.items[2], [wait(60), camera(), wait(60), camera('Slides')])
    openlp.manager.set_item(2)

    # WHEN: The user skips the first one
    waits.notice.button.click()

    # THEN: What comes after it is done, and the second one begins
    assert requests_of(obs) == ['SetCurrentProgramScene Camera'] and waits.text().startswith('In 01:00')

    # WHEN: The user closes the notice
    waits.notice.close_button.click()
    waits.passes(100)

    # THEN: The rest is not done
    assert len(obs.sent) == 1 and waits.text() is None


def test_question_before_a_stream_that_waits(openlp, obs, waits):
    # GIVEN: An item that streams after a wait
    set_actions(openlp.items[2], [wait(60), STREAM, wait(10), camera()])

    # WHEN: The user makes it live
    openlp.manager.set_item(2)

    # THEN: The question comes at once, while the user is still there
    question = openlp.plugin.action_runner.stream_notice
    assert is_asking(openlp) and question.label.text() == 'Go on air after the wait?'

    # WHEN: The user confirms
    question.button.click()

    # THEN: The stream still waits for its turn
    assert not obs.sent and not is_asking(openlp)
    waits.passes(60)
    assert requests_of(obs) == ['StartStream']
    waits.passes(10)
    assert requests_of(obs)[1:] == ['SetCurrentProgramScene Camera']


@pytest.mark.parametrize('is_confirmed', [True, False])
def test_late_answer_to_the_question(openlp, obs, waits, is_confirmed):
    # GIVEN: An item that streams, waits, and switches the scene
    set_actions(openlp.items[2], [STREAM, wait(10), camera()])
    openlp.manager.set_item(2)

    # WHEN: The user does not answer for a while
    waits.passes(100)

    # THEN: The wait has not begun, as it is about the time on air
    question = openlp.plugin.action_runner.stream_notice
    assert not obs.sent and waits.text() is None and question.label.text() == 'Go on air?'

    # WHEN: The user answers
    (question.button if is_confirmed else question.close_button).click()

    # THEN: The rest goes on, with or without the stream
    assert requests_of(obs) == (['StartStream'] if is_confirmed else []) and waits.text().startswith('In 00:10')
    waits.passes(10)
    assert requests_of(obs)[-1] == 'SetCurrentProgramScene Camera'


def test_question_about_a_stream_that_is_not_coming(openlp, obs, waits):
    # GIVEN: The question about a stream that waits
    set_actions(openlp.items[2], [wait(60), STREAM])
    openlp.manager.set_item(2)

    # WHEN: Another item goes live
    openlp.manager.set_item(1)

    # THEN: The question is gone, and the stream does not start
    waits.passes(100)
    assert not is_asking(openlp) and not obs.sent


def test_switching_off_ends_the_waiting(openlp, obs, waits):
    # GIVEN: An item that waits
    set_actions(openlp.items[2], [wait(60), camera()])
    openlp.manager.set_item(2)

    # WHEN: The plugin is switched off
    openlp.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: Nothing happens anymore
    assert not waits.sequence.timer.isActive() and not waits.sequence.actions


def test_wait_with_the_real_clock(openlp, obs, qtbot):
    # GIVEN: An item that waits for a second, and once more for nothing
    set_actions(openlp.items[2], [wait(1), camera(), wait(60)])

    # WHEN: It goes live
    openlp.manager.set_item(2)
    qtbot.wait(500)
    assert not obs.sent

    # THEN: The scene is switched after that second, and the last wait does not begin
    qtbot.waitUntil(lambda: bool(obs.sent), timeout=2000)
    assert openlp.plugin.action_runner.wait_notice.isHidden()


def test_wait_in_the_dialog(openlp, obs, qtbot):
    # GIVEN: The window, with a scene
    dialog = open_dialog(openlp, qtbot, 2)
    dialog.add_menu_actions[Kind.Scene].trigger()

    # WHEN: A wait of 2 minutes and 5 seconds is added, and moved before it
    dialog.add_menu_actions[Kind.Wait].trigger()
    assert dialog.chosen.actions[1] == wait(10)
    dialog.rows[1].minutes_spin_box.setValue(2)
    dialog.rows[1].seconds_spin_box.setValue(5)
    assert not dialog.rows[1].move_buttons[1].isEnabled()
    dialog.rows[1].move_buttons[-1].click()

    # THEN: They are in that order, and the first one can only go down
    assert dialog.chosen.actions == [wait(125), camera()]
    assert not dialog.rows[0].move_buttons[-1].isEnabled() and dialog.rows[0].move_buttons[1].isEnabled()
    assert (dialog.rows[0].minutes_spin_box.value(), dialog.rows[0].seconds_spin_box.value()) == (2, 5)

    # WHEN: Another wait stays without a time
    dialog.add_menu_actions[Kind.Wait].trigger()
    dialog.rows[2].seconds_spin_box.setValue(0)
    dialog.accept()

    # THEN: It is not kept
    assert get_actions(openlp.items[2]) == [wait(125), camera()]


def test_trying_actions_with_waits(openlp, obs, waits, qtbot):
    # GIVEN: A live item that waits, and the window of another one with a long wait
    set_actions(openlp.items[1], [wait(60), camera('Slides')])
    openlp.manager.set_item(1)
    set_actions(openlp.items[2], [wait(600), camera()])
    dialog = open_dialog(openlp, qtbot, 2)

    # WHEN: The user tries the actions
    dialog.test_button.click()

    # THEN: The wait is short, and the window shows it
    assert dialog.test_label.text() == 'In 00:02: Switch OBS scene: Camera'

    # WHEN: The window is closed
    dialog.reject()

    # THEN: That ends the try, but not the actions of the live item
    assert openlp.plugin.action_runner.test_sequence.left() is None and not obs.sent
    assert waits.text().startswith('In 01:00')


@pytest.fixture
def lights(openlp):
    """An item that only does actions, after the slides."""
    item = make_actions_item('Lights')
    set_actions(item, [camera()])
    openlp.manager.service_items.insert(2, {'service_item': item, 'order': 3, 'expanded': False, 'selected': False})
    openlp.manager.repaint_service_list(0, -1)
    openlp.items.insert(2, item)
    return item


def row_text(openlp, position):
    """What a screen reader says for a row of the service, which has icons for all but the title"""
    return openlp.manager.service_manager_list.topLevelItem(position).data(0, QtCore.Qt.AccessibleTextRole)


def run_waits(openlp, item):
    """The time of an item that is doing its actions, which only passes when a test says so"""
    run = openlp.plugin.action_runner.item_runs[item.unique_identifier]
    end = run.sequence.end

    def passes():
        run.sequence.now = lambda: end + 1000
        run.sequence.on_tick()
    return run, passes


@pytest.mark.parametrize('way', ['menu', 'position', 'identifier', 'next', 'double click'])
def test_actions_item_does_not_go_live(openlp, obs, lights, way):
    # GIVEN: Slides that are live, before an item that only does actions
    manager = openlp.manager
    manager.set_item(1)
    live_item = openlp.live.service_item

    # WHEN: That item is chosen, in one of the ways that OpenLP and its remote have
    if way in ('menu', 'double click'):
        manager.repaint_service_list(2, -1)
    {'menu': manager.make_live_action.trigger, 'position': lambda: manager.set_item(2), 'next': manager.next_item,
     'identifier': lambda: manager.set_item_by_uuid(lights.unique_identifier),
     'double click': manager.on_double_click_live}[way]()

    # THEN: It does its actions, and the slides are still live
    assert requests_of(obs) == ['SetCurrentProgramScene Camera'] and openlp.live.service_item is live_item

    # WHEN: The user goes to the next item
    manager.next_item()

    # THEN: That is the one after it
    assert is_live(openlp, openlp.items[3])


def test_actions_item_is_not_previewed(openlp, lights):
    # GIVEN: An item that only does actions, and slides
    preview = openlp.registry.get('preview_controller').add_service_manager_item
    preview.reset_mock()

    # WHEN: Both are previewed
    openlp.manager.repaint_service_list(2, -1)
    openlp.manager.make_preview()
    assert not preview.called
    openlp.manager.repaint_service_list(1, -1)
    openlp.manager.make_preview()

    # THEN: Only the slides are shown
    preview.assert_called_once()


def test_actions_item_goes_on_when_another_goes_live(openlp, obs, lights):
    # GIVEN: An item that waits, while slides are live
    set_actions(lights, [wait(60), camera()])
    openlp.manager.set_item(1)
    openlp.manager.set_item(2)
    run, passes = run_waits(openlp, lights)

    # THEN: The list and a notice show that
    assert row_text(openlp, 2) == 'Lights  \u2022 running...'
    assert not run.notice.isHidden() and run.notice.label.text().startswith('In 01:00')

    # WHEN: Another item goes live, and the wait is over
    openlp.manager.set_item(3)
    assert not obs.sent
    passes()

    # THEN: It has done the rest, and the other item is live
    assert requests_of(obs) == ['SetCurrentProgramScene Camera'] and is_live(openlp, openlp.items[3])
    assert row_text(openlp, 2) == 'Lights  \u2022 2 actions' and not openlp.plugin.action_runner.item_runs


def test_two_actions_items_at_once(openlp, obs, lights):
    # GIVEN: Two items that wait
    other = make_actions_item('Other')
    openlp.manager.add_service_item(other)
    set_actions(lights, [wait(60), camera()])
    set_actions(other, [wait(60), camera('Slides')])
    openlp.manager.set_item(2)
    openlp.manager.set_item(5)

    # WHEN: The user stops one, and the other goes on
    openlp.plugin.action_runner.item_runs[lights.unique_identifier].notice.close_button.click()
    run_waits(openlp, other)[1]()

    # THEN: Only that one has done its actions
    assert requests_of(obs) == ['SetCurrentProgramScene Slides']


def test_running_an_actions_item_again(openlp, obs, lights):
    # GIVEN: An item that waits after its first action
    set_actions(lights, [camera(), wait(60), camera('Slides')])
    openlp.manager.set_item(2)

    # WHEN: The user runs it again
    openlp.manager.set_item(2)

    # THEN: It began again, and does the rest once
    assert len(obs.sent) == 2 and len(openlp.plugin.action_runner.item_runs) == 1
    run_waits(openlp, lights)[1]()
    assert len(obs.sent) == 3


def test_removing_a_running_actions_item(openlp, obs, lights):
    # GIVEN: An item that waits
    set_actions(lights, [wait(60), camera()])
    openlp.manager.set_item(2)

    # WHEN: Other items are moved
    openlp.manager.repaint_service_list(0, -1)
    assert openlp.plugin.action_runner.item_runs

    # AND: It is deleted from the service
    openlp.manager.repaint_service_list(2, -1)
    openlp.manager.delete_item()

    # THEN: It does not do the rest
    assert not openlp.plugin.action_runner.item_runs and not obs.sent


@pytest.mark.parametrize('action, position', [(Action.Next, 3), (Action.Item, 1), (Action.Nothing, None)])
def test_after_the_actions(openlp, obs, lights, qtbot, action, position):
    # GIVEN: An item that goes on when its actions are done
    choose(lights, action, openlp.items[1] if action == Action.Item else None)

    # WHEN: It is run
    openlp.manager.set_item(2)

    # THEN: The chosen item is live
    if position is None:
        assert openlp.live.service_item is None
    else:
        assert is_live(openlp, openlp.items[position])


def test_actions_items_in_a_circle(openlp, obs, lights):
    # GIVEN: An item that goes to another one, which goes back to it
    other = make_actions_item('Other')
    openlp.manager.add_service_item(other)
    choose(lights, Action.Item, other)
    choose(other, Action.Item, lights)

    # WHEN: It is run
    openlp.manager.set_item(2)

    # THEN: That ends
    assert len(obs.sent) == 1 and not openlp.plugin.action_runner.item_runs


def test_slides_go_on_to_an_actions_item_once(openlp, obs, lights):
    # GIVEN: Slides that go to the next item, which only does actions
    choose(openlp.items[1], Action.Next, seconds=1)
    openlp.manager.set_item(1)
    openlp.live.go_to(2)

    # WHEN: They end
    pass_time(openlp)
    assert len(obs.sent) == 1

    # THEN: That does not happen again while they are still at their end
    openlp.live.output_has_changed()
    openlp.live.set_hide_mode(HideMode.Blank)
    openlp.live.set_hide_mode(None)
    assert not openlp.plugin.advancer.timer.isActive()

    # WHEN: They go live again, and end
    openlp.manager.set_item(1)
    openlp.live.go_to(2)
    pass_time(openlp)

    # THEN: The actions are done again
    assert len(obs.sent) == 2


def test_actions_item_at_a_time(openlp, obs, lights):
    # GIVEN: An item that streams at 09:55, while slides are live
    set_actions(lights, [STREAM])
    set_start(lights, '09:55')
    openlp.manager.set_item(1)
    clock = Clock(openlp, '09:54:59')

    # WHEN: It is that time
    clock.at('09:55:00')

    # THEN: The stream starts without a question, once, and the slides are still live
    clock.at('09:55:01')
    assert requests_of(obs) == ['StartStream'] and is_live(openlp, openlp.items[1]) and not is_asking(openlp)


def test_question_of_an_actions_item(openlp, obs, lights):
    # GIVEN: An item that streams after a wait
    set_actions(lights, [wait(60), STREAM, camera()])
    question = openlp.plugin.action_runner.stream_notice

    # WHEN: The user runs it, and another item goes live
    openlp.manager.set_item(2)
    openlp.manager.set_item(1)

    # THEN: The question stays, as the stream is still coming
    assert is_asking(openlp) and question.label.text() == 'Go on air after the wait?'

    # WHEN: The user confirms, and the wait is over
    question.button.click()
    assert not obs.sent and not is_asking(openlp)
    run_waits(openlp, lights)[1]()

    # THEN: The stream starts
    assert requests_of(obs) == ['StartStream', 'SetCurrentProgramScene Camera']


def test_stopping_an_actions_item_ends_its_question(openlp, obs, lights):
    # GIVEN: An item that streams after a wait
    set_actions(lights, [wait(60), STREAM])
    openlp.manager.set_item(2)

    # WHEN: The user stops it
    openlp.plugin.action_runner.item_runs[lights.unique_identifier].notice.close_button.click()

    # THEN: There is no question anymore
    assert not is_asking(openlp)


def test_actions_item_in_a_service_file(openlp, lights):
    # GIVEN: An item that only does actions
    # WHEN: It is saved in a service file, and loaded again
    data = json.loads(json.dumps(lights.get_service_repr(True)))
    loaded = ServiceItem()
    loaded.set_from_service({'serviceitem': data}, version=3)

    # THEN: It is the same, and an empty custom slide for an OpenLP without the plugin
    assert is_actions_item(loaded) and get_actions(loaded) == [camera()] and loaded.title == 'Lights'
    assert loaded.name == 'custom' and loaded.slides[0]['text'].strip() == ''
    assert not is_actions_item(openlp.items[1])

    # WHEN: The file has something else there
    data['header']['auto_actions_item'] = 'yes'
    loaded.set_from_service({'serviceitem': data}, version=3)

    # THEN: It is an ordinary item
    assert not is_actions_item(loaded)


def test_menu_of_an_actions_item(openlp, lights):
    # GIVEN: OpenLP's menu
    manager = openlp.manager
    go_live = manager.make_live_action.text()

    # WHEN: It opens for an item that only does actions
    manager.repaint_service_list(2, -1)
    manager.menu.aboutToShow.emit()

    # THEN: It only has what makes sense for that
    assert manager.make_live_action.text() == '&Run Actions' and not manager.preview_action.isVisible()
    assert not manager.create_custom_action.isVisible() and openlp.plugin.service_list.action.isVisible()

    # WHEN: It closes, and opens for another item
    manager.menu.aboutToHide.emit()
    assert manager.make_live_action.text() == go_live
    manager.repaint_service_list(1, -1)
    manager.menu.aboutToShow.emit()

    # THEN: It is OpenLP's own again
    assert manager.make_live_action.text() == go_live and manager.preview_action.isVisible()


def test_list_in_the_toolbar(openlp):
    # GIVEN: The button above the service
    service_list, toolbar = openlp.plugin.service_list, openlp.manager.toolbar

    # THEN: It opens a list with everything
    button = toolbar.widgetForAction(service_list.list_action)
    assert button.popupMode() == QtWidgets.QToolButton.InstantPopup
    assert [action for action in service_list.list_action.menu().actions() if not action.isSeparator()] == [
        service_list.add_action, service_list.add_actions_action, service_list.templates_menu.menuAction(),
        service_list.open_action]


def test_adding_an_actions_item(openlp, obs, monkeypatch):
    # GIVEN: The window for a new item
    manager = openlp.manager

    def answer(dialog):
        assert dialog.position == 4 and not dialog.name_edit.isHidden()
        assert [step.title_label.text() for step in (dialog.start_step, dialog.actions_step, dialog.end_step)] == [
            'Runs', 'What it does', 'When everything is done']
        dialog.name_edit.setText('Go on air')
        dialog.add_menu_actions[Kind.Scene].trigger()
        assert dialog.item_list.item(4).text() == '5. Go on air'
        choose_end(dialog, Action.Item, openlp.items[1])
        assert dialog.seconds_spin_box.isHidden()
        # The names of others are not to be changed here
        dialog.item_list.setCurrentRow(1)
        assert dialog.name_edit.isHidden() and dialog.start_step.title_label.text() == 'Starts'
        dialog.item_list.setCurrentRow(4)
        assert dialog.name_edit.text() == 'Go on air'
        dialog.accept() if is_ok else dialog.reject()
        return is_ok
    monkeypatch.setattr(AutomationDialog, 'exec', answer)

    # WHEN: The user cancels it
    is_ok = False
    openlp.plugin.service_list.add_actions_action.trigger()

    # THEN: There is no new item
    assert len(manager.service_items) == 4

    # WHEN: The user chooses OK
    is_ok = True
    openlp.plugin.service_list.add_actions_action.trigger()

    # THEN: It is in the service, without slides to choose from
    item = manager.service_items[4]['service_item']
    assert is_actions_item(item) and get_actions(item) == [camera()]
    assert row_text(openlp, 4) == 'Go on air  \u2022 1 action  \u2192 2. Slides'
    assert manager.service_manager_list.topLevelItem(4).childCount() == 0


def test_renaming_an_actions_item(openlp, lights, qtbot):
    # GIVEN: The window of an item that only does actions
    dialog = open_dialog(openlp, qtbot, 2)
    assert dialog.name_edit.text() == 'Lights' and not dialog.has_changed()

    # WHEN: The user gives it no name
    dialog.name_edit.setText(' ')
    dialog.accept()

    # THEN: It gets one, as it could not be found in the service otherwise
    assert dialog.has_changed() and lights.title == 'Actions'


def test_switching_off_with_an_actions_item(openlp, obs, lights):
    # GIVEN: An item that waits
    set_actions(lights, [wait(60), camera()])
    openlp.manager.set_item(2)

    # WHEN: The plugin is switched off
    runner = openlp.plugin.action_runner
    openlp.plugin.toggle_status(PluginStatus.Inactive)

    # THEN: It stops, and OpenLP makes items live by itself again
    assert not runner.item_runs
    assert not {'make_live', 'make_preview'} & set(vars(openlp.manager))


def entries(menu):
    menu.aboutToShow.emit()
    return {action.text(): action for action in menu.actions() if not action.isSeparator()}


def test_templates_in_the_settings(settings):
    # GIVEN: No templates
    assert load_templates(settings) == {}

    # WHEN: Some are saved, one of them twice, and one is deleted
    save_template(settings, 'b', [camera()])
    save_template(settings, 'A', [wait(5), camera()])
    save_template(settings, 'b', [camera('Slides')])
    save_template(settings, 'c', [camera()])
    delete_template(settings, 'c')

    # THEN: The others are there, in the order of their names, also after a restart
    settings.sync()
    settings = type(settings)()
    assert list(load_templates(settings).items()) == [('A', [wait(5), camera()]), ('b', [camera('Slides')])]


@pytest.mark.parametrize('text', ['x', '[]', '5', '{x', '{"a": 5}', '{"templates": 5}', '{"templates": [5]}',
                                  '{"templates": [{"name": "a", "actions": [{"kind": "later"}]}]}'])
def test_wrong_templates_in_the_settings(settings, text):
    # GIVEN: Something else in the settings
    settings.setValue(SETTING, text)

    # WHEN: It is read
    # THEN: There are no templates
    assert load_templates(settings) == {}


def test_saving_and_using_a_template(openlp, obs, settings, qtbot, monkeypatch):
    # GIVEN: The window for an item without actions
    names = []
    monkeypatch.setattr(QtWidgets.QInputDialog, 'getText', lambda *arguments, text: (names.pop(0), True))
    dialog = open_dialog(openlp, qtbot, 2)
    assert not entries(dialog.templates_menu)['&Save as Template...'].isEnabled()

    # WHEN: It gets actions, which are saved as a template without choosing OK
    dialog.add_menu_actions[Kind.Scene].trigger()
    names.append(' Sing & pray ')
    entries(dialog.templates_menu)['&Save as Template...'].trigger()
    dialog.reject()

    # THEN: The template is there, and the item has not changed
    assert load_templates(settings) == {'Sing & pray': [camera()]} and not get_actions(openlp.items[2])

    # WHEN: Another item has an action, and gets those of the template
    set_actions(openlp.items[1], [wait(5)])
    dialog = open_dialog(openlp, qtbot, 1)
    entries(dialog.templates_menu)['Sing && pray'].trigger()
    assert len(dialog.rows) == 2
    dialog.rows[1].editor.setEditText('Slides')
    dialog.accept()

    # THEN: They are after its own, and changing them there leaves the template alone
    assert get_actions(openlp.items[1]) == [wait(5), camera('Slides')]
    assert load_templates(settings) == {'Sing & pray': [camera()]}


@pytest.mark.parametrize('answer', [QtWidgets.QMessageBox.Yes, QtWidgets.QMessageBox.No])
def test_replacing_and_deleting_a_template(openlp, obs, settings, qtbot, monkeypatch, answer):
    # GIVEN: A template, and an item with other actions
    is_yes = answer == QtWidgets.QMessageBox.Yes
    save_template(settings, 'Scene', [camera()])
    set_actions(openlp.items[2], [camera('Slides')])
    monkeypatch.setattr(QtWidgets.QInputDialog, 'getText', lambda *arguments, text: ('Scene', True))
    monkeypatch.setattr(QtWidgets.QMessageBox, 'question', lambda *arguments: answer)
    dialog = open_dialog(openlp, qtbot, 2)

    # WHEN: The user saves them with the same name
    entries(dialog.templates_menu)['&Save as Template...'].trigger()

    # THEN: It is replaced if the user says so
    assert load_templates(settings) == {'Scene': [camera('Slides' if is_yes else 'Camera')]}

    # WHEN: The user deletes it
    dialog.templates_menu.aboutToShow.emit()
    delete_menu = next(action.menu() for action in dialog.templates_menu.actions() if action.menu())
    delete_menu.actions()[0].trigger()

    # THEN: That is the same
    assert bool(load_templates(settings)) != is_yes


def test_new_actions_item_gets_the_name_of_the_template(openlp, settings, qtbot):
    # GIVEN: A template, and the window for a new item
    save_template(settings, 'Go on air', [STREAM])
    item = make_actions_item('Actions')
    dialog = open_dialog(openlp, qtbot, 4, items=[*openlp.items, item])

    # WHEN: The template is chosen
    entries(dialog.templates_menu)['Go on air'].trigger()

    # THEN: The item has its name
    assert dialog.name_edit.text() == 'Go on air'

    # WHEN: The user gives it another one, and chooses the template again
    dialog.name_edit.setText('Mine')
    entries(dialog.templates_menu)['Go on air'].trigger()

    # THEN: It keeps that
    assert dialog.name_edit.text() == 'Mine' and len(dialog.rows) == 2


def test_adding_an_item_from_a_template(openlp, settings):
    # GIVEN: The list in the toolbar, without templates
    service_list = openlp.plugin.service_list
    service_list.list.aboutToShow.emit()
    assert not service_list.templates_menu.isEnabled()

    # WHEN: There is one, and it is chosen
    save_template(settings, 'Go on air', [STREAM, wait(5), camera()])
    service_list.list.aboutToShow.emit()
    service_list.templates_menu.actions()[0].trigger()

    # THEN: The service has an item with its name and actions
    item = openlp.manager.service_items[4]['service_item']
    assert is_actions_item(item) and get_actions(item) == [STREAM, wait(5), camera()]
    assert row_text(openlp, 4) == 'Go on air  \u2022 3 actions'


def test_text_of_other_plugins_stays_in_the_list(openlp, monkeypatch):
    """The Interactive Editor shows the verse order of a song behind its title"""
    # GIVEN: Another plugin that adds to the titles in the service, and an item with an action
    original = ServiceManager._repaint_service_list
    set_actions(openlp.items[1], [camera()])
    monkeypatch.delattr(openlp.manager, '_repaint_service_list')

    def repaint(manager):
        result = original(manager)
        manager.service_manager_list.topLevelItem(1).setText(0, 'Slides  \u2022 Short')
        return result
    monkeypatch.setattr(ServiceManager, '_repaint_service_list', repaint)

    # WHEN: The list is drawn, and the plugin adds what the items do
    openlp.manager.repaint_service_list(0, -1)
    openlp.plugin.service_list.show_choices()

    # THEN: Both are there
    assert row_text(openlp, 1) == 'Slides  \u2022 Short  \u2022 1 action'
