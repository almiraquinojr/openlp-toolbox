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
The sections of a service, such as "Worship". OpenLP counts on every row of its list being an item, so a section is no
item: its heading belongs to the first of its items, and it goes on until the next heading.
"""
import uuid
import weakref

# The attribute of a ServiceItem, and the key in the service file. Do not change it once released.
KEY = 'service_section'
# The names are in service files. White text can be read on all of them.
COLOURS = {
    'grey': '#505050', 'red': '#a63232', 'orange': '#9c5010', 'yellow': '#776200', 'green': '#2e7032',
    'teal': '#17696c', 'purple': '#6f45a8', 'pink': '#a03570'
}
DEFAULT_COLOUR = 'grey'


class Section:
    """
    A section of the service. OpenLP makes copies of service items, which share this object.
    """
    def __init__(self, title, colour=DEFAULT_COLOUR, section_id=None):
        """
        :param title: What the heading says.
        :param colour: One of the names in ``COLOURS``.
        :param section_id: Identifies it in the service file.
        """
        self.id = section_id or uuid.uuid4().hex
        self.title = title
        self.colour = colour

    def to_dict(self):
        """
        What is saved of it in a service file.
        """
        return {'id': self.id, 'title': self.title, 'colour': self.colour}

    @classmethod
    def from_dict(cls, data):
        """
        :param data: What was in a service file, which may be anything.
        :return: The ``Section``, or None when it is of no use.
        """
        if not isinstance(data, dict) or not isinstance(data.get('id'), str) or not isinstance(data.get('title'), str):
            return None
        colour = data.get('colour')
        return cls(' '.join(data['title'].split()),
                   colour if isinstance(colour, str) and colour in COLOURS else DEFAULT_COLOUR, data['id'])


def get_heading(item):
    """
    :return: The ``Section`` that begins with this item, or None.
    """
    return getattr(item, KEY, None)


def set_heading(item, section):
    """
    :param item: The ``ServiceItem``.
    :param section: The ``Section`` that begins with it, or None.
    """
    setattr(item, KEY, section)


def section_at(items, position):
    """
    :return: The ``Section`` that an item is in, or None for one before the first heading.
    """
    for item in reversed(items[:position + 1]):
        if get_heading(item) is not None:
            return get_heading(item)
    return None


def next_colour(items):
    """
    :return: A colour for a new section, which no other one has when that is possible.
    """
    used = [get_heading(item).colour for item in items if get_heading(item) is not None]
    return min((name for name in COLOURS if name != DEFAULT_COLOUR), key=used.count)


class Order:
    """
    The entries of the service, each with the section that it is in. It changes both, and only then writes the headings
    to the items.
    """
    def __init__(self, entries):
        """
        :param entries: The ``service_items`` of the service manager.
        """
        items = [entry['service_item'] for entry in entries]
        self.pairs = [(entry, section_at(items, position)) for position, entry in enumerate(entries)]

    def sections(self):
        """
        :return: The sections, in their order.
        """
        found = []
        for _, section in self.pairs:
            if section is not None and section not in found:
                found.append(section)
        return found

    def size(self, section):
        """
        :return: How many items a section has.
        """
        return sum(own is section for _, own in self.pairs)

    def write(self):
        """
        Put the headings where they belong.

        :return: The entries.
        """
        before = None
        for entry, section in self.pairs:
            set_heading(entry['service_item'], section if section is not before else None)
            before = section or before
        return [entry for entry, _ in self.pairs]

    def move(self, position, to, section):
        """
        Move an item.

        :param position: Where it is.
        :param to: Before which position it goes, counted before it is moved.
        :param section: The section that it comes in, or None.
        :return: Its new position.
        """
        entry, _ = self.pairs.pop(position)
        to -= to > position
        self.pairs.insert(to, (entry, section))
        return to

    def up(self, position):
        """
        Move an item up. The first of a section stays where it is, and comes in the section above.

        :return: Its new position.
        """
        if position == 0:
            return position
        above = self.pairs[position - 1][1]
        if above is not self.pairs[position][1]:
            return self.move(position, position, above)
        return self.move(position, position - 1, above)

    def down(self, position):
        """
        Move an item down. The last of a section stays where it is, and comes in the section below.

        :return: Its new position.
        """
        if position == len(self.pairs) - 1:
            return position
        below = self.pairs[position + 1][1]
        if below is not self.pairs[position][1]:
            return self.move(position, position, below)
        return self.move(position, position + 2, below)

    def top(self, position):
        """
        :return: The new position of the item: the first one.
        """
        return self.move(position, 0, self.pairs[0][1])

    def bottom(self, position):
        """
        :return: The new position of the item: the last one.
        """
        return self.move(position, len(self.pairs), self.pairs[-1][1])

    def move_section(self, section, before):
        """
        Move a section with all of its items.

        :param section: The ``Section``.
        :param before: The section that it goes before, or None for the end.
        """
        if section is before:
            return
        own = [pair for pair in self.pairs if pair[1] is section]
        others = [pair for pair in self.pairs if pair[1] is not section]
        to = len(others) if before is None else [pair[1] for pair in others].index(before)
        self.pairs = [*others[:to], *own, *others[to:]]

    def begin(self, position, section):
        """
        Have a new section begin at an item, with the items after it that were in the same section.
        """
        old = self.pairs[position][1]
        self.pairs = [(entry, section if at >= position and own is old else own)
                      for at, (entry, own) in enumerate(self.pairs)]

    def dissolve(self, section):
        """
        Remove a section. Its items come in the one above.
        """
        before = None
        for position, (entry, own) in enumerate(self.pairs):
            if own is section:
                self.pairs[position] = (entry, before)
            else:
                before = own


class Keeper:
    """
    Remembers which items a section has. When its first item is gone, however that happened, the heading goes to the
    next one that is left.
    """
    def __init__(self):
        """
        Without a service.
        """
        self.known = []

    def remember(self, entries):
        """
        :param entries: The ``service_items`` of the service manager.
        """
        # With the items themselves, as Python gives the id() of an object that is gone to another one
        self.known = [(entry['service_item'], section) for entry, section in Order(entries).pairs]

    def pass_on(self, entries):
        """
        Give the headings of items that are gone to the items after them, and remember how it is now.

        :param entries: The ``service_items`` of the service manager.
        """
        seen = set()
        for entry in entries:
            heading = get_heading(entry['service_item'])
            if heading is not None and heading.id in seen:
                # A copy of an item is no second beginning of the same section
                set_heading(entry['service_item'], None)
            elif heading is not None:
                seen.add(heading.id)
        known = {id(item): section for item, section in self.known}
        for entry in entries:
            section = known.get(id(entry['service_item']))
            if section is not None and section.id not in seen:
                seen.add(section.id)
                if get_heading(entry['service_item']) is None:
                    set_heading(entry['service_item'], section)
        self.remember(entries)


# Whose pass_on() is called before an item is saved: OpenLP drops items without their file while it saves the others
keepers = weakref.WeakSet()
