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
What a stage looks like, as saved in its ``design.json``: a dictionary with a layout for wide screens, and one for tall
screens if the user made it. A layout is a list of blocks, the last one in front. ``web/stage.js`` draws it.
The extra blocks of a theme are the same.

Designs can come from other people. :func:`clean_design` takes over only what is known, within its limits, and gives the
rest its usual value, so the other code does not have to check anything.
"""
import copy
import re
import uuid

FORMAT = 1
LANDSCAPE, PORTRAIT = 'landscape', 'portrait'
SIZES = {LANDSCAPE: (1920, 1080), PORTRAIT: (1080, 1920)}
MAX_BLOCKS = 200
MAX_TEXT = 5000

# The pieces of data that a text can have. The names are those of Live.data() in stage.js
DATA_NAMES = ('title', 'verse', 'reference', 'version', 'slide', 'next_slide', 'next_line', 'notes', 'slide_notes',
              'footer', 'authors', 'copyright', 'position', 'next_item', 'clock', 'message')
TEXT_TYPES = ('text', 'slide', 'song', 'order', 'service', 'clock', 'timer', 'message')
BLOCK_TYPES = TEXT_TYPES + ('image', 'shape')

COLOR = re.compile(r'#[0-9a-fA-F]{6}|@[a-z0-9]{1,20}')
IMAGE_NAME = re.compile(r'[A-Za-z0-9_-]{1,80}\.(png|jpg|jpeg|gif|webp)')


class Number:
    """A whole number between two others."""
    def __init__(self, default, low, high):
        """
        :param default: The usual value.
        :param low: The lowest one.
        :param high: The highest one.
        """
        self.default, self.low, self.high = default, low, high

    def clean(self, value):
        """
        The number within its limits, or the usual one when it is not a number.
        """
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            return self.default
        return int(round(max(self.low, min(self.high, value))))


class Flag:
    """On or off."""
    def __init__(self, default):
        """
        :param default: The usual value.
        """
        self.default = default

    def clean(self, value):
        """
        The value, or the usual one when it is not true or false.
        """
        return value if isinstance(value, bool) else self.default


class Choice:
    """One of some words, the first of which is the usual one."""
    def __init__(self, *choices):
        """
        :param choices: The words.
        """
        self.default, self.choices = choices[0], choices

    def clean(self, value):
        """
        The word, or the usual one when it is unknown.
        """
        return value if isinstance(value, str) and value in self.choices else self.default


class Color:
    """A colour such as #ff0000, or @ with the ID of a colour of the stage."""
    def __init__(self, default):
        """
        :param default: The usual colour.
        """
        self.default = default

    def clean(self, value):
        """
        The colour, or the usual one when it is not a colour.
        """
        return value if isinstance(value, str) and COLOR.fullmatch(value) else self.default


class Text:
    """Any text."""
    def __init__(self, default='', length=200):
        """
        :param default: The usual text.
        :param length: How long it can be.
        """
        self.default, self.length = default, length

    def clean(self, value):
        """
        The text, no longer than it can be.
        """
        return value[:self.length] if isinstance(value, str) else self.default


class ImageName(Text):
    """The name of a picture in the folder of the stage."""
    def clean(self, value):
        """
        The name, or nothing when it could be a file somewhere else.
        """
        return value if isinstance(value, str) and IMAGE_NAME.fullmatch(value) else ''


STYLE = {
    'shape': Choice('rectangle', 'ellipse'),
    'fill_on': Flag(False), 'fill': Color('#2a82da'), 'fill_opacity': Number(100, 0, 100),
    'gradient': Flag(False), 'fill2': Color('#000000'), 'fill2_opacity': Number(100, 0, 100),
    'angle': Number(180, 0, 360),
    'border': Number(0, 0, 60), 'border_color': Color('#ffffff'), 'radius': Number(0, 0, 500),
    'padding': Number(0, 0, 200), 'opacity': Number(100, 0, 100), 'shadow': Number(0, 0, 120),
}
TEXT = {
    'font': Text('Segoe UI', 100), 'size': Number(64, 8, 800), 'color': Color('#ffffff'), 'bold': Flag(False),
    'italic': Flag(False), 'align': Choice('left', 'center', 'right', 'justify'),
    'valign': Choice('middle', 'top', 'bottom'), 'fit': Flag(True), 'line_height': Number(130, 80, 300),
    'caps': Flag(False), 'outline': Number(0, 0, 30), 'outline_color': Color('#000000'), 'shadow': Number(0, 0, 60),
    'back_on': Flag(False), 'back': Color('#000000'), 'back_opacity': Number(90, 0, 100),
}
SHOW = {'songs': Flag(True), 'bibles': Flag(True), 'other': Flag(True)}
OPTIONS = {
    'text': {'clock': Choice('auto', '24', '12'), 'seconds': Flag(False)},
    'slide': {'which': Choice('current', 'next', 'previous'), 'part': Choice('all', 'first', 'last'),
              'chords': Flag(False), 'chord_color': Color('#fac775'), 'whole': Flag(False), 'number': Flag(True),
              'pairs': Flag(False)},
    'song': {'chords': Flag(False), 'chord_color': Color('#fac775'), 'repeats': Flag(False),
             'current_color': Color('#ffffff'), 'tag_color': Color('#fac775')},
    'order': {'current_color': Color('#fac775')},
    'service': {'current_color': Color('#fac775')},
    'clock': {'clock': Choice('auto', '24', '12'), 'seconds': Flag(False)},
    'timer': {'warn': Number(60, 0, 3600), 'warn_color': Color('#f09595')},
    'message': {'flash': Flag(False), 'sample': Text('Message to the stage')},
    'image': {'file': ImageName(), 'fit': Choice('contain', 'cover', 'fill')},
    'shape': {},
}


def clean(values, fields):
    """
    The known values of a dictionary, within their limits.

    :param values: Anything, from a file.
    :param dict fields: The names, with a :class:`Number` or one of the others.
    """
    values = values if isinstance(values, dict) else {}
    return {name: field.clean(values[name]) if name in values else field.default for name, field in fields.items()}


def new_id():
    """
    An ID for a block or a colour that no other one has.
    """
    return uuid.uuid4().hex[:12]


def clean_runs(runs):
    """
    The pieces of a text: {'text': ...} or {'data': one of DATA_NAMES}, which can be bold, italic and have a colour.
    """
    result = []
    for run in (runs if isinstance(runs, list) else [])[:500]:
        if not isinstance(run, dict):
            continue
        if run.get('data') in DATA_NAMES:
            piece = {'data': run['data']}
        elif isinstance(run.get('text'), str) and run['text']:
            piece = {'text': run['text'][:MAX_TEXT]}
        else:
            continue
        for name in ('bold', 'italic'):
            if run.get(name) is True:
                piece[name] = True
        color = Color('').clean(run.get('color'))
        if color:
            piece['color'] = color
        result.append(piece)
    return result


def clean_block(block, used_ids):
    """
    :param set used_ids: The IDs of the blocks before it, to which that of this one is added.
    :return: The block, or None if it is of an unknown type.
    """
    if not isinstance(block, dict) or block.get('type') not in BLOCK_TYPES:
        return None
    kind = block['type']
    block_id = block.get('id')
    if not isinstance(block_id, str) or not re.fullmatch(r'[a-z0-9]{1,20}', block_id) or block_id in used_ids:
        block_id = new_id()
    used_ids.add(block_id)
    place = clean(block, {'x': Number(0, -4000, 4000), 'y': Number(0, -4000, 4000), 'w': Number(400, 4, 8000),
                          'h': Number(200, 2, 8000)})
    result = {'id': block_id, 'type': kind, 'name': Text(length=100).clean(block.get('name')), **place,
              'show': clean(block.get('show'), SHOW), 'hide_empty': Flag(True).clean(block.get('hide_empty')),
              'style': clean(block.get('style'), STYLE), 'options': clean(block.get('options'), OPTIONS[kind])}
    if kind in TEXT_TYPES:
        result['text'] = clean(block.get('text'), TEXT)
    if kind == 'text':
        result['runs'] = clean_runs(block.get('runs'))
    return result


def clean_layout(layout, shape):
    """
    A layout with only the blocks that can be used.

    :param layout: Anything, from a file.
    :param shape: LANDSCAPE or PORTRAIT.
    """
    layout = layout if isinstance(layout, dict) else {}
    blocks = layout.get('blocks')
    used_ids = set()
    cleaned = [clean_block(block, used_ids) for block in (blocks if isinstance(blocks, list) else [])[:MAX_BLOCKS]]
    width, height = SIZES[shape]
    return {'width': width, 'height': height, 'blocks': [block for block in cleaned if block]}


def clean_colors(colors):
    """
    The colours of a stage that can be used.

    :param colors: Anything, from a file.
    """
    result, used = [], set()
    for color in (colors if isinstance(colors, list) else [])[:30]:
        color = color if isinstance(color, dict) else {}
        color_id = color.get('id')
        if isinstance(color_id, str) and re.fullmatch(r'[a-z0-9]{1,20}', color_id) and color_id not in used:
            used.add(color_id)
            value = color.get('color')
            is_plain = isinstance(value, str) and COLOR.fullmatch(value) and value[0] == '#'
            result.append({'id': color_id, 'name': Text(length=40).clean(color.get('name')) or color_id,
                           'color': value if is_plain else '#ffffff'})
    return result


def clean_design(design):
    """
    A complete design, whatever is in the file.

    :raises ValueError: When it is not a design, or of a later version of the plugin.
    """
    if not isinstance(design, dict) or not isinstance(design.get('landscape'), dict):
        raise ValueError('This is not a design of Stage Designer')
    if not isinstance(design.get('format'), int) or design['format'] > FORMAT:
        raise ValueError('This design was made with a later version of Stage Designer')
    return {
        'format': FORMAT,
        'name': Text(length=100).clean(design.get('name')),
        'background': clean(design.get('background'), {'color': Color('#000000'), 'opacity': Number(100, 0, 100)}),
        'hide_when_blank': Flag(False).clean(design.get('hide_when_blank')),
        'fade': Number(300, 0, 3000).clean(design.get('fade', 300)),
        'colors': clean_colors(design.get('colors')),
        LANDSCAPE: clean_layout(design[LANDSCAPE], LANDSCAPE),
        PORTRAIT: clean_layout(design[PORTRAIT], PORTRAIT) if isinstance(design.get(PORTRAIT), dict) else None,
    }


def make_block(kind, name, x, y, w, h, text=None, style=None, options=None, runs=None, **other):
    """
    A block with the usual values, except for those given.
    """
    return clean_block({'type': kind, 'name': name, 'x': x, 'y': y, 'w': w, 'h': h, 'text': text, 'style': style,
                        'options': options, 'runs': runs, **other}, set())


def copy_block(block, offset=40):
    """
    A block that is the same, a bit further.
    """
    block = copy.deepcopy(block)
    block.update(id=new_id(), x=block['x'] + offset, y=block['y'] + offset)
    return block


def make_portrait(landscape):
    """
    A layout for tall screens with the blocks of the one for wide screens at the same part of the screen. The text gets
    smaller, but less than the width does, as there is more height.
    """
    layout = copy.deepcopy(landscape)
    (width, height), (tall_width, tall_height) = SIZES[LANDSCAPE], SIZES[PORTRAIT]
    layout.update(width=tall_width, height=tall_height)
    for block in layout['blocks']:
        block.update(x=round(block['x'] * tall_width / width), w=max(4, round(block['w'] * tall_width / width)),
                     y=round(block['y'] * tall_height / height), h=max(2, round(block['h'] * tall_height / height)))
        if 'text' in block:
            block['text']['size'] = max(8, round(block['text']['size'] * .75))
    return layout


def used_images(design):
    """
    The names of the pictures in a design.
    """
    layouts = [design[LANDSCAPE], design[PORTRAIT]]
    return {block['options']['file'] for layout in layouts if layout for block in layout['blocks']
            if block['type'] == 'image' and block['options']['file']}
