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
The verse order templates of songs: other orders than the song's own, each with a name, to choose from in the service.

OpenLP's database has room for one verse order, so they are kept in a file of their own. The Interactive Editor makes
them, and SongSync sends them to other computers, inside the OpenLyrics XML of the song.
"""
import json
import logging
import os
import re
from collections import namedtuple

from lxml import etree

from openlp.core.common.applocation import AppLocation

log = logging.getLogger(__name__)

# Do not change these two once released: they are in the XML of songs on SongSync servers
NAMESPACE = 'urn:openlp-toolbox:verse-orders'
ELEMENT = 'verseOrderTemplates'
MAX_NAME = 60
PROPERTIES_END = '</properties>'
PART = re.compile(r'[a-z]\w*')

# One template: what identifies it, also when it gets another name, its name, and its order as OpenLP keeps that of a
# song, such as 'v1 c1 v2'
VerseOrder = namedtuple('VerseOrder', ['id', 'name', 'order'])


def make_verse_order(order_id, name, order):
    """
    A template from a file, a service or another computer, which may be anything.

    :return: The VerseOrder, or None when it is of no use
    """
    if not all(isinstance(value, str) for value in (order_id, name, order)):
        return None
    name, parts = ' '.join(name.split())[:MAX_NAME], order.lower().split()
    if not order_id or not name or not parts or not all(PART.fullmatch(part) for part in parts):
        return None
    return VerseOrder(order_id, name, ' '.join(parts))


def _usable(orders):
    """
    The templates without those that are of no use, and without a second one with the same ID.
    """
    return list({order.id: order for order in orders if order is not None}.values())


# ---- The file --------------------------------------------------------------------------------------------------------

class VerseOrderStore:
    """
    The file with the templates of all songs, by their number in OpenLP's database.
    """
    def __init__(self, path=None):
        """
        :param path: The file, when that is not the usual one.
        """
        self.path = path or AppLocation.get_section_data_path('interactive_editor') / 'verse_orders.json'

    def _read(self):
        """
        All that is saved. A file that cannot be read is put aside.
        """
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if isinstance(data, dict):
                return data
            raise ValueError('not a dictionary')
        except FileNotFoundError:
            return {}
        except ValueError:
            # Put it aside, as the next save would overwrite it
            log.exception('Could not read %s', self.path)
            os.replace(self.path, self.path.with_suffix('.broken'))
            return {}

    def load(self, song):
        """
        The templates of a song.

        :param song: The Song, as it is in the database
        :return: A list of VerseOrder, which is empty when all were deleted, or None when it never had any
        """
        saved = self._read().get(str(song.id))
        # The database gives the number of a deleted song to a new one
        if not isinstance(saved, dict) or saved.get('created') != str(song.create_date):
            return None
        return _usable(make_verse_order(order.get('id'), order.get('name'), order.get('order'))
                       for order in saved.get('orders', []))

    def save(self, song, orders):
        """
        Save the templates of a song.

        :param song: The Song, as it is in the database
        :param orders: A list of VerseOrder
        """
        if not orders and self.load(song) is None:
            return
        data = self._read()
        # Also without any left, so that other computers are told that they were deleted
        data[str(song.id)] = {'created': str(song.create_date), 'orders': [order._asdict() for order in orders]}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix('.new')
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(temporary, self.path)


# ---- In OpenLyrics ---------------------------------------------------------------------------------------------------

def add_to_xml(xml, orders):
    """
    Add templates to the OpenLyrics XML of a song. OpenLP skips the element, as it is not one of OpenLyrics.

    :param xml: The XML as OpenLP makes it
    :param orders: The result of :meth:`VerseOrderStore.load`. For None, the XML stays as it is
    """
    if orders is None:
        return xml
    element = etree.Element('{%s}%s' % (NAMESPACE, ELEMENT), nsmap={None: NAMESPACE})
    for order in orders:
        etree.SubElement(element, '{%s}template' % NAMESPACE, id=order.id, name=order.name).text = order.order
    # In the text, as writing the whole document again could change the rest of it. (In a text, a "<" is "&lt;")
    before, end, after = xml.partition(PROPERTIES_END)
    return before + etree.tostring(element, encoding='unicode') + end + after if end else xml


def from_xml(xml):
    """
    The templates in the OpenLyrics XML of a song.

    :return: A list of VerseOrder, or None when the XML does not say, as it is from OpenLP or an older plugin
    """
    root = etree.fromstring(xml.encode('utf-8') if isinstance(xml, str) else xml)
    element = root.find('.//{%s}%s' % (NAMESPACE, ELEMENT))
    if element is None:
        return None
    return _usable(make_verse_order(child.get('id'), child.get('name'), child.text)
                   for child in element.findall('{%s}template' % NAMESPACE))
