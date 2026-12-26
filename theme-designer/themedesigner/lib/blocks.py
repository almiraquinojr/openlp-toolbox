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
The blocks of a theme: text with data such as the Bible reference, a clock or a shape, next to OpenLP's own main text
and footer. They are saved in the theme's own file, which OpenLP keeps as it is.
"""
from openlp.core.common.i18n import translate

from .common.design import Flag, clean_block, make_block
from .common.richtext import data_title

# The names in the file of a theme
BLOCKS, HIDE_FOOTER = 'designer_blocks', 'designer_hide_footer'
MAX_BLOCKS = 50
KINDS = 'text', 'clock', 'shape', 'image'
# Not those that are only for the people on the stage, such as the notes
DATA = ('title', 'verse', 'reference', 'version', 'slide', 'footer', 'authors', 'copyright', 'position', 'next_line',
        'next_item', 'clock')
BIBLES = {'songs': False, 'bibles': True, 'other': False}
SONGS = {'songs': True, 'bibles': False, 'other': False}


def clean_blocks(blocks):
    """
    The blocks that can be used, whatever is in the file: a theme can come from someone else. Those behind the text come
    first.
    """
    used_ids, result = set(), []
    for block in (blocks if isinstance(blocks, list) else [])[:MAX_BLOCKS]:
        cleaned = clean_block(block, used_ids)
        if cleaned and cleaned['type'] in KINDS:
            result.append(dict(cleaned, behind=Flag(False).clean(block.get('behind'))))
    return sorted(result, key=lambda block: not block['behind'])


def new_blocks(width, height, font):
    """
    The blocks to add, as (icon, name, function that makes one) triples.

    :param width: The width of the screen.
    :param height: Its height.
    :param font: The font of the theme.
    """
    def make(kind, name, x, y, w, h, size=0, behind=False, **settings):
        """
        A function that makes a block at a part of the screen.
        """
        text = dict({'font': font, 'size': round(size * height)}, **settings.pop('text', {})) if size else None
        return lambda: dict(make_block(kind, name, round(x * width), round(y * height), round(w * width),
                                       round(h * height), text=text, **settings), behind=behind)

    def data(name, x, y, w, h, size, **settings):
        """
        The same for a text with one piece of data.
        """
        return data_title(name), make('text', data_title(name), x, y, w, h, size, runs=[{'data': name}], **settings)
    right = {'text': {'align': 'right'}}
    return [
        ('text', translate('ThemeDesignerPlugin', 'Text'), make(
            'text', translate('ThemeDesignerPlugin', 'Text'), .3, .4, .4, .12, .06,
            runs=[{'text': translate('ThemeDesignerPlugin', 'Your text')}])),
        ('slide', *data('reference', .07, .84, .48, .075, .05, show=BIBLES, text={'bold': True})),
        ('slide', *data('version', .07, .915, .48, .045, .03, show=BIBLES)),
        ('song', *data('title', .07, .84, .48, .075, .05, show=SONGS, text={'bold': True})),
        ('song', *data('authors', .07, .915, .48, .045, .03, show=SONGS)),
        ('song', *data('copyright', .55, .915, .38, .045, .03, show=SONGS, **right)),
        ('order', *data('position', .8, .05, .15, .06, .04, **right)),
        ('service', *data('next_item', .55, .84, .38, .06, .035, **right)),
        ('clock', translate('ThemeDesignerPlugin', 'Clock'), make(
            'clock', translate('ThemeDesignerPlugin', 'Clock'), .8, .05, .15, .08, .06, **right)),
        ('image', translate('ThemeDesignerPlugin', 'Picture'), make(
            'image', translate('ThemeDesignerPlugin', 'Picture'), .8, .05, .15, .15)),
        # Behind the text, as that is what it is mostly for
        ('shape', translate('ThemeDesignerPlugin', 'Shape'), make(
            'shape', translate('ThemeDesignerPlugin', 'Shape'), .05, .62, .9, .36, behind=True,
            style={'fill_on': True, 'fill': '#000000', 'fill_opacity': 60, 'radius': 20})),
    ]
