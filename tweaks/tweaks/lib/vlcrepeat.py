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
Has VLC repeat a video by itself.

This is an option of the video, not of VLC as "VLC arguments" in OpenLP's settings are: those would repeat every video.
"""
import logging

log = logging.getLogger(__name__)

# VLC's own limit. It is over 7 days of a video of 10 seconds, and OpenLP starts the video again after that.
REPEATS = 65535


def repeat(media_list, times=REPEATS):
    """
    Have VLC repeat the only video in a list, from the next time that it starts. The last call counts.

    :param media_list: The ``vlc.MediaList``.
    :param times: How many times, or 0 to play it once.
    """
    media_list.lock()
    try:
        media = media_list.item_at_index(0)
    finally:
        media_list.unlock()
    if media is None:
        log.warning('No video to repeat')
        return
    media.add_option(f':input-repeat={times}')
