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
What the previews and the canvas show while nothing is live, in the form of OpenLP's web API.
"""
import logging
import time

from openlp.core.common.i18n import translate
from openlp.core.common.registry import Registry

log = logging.getLogger(__name__)

SONG, BIBLE, LONG_BIBLE, OTHER = 'song', 'bible', 'long_bible', 'other'
NOTHING, BLANK, LIVE = 'nothing', 'blank', 'live'
VERSES = (
    ('V1', 'A[G]mazing grace! How [C]sweet the [G]sound\nThat saved a [Em]wretch like [D]me'),
    ('V1', 'I [G]once was lost, but [C]now am [G]found\nWas blind, but [D]now I [G]see'),
    ('V2', "'Twas [G]grace that taught my [C]heart to [G]fear\nAnd grace my [Em]fears re[D]lieved"),
    ('V2', 'How [G]precious did that [C]grace ap[G]pear\nThe hour I [D]first be[G]lieved'),
    ('V3', 'Through [G]many dangers, [C]toils and [G]snares\nI have al[Em]ready [D]come'),
)


def get_samples():
    """
    The samples to choose from, as (key, name) pairs.
    """
    return [(SONG, translate('Toolbox', 'Sample Song')),
            (BIBLE, translate('Toolbox', 'Sample Bible Verse')),
            (LONG_BIBLE, translate('Toolbox', 'Long Bible Verse')),
            (OTHER, translate('Toolbox', 'Presentation')),
            (BLANK, translate('Toolbox', 'Hidden Screen')),
            (NOTHING, translate('Toolbox', 'Nothing Live')),
            (LIVE, translate('Toolbox', 'What Is Live Now'))]


def _without_chords(text):
    """
    Text without the chords in square brackets.
    """
    while '[' in text:
        before, _, rest = text.partition('[')
        text = before + rest.partition(']')[2]
    return text


def _slides(slides, title):
    """
    The slides of an item, the first of which is live.

    :param slides: (tag, text) pairs.
    :param title: The title of the item.
    """
    return [{'tag': tag, 'title': title, 'selected': index == 0, 'text': _without_chords(text), 'html': text,
             'chords': text, 'footer': ''} for index, (tag, text) in enumerate(slides)]


def _item(name, title, footer, slides, **other):
    """
    An item, with the usual values except for those given.
    """
    return dict({'id': 'sample', 'name': name, 'title': title, 'type': 1, 'footer': footer, 'notes': '', 'data': {},
                 'slides': _slides(slides, title)}, **other)


def _psalm(slides, last):
    """
    An item with Bible verses.

    :param slides: (tag, text) pairs.
    :param last: The number of the last verse.
    """
    return _item('bibles', f'Psalm 23:1-{last} King James Version', [f'Psalm 23:1-{last}', 'King James Version'],
                 slides, data={'bibles': [{'version': 'King James Version', 'copyright': '', 'permissions': ''}]})


def _sample_item(sample):
    """
    The item of a sample, which is empty when nothing is live.
    """
    if sample in (SONG, BLANK):
        return _item('songs', 'Amazing Grace', ['Amazing Grace', 'Written by: John Newton'], VERSES,
                     notes=translate('Toolbox', 'Repeat the last line'),
                     audit=['Amazing Grace', ['John Newton'], 'Public Domain', '22025'])
    if sample == BIBLE:
        return _psalm([('1', '23:1 The LORD is my shepherd; I shall not want.'),
                       ('2', '23:2 He maketh me to lie down in green pastures: he leadeth me beside the still '
                             'waters.')], 2)
    if sample == LONG_BIBLE:
        return _psalm([('1', '23:4 Yea, though I walk through the valley of the shadow of death, I will fear no evil:'),
                       ('1', 'for thou art with me; thy rod and thy staff they comfort me.'),
                       ('2', '23:5 Thou preparest a table before me in the presence of mine enemies.')], 6)
    if sample == OTHER:
        title = translate('Toolbox', 'Announcements')
        return _item('presentations', title, [], [(1, title), (2, translate('Toolbox', 'Coffee'))])
    return {}


def get_state(sample):
    """
    What OpenLP would answer to a stage.

    :param sample: One of the keys of :func:`get_samples`.
    :return: A dictionary with the live ``item``, the ``status``, the ``service`` and the ``control`` state.
    """
    settings = Registry().get('settings')
    twelve = bool(settings and settings.value('api/twelve hour'))
    status = {'twelve': twelve, 'blank': sample == BLANK, 'theme': False, 'display': False}
    # A timer that is stopped, so that the previews do not change by themselves
    control = {'message': '', 'timer': {'mode': 'down', 'duration': 1455, 'running': False, 'elapsed': 0, 'started': 0},
               'now': int(time.time() * 1000)}
    if sample == LIVE:
        return get_live_state(control)
    item = _sample_item(sample)
    service = [{'title': translate('Toolbox', 'Welcome'), 'selected': False},
               {'title': item.get('title') or 'Amazing Grace', 'selected': bool(item)},
               {'title': translate('Toolbox', 'Sermon'), 'selected': False}]
    return {'item': item, 'status': status, 'service': service, 'control': control}


def get_live_state(control, live=None):
    """
    What is live in OpenLP, the same as its web API says.

    :param live: Another slide controller to do so for, such as that of the preview.
    """
    live = live or Registry().get('live_controller')
    manager, settings = (Registry().get(name) for name in ('service_manager', 'settings'))
    item, service_item = {}, live.service_item if live else None
    if service_item:
        try:
            item = service_item.to_dict()
            item['slides'][live.selected_row or 0]['selected'] = True
        except Exception:
            # Such as a presentation that is being opened
            log.exception('Could not get the live item')
            item = {}
    status = {'twelve': settings.value('api/twelve hour'), 'blank': False, 'theme': False, 'display': False}
    if live:
        status.update(blank=live.blank_screen.isChecked(), theme=live.theme_screen.isChecked(),
                      display=live.desktop_screen.isChecked())
    service = [{'title': str(entry['service_item'].get_display_title()),
                'selected': bool(service_item) and entry['service_item'].unique_identifier ==
                service_item.unique_identifier} for entry in (manager.service_items if manager else [])]
    return {'item': item, 'status': status, 'service': service, 'control': control}
