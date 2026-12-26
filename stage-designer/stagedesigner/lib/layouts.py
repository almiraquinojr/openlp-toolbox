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
The layouts that a new stage starts from.
"""
from openlp.core.common.i18n import translate

from .common.design import FORMAT, clean_design, make_block

ACCENT, SOFT = '@accent', '@soft'
COLORS = [{'id': 'accent', 'name': 'Accent', 'color': '#fac775'}, {'id': 'soft', 'name': 'Soft', 'color': '#a8a8a8'}]


def _tr(text):
    """
    Translate a text of the plugin.
    """
    return translate('StageDesignerPlugin', text)


def _design(blocks, **other):
    """
    A design with the usual colours.

    :param blocks: The blocks of the layout for wide screens.
    :param other: Other settings of the stage.
    """
    colors = [dict(color, name=_tr(color['name'])) for color in COLORS]
    return clean_design({'format': FORMAT, 'name': '', 'colors': colors, 'landscape': {'blocks': blocks}, **other})


def _head():
    """
    The top of most layouts.
    """
    return [
        make_block('text', _tr('Title and Verse'), 60, 40, 1300, 90, {'size': 52, 'color': ACCENT},
                   runs=[{'data': 'title'}, {'text': '  \u00b7  '}, {'data': 'verse'}]),
        make_block('clock', _tr('Clock'), 1500, 40, 360, 90, {'size': 60, 'align': 'right'}),
    ]


def now_and_next():
    """
    For the band: what is sung now and after that.
    """
    return _design(_head() + [
        make_block('slide', _tr('Current Slide'), 60, 190, 1800, 520, {'size': 104}),
        make_block('shape', _tr('Line'), 60, 750, 1800, 4, style={'fill_on': True, 'fill': '#555555'}),
        make_block('slide', _tr('Next Slide'), 60, 775, 1800, 175, {'size': 64, 'color': SOFT},
                   options={'which': 'next'}),
        make_block('text', _tr('Notes'), 60, 965, 1800, 80, {'size': 44, 'color': ACCENT}, runs=[{'data': 'notes'}]),
        _message(),
    ])


def _message():
    """
    A message to the stage, over the bottom of the screen.
    """
    return make_block('message', _tr('Message'), 60, 880, 1800, 160, {'size': 72, 'align': 'center', 'bold': True},
                      {'fill_on': True, 'fill': '#a32d2d', 'radius': 20, 'padding': 16})


def chords():
    """
    For musicians.
    """
    return _design(_head() + [
        make_block('slide', _tr('Slide with Chords'), 60, 170, 1800, 720, {'size': 88, 'valign': 'top'},
                   options={'chords': True, 'chord_color': ACCENT}),
        make_block('order', _tr('Verse Order'), 60, 950, 1800, 90, {'size': 52, 'color': SOFT},
                   options={'current_color': ACCENT}),
    ])


def whole_song():
    """
    All words of the song, with the current part marked.
    """
    return _design(_head() + [
        make_block('song', _tr('Whole Song'), 60, 160, 1800, 880, {'size': 60, 'color': SOFT, 'valign': 'top'},
                   options={'tag_color': ACCENT}),
    ])


def speaker():
    """
    A timer that can be read from far away.
    """
    return _design([
        make_block('clock', _tr('Clock'), 60, 50, 1800, 110, {'size': 72, 'align': 'center', 'color': ACCENT}),
        make_block('timer', _tr('Timer'), 60, 190, 1800, 480, {'size': 380, 'align': 'center', 'bold': True}),
        make_block('text', _tr('Next Item'), 60, 710, 1800, 120, {'size': 64, 'align': 'center', 'color': SOFT},
                   runs=[{'text': _tr('Next:') + ' '}, {'data': 'next_item'}]),
        _message(),
    ])


def lower_third():
    """
    For a stream: songs and Bible verses at the bottom, on a transparent background.
    """
    return _design([
        make_block('slide', _tr('Song Text'), 160, 800, 1600, 220,
                   {'size': 54, 'align': 'center', 'valign': 'bottom', 'back_on': True, 'line_height': 150},
                   options={'pairs': True}, show={'songs': True, 'bibles': False, 'other': False}),
        make_block('shape', _tr('Box'), 160, 760, 1600, 260,
                   style={'fill_on': True, 'fill': '#0c0c0c', 'fill_opacity': 95, 'radius': 16, 'border': 2,
                          'border_color': '#303030', 'shadow': 30},
                   show={'songs': False, 'bibles': True, 'other': False}),
        make_block('slide', _tr('Bible Text'), 200, 815, 1520, 135, {'size': 46, 'bold': True, 'valign': 'top'},
                   options={'whole': True, 'number': False}, show={'songs': False, 'bibles': True, 'other': False}),
        make_block('text', _tr('Bible Version'), 1100, 955, 620, 50, {'size': 26, 'align': 'right', 'color': '#d9d9d9'},
                   runs=[{'data': 'version'}], show={'songs': False, 'bibles': True, 'other': False}),
        make_block('text', _tr('Bible Reference'), 190, 722, 520, 76,
                   {'size': 40, 'align': 'center', 'bold': True, 'caps': True},
                   {'fill_on': True, 'fill': '#0062ab', 'radius': 10, 'shadow': 16, 'padding': 8},
                   runs=[{'data': 'reference'}], show={'songs': False, 'bibles': True, 'other': False}),
    ], background={'color': '#000000', 'opacity': 0}, hide_when_blank=True)


def blank():
    """
    Nothing, to start from scratch.
    """
    return _design([])


def get_layouts():
    """
    The layouts, as (name, function that makes the design) pairs.
    """
    return [(_tr('Now and Next'), now_and_next), (_tr('Chords'), chords), (_tr('Whole Song'), whole_song),
            (_tr('Speaker'), speaker), (_tr('Lower Third'), lower_third), (_tr('Empty'), blank)]
