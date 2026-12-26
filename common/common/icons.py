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
The icons of the designers, from the fonts that come with OpenLP.
"""
import qtawesome as qta

from openlp.core.ui.icons import UiIcons
from openlp.core.ui.style import is_ui_theme_dark

ICONS = {
    'add': 'mdi.plus', 'align_center': 'mdi.format-align-center', 'align_justify': 'mdi.format-align-justify',
    'align_left': 'mdi.format-align-left', 'align_right': 'mdi.format-align-right', 'apply': 'mdi.check',
    'back': 'mdi.arrange-send-backward', 'bottom': 'mdi.format-vertical-align-bottom', 'browser': 'mdi.open-in-new',
    'caps': 'mdi.format-letter-case-upper', 'center_h': 'mdi.format-horizontal-align-center',
    'center_v': 'mdi.format-vertical-align-center', 'clock': 'mdi.clock-outline', 'code': 'mdi.code-tags',
    'control': 'mdi.message-text-outline', 'copy': 'mdi.content-copy', 'duplicate': 'mdi.content-duplicate',
    'error': 'mdi.alert-circle-outline', 'export': 'mdi.upload', 'fill_width': 'mdi.arrow-expand-horizontal',
    'front': 'mdi.arrange-bring-forward', 'image': 'mdi.image-outline', 'import': 'mdi.download',
    'convert': 'mdi.file-code-outline', 'landscape': 'mdi.monitor',
    'locked': 'mdi.lock-outline', 'message': 'mdi.message-text-outline', 'middle': 'mdi.format-vertical-align-center',
    'order': 'mdi.format-list-numbered', 'paste': 'mdi.content-paste', 'pause': 'mdi.pause', 'play': 'mdi.play',
    'portrait': 'mdi.tablet-android', 'redo': 'mdi.redo', 'reset': 'mdi.restore', 'save': 'mdi.content-save-outline',
    'search': 'mdi.magnify', 'service': 'mdi.view-list', 'shape': 'mdi.shape-outline', 'slide': 'mdi.text-box-outline',
    'snap': 'mdi.magnet', 'song': 'mdi.playlist-music', 'stage': 'mdi.monitor-edit', 'text': 'mdi.format-text',
    'timer': 'mdi.timer-outline', 'top': 'mdi.format-vertical-align-top', 'undo': 'mdi.undo',
    # Of themes
    'background': 'mdi.image-area', 'circular': 'mdi.circle-double', 'down': 'mdi.arrow-down',
    'down_right': 'mdi.arrow-bottom-right', 'fits': 'mdi.check-circle-outline', 'footer': 'mdi.page-layout-footer',
    'full': 'mdi.fullscreen', 'gradient': 'mdi.gradient', 'left_half': 'mdi.dock-left', 'library': 'mdi.folder-image',
    'lower_third': 'mdi.dock-bottom', 'right': 'mdi.arrow-right', 'right_half': 'mdi.dock-right',
    'solid': 'mdi.square', 'stream': 'mdi.access-point', 'swap': 'mdi.swap-horizontal', 'theme': 'mdi.palette-outline',
    'transition': 'mdi.transition', 'transparent': 'mdi.checkerboard', 'up_right': 'mdi.arrow-top-right',
    'video': 'mdi.video-outline', 'warning': 'mdi.alert-outline',
}


def icon(name):
    """
    :param str name: One of :data:`ICONS`, or else one of OpenLP's own.
    """
    # First, as it sets qtawesome's default colour from the palette
    icons = UiIcons()
    if name in ICONS:
        return qta.icon(ICONS[name], **({'color': 'white'} if is_ui_theme_dark() else {}))
    return getattr(icons, name)
