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
What the plugin does with themes: a design is a dictionary with the attributes of OpenLP's ``Theme``, so that it can be
compared and copied. Its ``background_filename`` is where the file is now, which is only copied to the theme when that
is saved.
"""
import copy
import logging
import shutil
from pathlib import Path

from PyQt5 import QtCore

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry
from openlp.core.display.screens import ScreenList
from openlp.core.lib.theme import HorizontalType, Theme, VerticalType
from openlp.core.state import State

from .blocks import BLOCKS, HIDE_FOOTER, clean_blocks
from .common.library import IMAGE, VIDEO

from .pictures import PICTURES, clean_pictures, used_pictures

log = logging.getLogger(__name__)

USER_ROLE = QtCore.Qt.ItemDataRole.UserRole
MAIN, FOOTER, BACKGROUND, TRANSITION = 'main', 'footer', 'background', 'transition'
AREAS = MAIN, FOOTER
SOLID, GRADIENT, TRANSPARENT, STREAM = 'solid', 'gradient', 'transparent', 'stream'
FILE_KINDS = IMAGE, VIDEO
PLACE = 'x', 'y', 'width', 'height'
# Names that OpenLP has another meaning for
RESERVED_NAMES = '-1', 'None'
# What a name cannot have, as in OpenLP's own wizard
NAME_PATTERN = r'[^/\\?*|<>\[\]":+%]+'
BLOCK_SIZE = 1024 * 1024
# Where the areas are with a layout, as parts of the screen: x, y, width and height
LAYOUTS = {
    'third': {MAIN: (.0833, .65, .8334, .19), FOOTER: (.0833, .86, .8334, .1)},
    'left': {MAIN: (.05, .11, .43, .72), FOOTER: (.05, .86, .43, .1)},
    'right': {MAIN: (.52, .11, .43, .72), FOOTER: (.52, .86, .43, .1)},
    'margins': {MAIN: (.0833, .11, .8334, .72), FOOTER: (.0833, .86, .8334, .1)},
}


class ThemeError(Exception):
    """
    A theme cannot be saved. The text is for the user.
    """


def tr(text):
    """
    Translate a text of the plugin.
    """
    return translate('ThemeDesignerPlugin', text)


def screen_size():
    """
    The width and height of the screen that themes are for.
    """
    geometry = ScreenList().current.display_geometry
    return geometry.width(), geometry.height()


# ---- Designs ---------------------------------------------------------------------------------------------------------

def to_design(theme):
    """
    The design of a theme. It always has the settings of this plugin, also when the theme does not.
    """
    design = copy.deepcopy(vars(theme))
    design[BLOCKS] = clean_blocks(design.get(BLOCKS))
    design[HIDE_FOOTER] = design.get(HIDE_FOOTER) is True
    design[PICTURES] = clean_pictures(design.get(PICTURES))
    return design


def to_theme(design):
    """
    The theme of a design.
    """
    theme = Theme()
    # A theme without anything of this plugin stays as OpenLP makes it
    values = copy.deepcopy(design)
    # Undo can need the others
    values[PICTURES] = used_pictures(values.get(PICTURES) or [], values.get(BLOCKS) or [])
    vars(theme).update({name: value for name, value in values.items()
                        if value or name not in (BLOCKS, HIDE_FOOTER, PICTURES)})
    return theme


def get_place(design, area):
    """
    Where an area is, as x, y, width and height in pixels.
    """
    # OpenLP's default place can have half pixels
    return tuple(round(design[f'font_{area}_{name}']) for name in PLACE)


def make_place(area, x, y, width, height):
    """
    The settings that put an area at a place, on the screen.
    """
    screen_width, screen_height = screen_size()
    x, y = (max(0, min(value, whole - 10)) for value, whole in ((x, screen_width), (y, screen_height)))
    values = x, y, max(10, min(width, screen_width - x)), max(10, min(height, screen_height - y))
    settings = {f'font_{area}_{name}': round(value) for name, value in zip(PLACE, values)}
    return dict(settings, **{f'font_{area}_override': True})


def default_place(area):
    """
    The settings that leave the place of an area to OpenLP.
    """
    # A new theme has these places
    theme = to_design(Theme())
    names = [f'font_{area}_{name}' for name in (*PLACE, 'override')]
    return {name: theme[name] for name in names}


def make_layout(name):
    """
    The settings that put both areas in a layout.

    :param name: One of LAYOUTS, or 'full' for OpenLP's default.
    """
    if name == 'full':
        return {**default_place(MAIN), **default_place(FOOTER)}
    width, height = screen_size()
    settings = {}
    for area, (x, y, w, h) in LAYOUTS[name].items():
        settings.update(make_place(area, x * width, y * height, w * width, h * height))
    return settings


def get_look(design):
    """
    All settings of a design but its name and the places of the areas, to give to another one.
    """
    places = [f'font_{area}_{name}' for area in AREAS for name in (*PLACE, 'override')]
    return {name: copy.deepcopy(value) for name, value in design.items()
            if name.startswith(('background_', 'font_', 'display_')) and name not in places}


def get_looks():
    """
    What a new theme can start from, as (name, design) pairs.
    """
    scale = screen_size()[1] / 1080

    def make(layout, size, footer_size=18, **settings):
        """
        A design with these settings, and sizes for this screen.
        """
        design = to_design(Theme())
        design.update(make_layout(layout), font_main_size=round(size * scale),
                      font_footer_size=round(footer_size * scale), font_main_shadow_size=2,
                      display_horizontal_align=HorizontalType.Center, display_vertical_align=VerticalType.Middle)
        design.update(settings)
        return design
    left = {'display_horizontal_align': HorizontalType.Left, 'font_main_line_adjustment': 10}
    looks = [(tr('Plain'), make('full', 60)),
             (tr('Gradient'), make('margins', 60, background_type=GRADIENT, background_direction='leftTop',
                                   background_start_color='#16324f', background_end_color='#c8553d',
                                   font_main_bold=True, **left)),
             (tr('Scripture'), make('margins', 54, 22, background_color='#f4efe4', font_main_name='Georgia',
                                    font_main_color='#2b2620', font_main_shadow=False, font_footer_name='Georgia',
                                    font_footer_color='#9b4a2c', font_footer_italics=True, **left)),
             (tr('Lower Third'), make('third', 44, background_type=TRANSPARENT, font_main_bold=True,
                                      font_main_outline=True, display_vertical_align=VerticalType.Bottom)),
             (tr('Right Half'), make('right', 48, background_type=GRADIENT, background_direction='horizontal',
                                     background_start_color='#0b1d2a', background_end_color='#1f6f78', **left))]
    images = used_files(IMAGE)
    if images:
        looks.insert(1, (tr('Picture'), make('margins', 60, background_type=IMAGE, background_filename=images[0])))
    return looks


def used_files(kind):
    """
    The images or videos that are the background of a theme, each once.

    :param kind: IMAGE or VIDEO
    """
    manager = Registry().get('theme_manager')
    files = []
    for name in manager.get_theme_names():
        theme = manager.get_theme_data(name)
        if theme.background_type == kind and theme.background_filename:
            path = Path(theme.background_filename)
            # The same file can be in several themes
            if path.is_file() and (path.name, path.stat().st_size) not in [(file.name, file.stat().st_size)
                                                                           for file in files]:
                files.append(path)
    return files


# ---- Saving ----------------------------------------------------------------------------------------------------------

def clean_name(name):
    """
    A name as it can be on disk: Windows leaves out dots and spaces at the end.
    """
    return name.strip().rstrip('. ')


def is_default(name):
    """
    Whether a theme is OpenLP's default one, which cannot get another name.
    """
    return Registry().get('settings').value('themes/global theme') == name


def _is_same_file(first, second):
    """
    Whether two files have the same content. (An installed OpenLP does not have Python's own filecmp.)
    """
    if first.stat().st_size != second.stat().st_size:
        return False
    with first.open('rb') as one, second.open('rb') as other:
        while True:
            block = one.read(BLOCK_SIZE)
            if block != other.read(BLOCK_SIZE):
                return False
            if not block:
                return True


def _place_for(source, folder):
    """
    Where in the folder of a theme its background goes. Another file with the same name is not replaced, as undo can
    need it.
    """
    path, number = folder / source.name, 1
    while path.exists() and path != source and source.is_file() and not _is_same_file(source, path):
        number += 1
        path = folder / f'{source.stem}-{number}{source.suffix}'
    return path


def save(design):
    """
    Save a design as a theme, with OpenLP's own code.

    :return: Where its image or video is now, or None.
    """
    manager = Registry().get('theme_manager')
    theme = to_theme(design)
    folder = manager.theme_path / theme.theme_name
    background = None
    if theme.background_type in FILE_KINDS:
        if not theme.background_filename:
            raise ThemeError(tr('Choose a picture or video for the background first.'))
        source = Path(theme.background_filename)
        background = _place_for(source, folder)
        if not source.is_file() and not background.is_file():
            raise ThemeError(tr('The file of the background is no longer there:') + f'\n{source}')
        theme.background_source, theme.background_filename = source, background
    elif theme.background_type == STREAM:
        if not theme.background_filename:
            raise ThemeError(tr('Choose a live stream for the background first.'))
        theme.background_source = theme.background_filename
    else:
        theme.background_source = theme.background_filename = None
    # The old background is removed when the editor closes, as undo can need it
    manager.old_background_image_path = None
    manager.save_theme(theme)
    # OpenLP only writes it in its log when this fails
    file = folder / f'{theme.theme_name}.json'
    if not file.is_file() or file.read_text() != theme.export_theme(manager.theme_path):
        raise ThemeError(tr('The theme could not be written to:') + f'\n{file}')
    if background and not background.is_file():
        raise ThemeError(tr('The background could not be copied to:') + f'\n{background}')
    return background


def finish_rename(old_name, name, files):
    """
    Remove a theme that was saved with another name, and tell the plugins, as OpenLP does.

    :param files: Backgrounds in the old folder to keep, as undo can need them.
    """
    manager = Registry().get('theme_manager')
    for path in files:
        target = manager.theme_path / name / path.name
        if path.is_file() and not target.exists():
            shutil.copyfile(path, target)
    if old_name in manager.get_theme_names():
        manager.delete_theme(old_name)
    for plugin in State().list_plugins():
        if plugin.uses_theme(old_name):
            plugin.rename_theme(old_name, name)
