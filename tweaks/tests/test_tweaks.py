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
Tests for the plugin: which tweaks it applies, choosing them, and what each one does.
"""
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from PyQt5 import QtWidgets

from openlp.core.lib.plugin import PluginStatus
from openlp.core.lib.serviceitem import ItemCapabilities
from openlp.core.ui import DisplayControllerType, HideMode
from openlp.core.ui.media import MediaType, VlCState
from openlp.core.ui.media.vlcplayerpl import VlcPlayerPL
from tweaks import tweaksplugin
from tweaks.lib.hiddenvideo import HiddenVideo
from tweaks.lib.medialoop import MediaLoop
from tweaks.lib.themevideo import ThemeVideo
from tweaks.lib.tweak import Tweak
from tweaks.tweaksplugin import TweaksPlugin, is_supported

SETTING = ThemeVideo.setting()


@pytest.fixture
def player(settings, state, registry, monkeypatch):
    """The media player for videos, with a load() that always works."""
    monkeypatch.setattr(tweaksplugin, 'get_version', lambda: {'version': '3.1.7'})
    monkeypatch.setattr(VlcPlayerPL, 'load', lambda self, controller, output_display, file: file != 'broken.mp4')
    player = VlcPlayerPL(None)
    registry.register('media_controller', MediaController(player))
    return player


def options_after_load(player, file='video.mp4', is_background=True, is_theme_background=True,
                       media_type=MediaType.Video):
    """The options a video gets when OpenLP loads it"""
    media_info = SimpleNamespace(is_background=is_background, is_theme_background=is_theme_background,
                                 media_type=media_type)
    controller = SimpleNamespace(media_info=media_info, vlc_media=MagicMock())
    assert player.load(controller, None, file) is (file != 'broken.mp4')
    return [call.args[0] for call in controller.vlc_media.item_at_index.return_value.add_option.call_args_list]


@pytest.mark.parametrize('version, supported', [
    ('3.1.7', True), ('3.1.8.dev2', True), ('3.1.6', False), ('3.2.0', False), ('4.0.0', False), (None, False)])
def test_supported_versions(version, supported):
    # GIVEN: A version of OpenLP
    # WHEN: The plugin looks whether it can work with it
    # THEN: Only 3.1.7 and later 3.1.x are supported
    assert is_supported(version) is supported


def test_other_versions_disable_the_plugin(player, monkeypatch):
    # GIVEN: Another OpenLP than 3.1.x
    monkeypatch.setattr(tweaksplugin, 'get_version', lambda: {'version': '3.2.0'})

    # WHEN: The plugin is made
    # THEN: It is disabled
    assert TweaksPlugin().status == PluginStatus.Disabled


def test_theme_video_repeats(player):
    # GIVEN: The plugin, switched on
    TweaksPlugin().initialise()

    # WHEN: A theme's video is loaded
    # THEN: VLC is told to repeat it
    assert options_after_load(player) == [':input-repeat=65535']


@pytest.mark.parametrize('video', [
    {'is_background': False, 'is_theme_background': False},   # Of the Media plugin
    {'is_background': False},                                 # The same, previewed while the theme has a video
    {'media_type': MediaType.Audio},                          # The audio of a song, which replaces the theme's video
    {'file': 'broken.mp4'},
])
def test_others_do_not_repeat(player, video):
    # GIVEN: The plugin, switched on
    TweaksPlugin().initialise()

    # WHEN: A video that is not a theme's background on live is loaded
    # THEN: VLC is not told to repeat it
    assert options_after_load(player, **video) == []


def test_choice_is_kept(player, settings):
    # GIVEN: The tweak was turned off in an earlier session
    settings.setValue(SETTING, False)

    # WHEN: The plugin is switched on
    TweaksPlugin().initialise()

    # THEN: VLC is not told to repeat a theme's video
    assert options_after_load(player) == []


def test_switching_the_plugin_off_and_on(player):
    # GIVEN: The plugin, switched on
    plugin = TweaksPlugin()
    plugin.initialise()

    # WHEN: It is switched off
    plugin.toggle_status(PluginStatus.Inactive)

    # THEN: OpenLP loads videos in its own way again
    assert options_after_load(player) == []
    assert 'load' not in vars(player)

    # WHEN: It is switched on again
    plugin.toggle_status(PluginStatus.Active)

    # THEN: VLC is told to repeat a theme's video
    assert options_after_load(player) == [':input-repeat=65535']


def test_choosing_in_the_settings(player, settings, registry, qtbot):
    # GIVEN: The plugin's page in the settings, with the tweak turned on
    form = QtWidgets.QWidget()
    qtbot.addWidget(form)
    form.register_post_process = lambda function: registry.execute(function)
    registry.register('settings_form', form)
    plugin = TweaksPlugin()
    plugin.create_settings_tab(form)
    plugin.initialise()
    check_box = plugin.settings_tab.check_boxes[ThemeVideo.key]
    assert check_box.isChecked()

    # WHEN: It is turned off, and the settings are cancelled
    check_box.setChecked(False)
    plugin.settings_tab.cancel()

    # THEN: It is still turned on
    assert check_box.isChecked()

    # WHEN: It is turned off, and then on, and the settings are saved
    for is_on, options in ((False, []), (True, [':input-repeat=65535'])):
        check_box.setChecked(is_on)
        plugin.settings_tab.save()

        # THEN: The choice is kept, and used for the next video
        assert settings.value(SETTING) is is_on
        assert options_after_load(player) == options


def test_failing_tweak_does_not_stop_the_others(player):
    # GIVEN: A tweak that cannot be applied, before the others
    class Failing(Tweak):
        key = 'theme video'

        def apply(self):
            raise AttributeError
    plugin = TweaksPlugin()
    failing = Failing()
    plugin.tweaks.insert(0, failing)

    # WHEN: The plugin is switched on
    plugin.initialise()

    # THEN: Only that tweak is not applied
    assert not failing.is_applied
    assert options_after_load(player) == [':input-repeat=65535']


def test_tweaks_are_described(player):
    # GIVEN: All tweaks, and the README
    keys = [tweak.key for tweak in tweaksplugin.TWEAKS]
    assert len(set(keys)) == len(keys) and 'status' not in keys
    readme = (Path(__file__).parents[1] / 'README.md').read_text(encoding='utf-8')
    sections = [heading.lower().replace(' ', '-') for heading in re.findall('^### (.*)$', readme, re.MULTILINE)]

    # WHEN: Each is looked up
    for tweak in TweaksPlugin().tweaks:
        # THEN: It has a name and a description, and the README has the section that it links to
        assert tweak.title() and tweak.description()
        assert tweak.readme_section in sections


class MediaController:
    """OpenLP's, as far as the tweak uses it"""
    def __init__(self, player):
        self.vlc_playerpl = player
        self.loaded = []
        self.will_autoplay_media = True
        self.current_media_players = {}
        self.calls = []
        self.live_kill_timer = MagicMock(**{'isActive.return_value': False})
        self.vlc_live_media_tick, self.vlc_live_media_stop = MagicMock(), MagicMock()
        self.live_controller = SimpleNamespace(
            controller_type=DisplayControllerType.Live, current_hide_mode=None, vlc_media=None,
            output_has_changed=MagicMock(), vlc_media_player=MagicMock(**{'is_playing.return_value': True}))

    def media_blank(self, message):
        self.calls.append('blank')

    def media_unblank(self, message):
        self.calls.append('unblank')

    def _media_set_visibility(self, controller, is_visible):
        self.calls.append(is_visible)

    def decide_autoplay(self, service_item, controller):
        pass

    def load_video(self, source, service_item, is_theme_background=False):
        self.loaded.append(service_item.video_file_name)
        if source == DisplayControllerType.Live:
            self.current_media_players[source] = self.vlc_playerpl
            self.live_controller.vlc_media = object()
            self.live_controller.media_info = SimpleNamespace(
                file_info=[service_item.video_file_name], is_background=is_theme_background, length=4000,
                is_theme_background=is_theme_background, media_type=MediaType.Video, is_playing=True)
        return True


@pytest.fixture
def media(player, registry):
    return registry.get('media_controller')


def song(video, *capabilities):
    capabilities += (ItemCapabilities.HasBackgroundVideo,)
    return SimpleNamespace(video_file_name=video, media_length=0, is_capable=lambda name: name in capabilities)


@pytest.fixture
def video(tmp_path):
    for name, content in (('one/a.mp4', 'video'), ('two/a.mp4', 'video'), ('three/a.mp4', 'longer video'),
                          ('one/b.mp4', 'video')):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(content)
    return tmp_path


def show(media, item, source=DisplayControllerType.Live, is_theme_background=True):
    """
    :return: Whether OpenLP loads a video for it.
    """
    before = len(media.loaded)
    assert media.load_video(source, item, is_theme_background)
    return len(media.loaded) > before


@pytest.mark.parametrize('next_video, is_loaded', [
    ('one/a.mp4', False), ('two/a.mp4', False), ('three/a.mp4', True), ('one/b.mp4', True), ('gone/a.mp4', True)])
def test_same_video_plays_on(media, video, next_video, is_loaded):
    # GIVEN: A song with a video in its theme, live
    TweaksPlugin().initialise()
    assert show(media, song(video / 'one/a.mp4'))
    item = song(video / next_video)

    # WHEN: Another song goes live
    # THEN: The video is only loaded when it is another one, and otherwise plays on
    assert show(media, item) is is_loaded
    assert is_loaded or item.media_length == 4000


@pytest.mark.parametrize('change', [
    lambda media: setattr(media.live_controller, 'current_hide_mode', HideMode.Blank),
    lambda media: setattr(media.live_controller.media_info, 'is_playing', False),
    lambda media: setattr(media.live_controller.media_info, 'is_background', False),
    lambda media: setattr(media, 'will_autoplay_media', False),
    lambda media: media.live_kill_timer.isActive.configure_mock(return_value=True),
    lambda media: media.live_controller.vlc_media_player.is_playing.configure_mock(return_value=False),
    lambda media: media.current_media_players.clear(),
])
def test_video_that_is_not_simply_playing_is_loaded(media, video, change):
    # GIVEN: A song with a video in its theme, live, and something that has happened to the video since
    TweaksPlugin().initialise()
    show(media, song(video / 'one/a.mp4'))
    change(media)

    # WHEN: A song with the same video goes live
    # THEN: The video is loaded
    assert show(media, song(video / 'one/a.mp4'))


def test_other_items_are_loaded(media, video):
    # GIVEN: A song with a video in its theme, live
    TweaksPlugin().initialise()
    same = song(video / 'one/a.mp4')
    show(media, same)

    # WHEN: The video is for the preview, a song with audio, or an item of the Media plugin
    # THEN: It is loaded each time
    assert show(media, same, source=DisplayControllerType.Preview)
    assert show(media, song(video / 'one/a.mp4', ItemCapabilities.HasBackgroundAudio))
    assert show(media, same, is_theme_background=False)


def test_turning_it_on_loads_the_video_once_more(media, video, settings):
    """The video that is playing then does not repeat by itself"""
    # GIVEN: A theme's video that was loaded before the tweak was turned on
    settings.setValue(SETTING, False)
    plugin = TweaksPlugin()
    plugin.initialise()
    item = song(video / 'one/a.mp4')
    show(media, item)

    # WHEN: The tweak is turned on
    settings.setValue(SETTING, True)
    plugin.config_update()

    # THEN: The same video is loaded once, and plays on after that
    assert show(media, item)
    assert not show(media, item)
    plugin.config_update()
    assert not show(media, item)

    # WHEN: The tweak is turned off
    settings.setValue(SETTING, False)
    plugin.config_update()

    # THEN: The video is loaded each time, as OpenLP does
    assert show(media, item)
    assert 'load_video' not in vars(media) and 'load' not in vars(media.vlc_playerpl)


@pytest.fixture
def hide(media, registry, video):
    """Hides or shows the screen as OpenLP's live controller does, while a theme's video plays."""
    show(media, song(video / 'one/a.mp4'))
    # As OpenLP does
    registry.register_function('songs_blank', media.media_blank)
    registry.register_function('songs_unblank', media.media_unblank)

    def hide(name, mode, is_live=True):
        media.calls.clear()
        if mode is None:
            registry.execute(f'{name}_unblank', ['item', is_live])
        else:
            registry.execute(f'{name}_blank', ['item', is_live, mode])
        return media.calls
    return hide


@pytest.mark.parametrize('name', ['songs', 'custom', 'bibles'])
def test_hidden_video_comes_back(hide, name):
    # GIVEN: The plugin, switched on, and an item with a video in its theme
    TweaksPlugin().initialise()

    # WHEN: The screen is hidden in each way, and shown again
    # THEN: The video is only shown again when just the theme is on the screen
    assert hide(name, HideMode.Blank) == ['blank']
    assert hide(name, HideMode.Theme) == ['blank', True]
    assert hide(name, HideMode.Screen) == ['blank']
    assert hide(name, None) == ['unblank']


@pytest.mark.parametrize('change', [
    lambda media: setattr(media.live_controller.media_info, 'is_theme_background', False),
    lambda media: setattr(media.live_controller.media_info, 'is_background', False),
    lambda media: media.live_kill_timer.isActive.configure_mock(return_value=True),
    lambda media: media.current_media_players.clear(),
])
def test_other_videos_are_left_to_openlp(hide, media, change):
    # GIVEN: A video that OpenLP shows itself, or none
    TweaksPlugin().initialise()
    change(media)

    # WHEN: Only the theme is shown
    # THEN: The plugin does nothing
    assert hide('songs', HideMode.Theme) == ['blank']


def test_preview_does_not_show_a_video(hide):
    # GIVEN: The plugin, switched on
    TweaksPlugin().initialise()

    # WHEN: Only the theme is shown in the preview
    # THEN: No video is shown
    assert True not in hide('songs', HideMode.Theme, is_live=False)


def test_turning_off_hidden_video(hide, settings):
    # GIVEN: The plugin, switched on
    plugin = TweaksPlugin()
    plugin.initialise()

    # WHEN: The tweak is turned off
    settings.setValue(HiddenVideo.setting(), False)
    plugin.config_update()

    # THEN: OpenLP hides videos in its own way again
    assert hide('songs', HideMode.Theme) == ['blank']
    assert hide('custom', HideMode.Theme) == [] and hide('custom', None) == []


class LiveMedia:
    """A video of the Media plugin that is live, 10 seconds long"""
    def __init__(self, media, settings):
        self.settings = settings
        self.controller = media.live_controller
        self.player = media.vlc_playerpl
        self.stop = media.vlc_live_media_stop.emit
        self.time = 0
        self.state = VlCState.NothingSpecial
        media.current_media_players[DisplayControllerType.Live] = self.player
        self.controller.is_live = True
        self.controller.media_info = SimpleNamespace(is_background=False, is_playing=False, length=10000)
        self.controller.vlc_media = MagicMock()
        self.controller.vlc_media_listPlayer = SimpleNamespace(get_state=lambda: self.state)
        self.controller.vlc_media_player = MagicMock(**{'get_time.side_effect': lambda: self.time,
                                                        'get_length.return_value': 10000})

    def loop(self, is_on):
        self.settings.setValue('media/live loop', is_on)

    def play(self):
        assert self.player.play(self.controller, None)
        self.state, self.controller.media_info.is_playing = VlCState.Playing, True

    def options(self):
        add_option = self.controller.vlc_media.item_at_index.return_value.add_option
        return [call.args[0] for call in add_option.call_args_list]

    def seeks(self):
        return [call.args[0] for call in self.controller.vlc_media_player.set_time.call_args_list]


@pytest.fixture
def live_media(media, settings, monkeypatch):
    monkeypatch.setattr(VlcPlayerPL, 'play', lambda self, controller, output_display: True)
    return LiveMedia(media, settings)


@pytest.fixture
def media_loop(live_media):
    plugin = TweaksPlugin()
    plugin.initialise()
    return next(tweak for tweak in plugin.tweaks if isinstance(tweak, MediaLoop))


@pytest.mark.parametrize('is_on, options', [(True, [':input-repeat=65535']), (False, [])])
def test_media_repeats_when_chosen(live_media, media_loop, is_on, options):
    # GIVEN: A video of the Media plugin, with the loop button on or off
    live_media.loop(is_on)

    # WHEN: It plays
    live_media.play()

    # THEN: VLC is only told to repeat it when the button is on
    assert live_media.options() == options

    # WHEN: It gets close to its end
    live_media.time = 9800
    media_loop.on_tick()

    # THEN: There is nothing to do then
    assert not media_loop.timer.isActive()


@pytest.mark.parametrize('change', [
    lambda controller: setattr(controller, 'is_live', False),
    lambda controller: setattr(controller.media_info, 'is_background', True),
])
def test_media_loop_leaves_others_alone(live_media, media_loop, change):
    # GIVEN: Something else than a video of the Media plugin on live, with the loop button on
    live_media.loop(True)
    change(live_media.controller)

    # WHEN: It plays
    live_media.play()

    # THEN: VLC is not told to repeat it
    assert live_media.options() == []


def test_media_ends_when_loop_is_turned_off(live_media, media_loop):
    # GIVEN: A video that repeats
    live_media.loop(True)
    live_media.play()

    # WHEN: The loop button is turned off, halfway through the video
    live_media.loop(False)
    live_media.time = 5000
    media_loop.on_tick()

    # THEN: There is nothing to do yet
    assert not media_loop.timer.isActive()

    # WHEN: The end is near
    live_media.time = 9500
    media_loop.on_tick()

    # THEN: The plugin waits for the very end, and stops the video there
    assert media_loop.timer.isActive()
    media_loop.on_near_end()
    live_media.stop.assert_called_once_with()

    # WHEN: The video is played again
    # Played again, it does not repeat
    live_media.state = VlCState.Stopped
    live_media.play()

    # THEN: VLC is told not to repeat it
    assert live_media.options() == [':input-repeat=65535', ':input-repeat=0']


def test_media_goes_back_when_loop_is_turned_on(live_media, media_loop):
    # GIVEN: A video that plays once
    live_media.loop(False)
    live_media.play()

    # WHEN: The loop button is turned on, and the end is near
    live_media.loop(True)
    live_media.time = 9500
    media_loop.on_near_end()

    # THEN: The video goes back to its start, and is not stopped
    assert live_media.seeks() == [0]
    live_media.stop.assert_not_called()


def test_paused_media_keeps_what_vlc_was_told(live_media, media_loop):
    # GIVEN: A video that plays once, paused
    live_media.loop(False)
    live_media.play()
    live_media.state = VlCState.Paused

    # WHEN: The loop button is turned on, and the video plays on
    live_media.loop(True)
    live_media.play()

    # THEN: VLC is told nothing, as it only listens when a video starts
    assert live_media.options() == [] and not media_loop.is_repeating


@pytest.mark.parametrize('change', [
    lambda live_media: live_media.loop(True),
    lambda live_media: setattr(live_media, 'time', 2000),
    lambda live_media: setattr(live_media.controller.media_info, 'is_playing', False),
    lambda live_media: setattr(live_media.controller, 'vlc_media', MagicMock()),
])
def test_media_is_checked_again_at_the_end(live_media, media_loop, change):
    # GIVEN: A repeating video near its end, with the loop button just turned off
    live_media.loop(True)
    live_media.play()
    live_media.loop(False)
    live_media.time = 9500
    media_loop.on_tick()

    # WHEN: Something changes in the last moment
    change(live_media)
    media_loop.on_near_end()

    # THEN: The video is not stopped
    live_media.stop.assert_not_called()


def test_turning_off_media_loop(live_media, media_loop):
    # GIVEN: The tweak is turned off
    media_loop.set_applied(False)

    # WHEN: A video plays with the loop button on
    live_media.loop(True)
    live_media.play()

    # THEN: OpenLP plays it in its own way
    assert live_media.options() == [] and 'play' not in vars(live_media.player)
