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
Shows the blocks of themes wherever OpenLP shows a theme: on the screens, in its previews and on the pictures of themes.

OpenLP gives each of its displays a theme and then the slides. This adds to those two functions of the display, and to
those that show something else instead. A display is only changed once it gets a theme with blocks.
"""
import copy
import functools
import json
import logging
from pathlib import Path

from openlp.core.common.registry import Registry
from openlp.core.display.window import DisplayWindow

from .blocks import BLOCKS, HIDE_FOOTER, clean_blocks
from .common.samples import SONG, get_live_state, get_state
from .common.webview import WEB as COMMON_WEB
from .pictures import PICTURES, as_addresses, clean_pictures, used_pictures
from .themes import screen_size

log = logging.getLogger(__name__)

WEB = Path(__file__).resolve().parent / 'web'
# How long a text takes to change, when the theme has a transition
FADE = 400
OTHER_CONTENT = 'load_images', 'finish_with_current_item', 'set_single_image', 'set_single_image_data', \
    'set_startup_screen'
_is_installed = False


def page_script():
    """
    What the display page needs to draw blocks.
    """
    # Without the rules for the whole page, which are for stages
    style = '\n'.join(line for line in (COMMON_WEB / 'stage.css').read_text(encoding='utf-8').splitlines()
                      if line.startswith(('.sd-', '@')))
    return '\n'.join((f'window.THEME_BLOCKS_STYLE = {json.dumps(style)};',
                      (COMMON_WEB / 'stage.js').read_text(encoding='utf-8'),
                      (WEB / 'blocks.js').read_text(encoding='utf-8')))


def get_settings(theme):
    """
    What the page has to know about a theme, or None when that has nothing of this plugin.
    """
    blocks, hides_footer = clean_blocks(getattr(theme, BLOCKS, None)), getattr(theme, HIDE_FOOTER, False) is True
    if not blocks and not hides_footer:
        return None
    # (Also in a small preview, of which OpenLP makes the page smaller)
    width, height = screen_size()
    return {'blocks': blocks, 'hide_footer': hides_footer, 'width': width, 'height': height,
            'pictures': as_addresses(used_pictures(clean_pictures(getattr(theme, PICTURES, None)), blocks)),
            'fade': FADE if theme.display_slide_transition else 0}


def is_active():
    """
    Whether the plugin is switched on.
    """
    plugin = Registry().get('theme_designer_plugin')
    return bool(plugin and plugin.is_active())


def _controllers():
    """
    OpenLP's controllers of what is live and in the preview, as far as they are there.
    """
    names = 'live_controller', 'preview_controller'
    return [controller for controller in (Registry().get(name) for name in names) if controller]


def _displays_of(controller):
    """
    The screens of a controller, and its own small picture of them.
    """
    return [*(getattr(controller, 'displays', None) or []), getattr(controller, 'preview_display', None)]


def _state_for(display):
    """
    What a display shows, or a sample when it is for the picture of a theme. None when it is not a text.
    """
    for controller in _controllers():
        if display in _displays_of(controller):
            item = controller.service_item
            return get_live_state({}, controller) if item and item.is_text() else None
    return get_state(SONG)


def _show(display):
    """
    Show the blocks of the theme that the display has.
    """
    settings = getattr(display, '_theme_blocks', None)
    state = _state_for(display) if settings and is_active() else None
    if not state:
        _clear(display)
        return
    if not getattr(display, '_has_theme_blocks', False):
        display._run_javascript(page_script())
        display._has_theme_blocks = True
    display._run_javascript(f'ThemeBlocks.show({json.dumps(settings)}, {json.dumps(state, default=str)})')


def _clear(display):
    """
    Remove the blocks from a display that has them.
    """
    if getattr(display, '_has_theme_blocks', False):
        display._run_javascript('ThemeBlocks.clear()')


def _wrap_set_theme(original):
    """
    Remember the blocks of the theme, which are shown with the slides that come after it.
    """
    @functools.wraps(original)
    def set_theme(self, theme, *args, **kwargs):
        try:
            self._theme_blocks = get_settings(theme)
        except Exception:
            self._theme_blocks = None
            log.exception('Could not get the blocks of the theme')
        if hasattr(theme, PICTURES):
            # The page gets them with the blocks, and OpenLP would give them to it as well
            theme = copy.copy(theme)
            delattr(theme, PICTURES)
        return original(self, theme, *args, **kwargs)
    return set_theme


def _wrap_load_verses(original):
    """
    Show the blocks with the slides.
    """
    @functools.wraps(original)
    def load_verses(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        try:
            _show(self)
        except Exception:
            log.exception('Could not show the blocks of the theme')
        return result
    return load_verses


def _wrap_other_content(original):
    """
    Remove the blocks when the slides make place for something else.
    """
    @functools.wraps(original)
    def show_other_content(self, *args, **kwargs):
        _clear(self)
        return original(self, *args, **kwargs)
    return show_other_content


def install():
    """
    Add the blocks to OpenLP's displays. This is done once, for as long as it runs: they do nothing while the plugin is
    inactive.
    """
    global _is_installed
    if _is_installed:
        return
    _is_installed = True
    DisplayWindow.set_theme = _wrap_set_theme(DisplayWindow.set_theme)
    DisplayWindow.load_verses = _wrap_load_verses(DisplayWindow.load_verses)
    for name in OTHER_CONTENT:
        setattr(DisplayWindow, name, _wrap_other_content(getattr(DisplayWindow, name)))


def refresh(is_on):
    """
    Show the blocks on what is live and in the preview, or remove them, when the plugin is turned on or off.
    """
    for controller in _controllers():
        for display in _displays_of(controller):
            if display:
                _show(display) if is_on else _clear(display)
