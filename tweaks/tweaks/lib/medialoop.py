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
Keeps a video of the Media plugin on the screen when it loops.
"""
from PyQt5 import QtCore

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.ui.media import VlCState, is_looping_playback

from .tweak import Tweak
from .vlcrepeat import REPEATS, repeat

# In milliseconds. VLC tells the time about 4 times a second, so this is at least one time before the end.
NEAR_END = 600
# How long before the end to act. VLC needs some time for it, and at the end it is too late.
MARGIN = 100


class MediaLoop(Tweak):
    """
    OpenLP loops a video by stopping the player at the end and starting it again, which closes and opens VLC's video
    output. That shows as black. Here VLC repeats the video by itself.

    VLC only reads that option when a video starts, but the user can choose to loop or not while it plays. When that is
    no longer what VLC was told, it is made up for just before the end: by going back to the start, or by having OpenLP
    do what it does when a video ended.

    This is for what is live. A theme's video is up to ``ThemeVideo``.
    """
    key = 'media loop'
    readme_section = 'no-black-screen-when-media-loops'
    is_on_by_default = True

    def title(self):
        """
        What it is called in the settings.
        """
        return translate('TweaksPlugin', 'No black screen when media loops')

    def description(self):
        """
        When it helps, for the settings.
        """
        return translate('TweaksPlugin', 'Videos of the Media plugin, with the loop button on.')

    def apply(self):
        """
        Prepare each live video before it plays, and follow its time.
        """
        # The live video that was started here, and whether VLC repeats it
        self.media = None
        self.is_repeating = False
        self.media_controller = Registry().get('media_controller')
        self.player = self.media_controller.vlc_playerpl
        self.timer = QtCore.QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.on_near_end)
        original_play = self.player.play

        def play(controller, output_display):
            if controller.is_live and not controller.media_info.is_background:
                self.prepare(controller)
            return original_play(controller, output_display)
        self.player.play = play
        self.media_controller.vlc_live_media_tick.connect(self.on_tick)

    def remove(self):
        """
        Leave playing to OpenLP again.
        """
        self.media_controller.vlc_live_media_tick.disconnect(self.on_tick)
        self.timer.stop()
        # Uncovers the class's own method
        del self.player.play

    def prepare(self, controller):
        """
        Tell VLC whether to repeat the video, before it plays.
        """
        is_new = controller.vlc_media is not self.media
        if not is_new and controller.vlc_media_listPlayer.get_state() in (VlCState.Playing, VlCState.Paused):
            # It goes on, and VLC does not read the option again
            return
        is_wanted = is_looping_playback(controller)
        if is_wanted or not is_new:
            repeat(controller.vlc_media, REPEATS if is_wanted else 0)
        self.media = controller.vlc_media
        self.is_repeating = is_wanted

    def time_left(self):
        """
        :return: The milliseconds until the end of the live video, or None when there is nothing to make up for there.
        """
        live = self.media_controller.live_controller
        if self.media is None or getattr(live, 'vlc_media', None) is not self.media or \
                self.media_controller.current_media_players.get(live.controller_type) is not self.player or \
                not live.media_info.is_playing or is_looping_playback(live) == self.is_repeating:
            return None
        length = live.vlc_media_player.get_length()
        if length <= 0:
            length = live.media_info.length
        left = length - live.vlc_media_player.get_time()
        return left if left <= NEAR_END else None

    def on_tick(self):
        """
        Wait for the end of the video, when something has to happen there.
        """
        left = self.time_left()
        if left is not None and not self.timer.isActive():
            self.timer.start(max(0, left - MARGIN))

    def on_near_end(self):
        """
        Stop a video that VLC would repeat, or go back to the start of one that it would not.
        """
        # The user can have changed it, or gone to another time, since
        if self.time_left() is None:
            return
        if self.is_repeating:
            self.media_controller.vlc_live_media_stop.emit()
        else:
            self.media_controller.live_controller.vlc_media_player.set_time(0)
