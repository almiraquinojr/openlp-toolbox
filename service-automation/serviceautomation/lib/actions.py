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
What an item of the service does when it goes live, besides being shown.
"""
from openlp.core.common.i18n import translate

from .countdown import format_seconds

# The attribute of a ServiceItem, and the key in the service file. Do not change it once released.
KEY = 'auto_actions'


class Kind:
    """
    The kinds of actions. The values are in service files.
    """
    Scene = 'obs scene'
    Recording = 'obs recording'
    Stream = 'obs stream'
    Alert = 'alert'
    Web = 'web'
    Wait = 'wait'


KINDS = [Kind.Scene, Kind.Recording, Kind.Stream, Kind.Alert, Kind.Web, Kind.Wait]
START, STOP = 'start', 'stop'
# With START or STOP as their value
SWITCHES = (Kind.Recording, Kind.Stream)
MAX_WAIT_MINUTES = 180


class ItemAction:
    """
    One thing to do. The value is the name of a scene, START or STOP, the text of an alert, a web address, or how
    many seconds to wait.
    """
    def __init__(self, kind, value=''):
        """
        :param kind: One of ``KINDS``.
        :param value: What belongs to it, as text.
        """
        self.kind = kind
        self.value = value

    def __eq__(self, other):
        """
        Whether it does the same.
        """
        return isinstance(other, ItemAction) and self.to_dict() == other.to_dict()

    def to_dict(self):
        """
        What is saved of it in a service file.
        """
        return {'kind': self.kind, 'value': self.value}

    @classmethod
    def from_dict(cls, data):
        """
        :param data: What was in a service file, which may be anything.
        :return: The ``ItemAction``, or None when it is of no use.
        """
        if not isinstance(data, dict) or data.get('kind') not in KINDS:
            return None
        value = data.get('value')
        if not isinstance(value, str) or not value or (data['kind'] in SWITCHES and value not in (START, STOP)):
            return None
        if data['kind'] == Kind.Wait and not (
                value.isascii() and value.isdecimal() and 0 < int(value[:9]) <= MAX_WAIT_MINUTES * 60 + 59):
            return None
        return cls(data['kind'], value)


def get_actions(item):
    """
    :return: A list with each ``ItemAction`` of the item.
    """
    return getattr(item, KEY, None) or []


def set_actions(item, actions):
    """
    :param item: The ``ServiceItem``.
    :param actions: A list with each ``ItemAction``.
    """
    setattr(item, KEY, list(actions))


def load_actions(data):
    """
    :param data: What was in a service file, which may be anything.
    """
    actions = [ItemAction.from_dict(entry) for entry in data] if isinstance(data, list) else []
    return [action for action in actions if action is not None]


def kind_text(kind):
    """
    What a kind of action is called.
    """
    return {
        Kind.Scene: translate('ServiceAutomationPlugin', 'Switch OBS scene'),
        Kind.Recording: translate('ServiceAutomationPlugin', 'OBS recording'),
        Kind.Stream: translate('ServiceAutomationPlugin', 'OBS stream'),
        Kind.Alert: translate('ServiceAutomationPlugin', 'Show an alert'),
        Kind.Web: translate('ServiceAutomationPlugin', 'Call a web address'),
        Kind.Wait: translate('ServiceAutomationPlugin', 'Wait'),
    }[kind]


def switch_text(value):
    """
    What START and STOP are called.
    """
    return {START: translate('ServiceAutomationPlugin', 'Start'),
            STOP: translate('ServiceAutomationPlugin', 'Stop')}[value]


def describe(action):
    """
    The action in one line, for a tooltip.
    """
    value = action.value
    if action.kind in SWITCHES:
        value = switch_text(value)
    elif action.kind == Kind.Wait:
        value = format_seconds(int(value))
    return f'{kind_text(action.kind)}: {value}'


def count_text(actions):
    """
    How many actions there are, or None without any.
    """
    if not actions:
        return None
    if len(actions) == 1:
        return translate('ServiceAutomationPlugin', '1 action')
    return translate('ServiceAutomationPlugin', '{number} actions').format(number=len(actions))
