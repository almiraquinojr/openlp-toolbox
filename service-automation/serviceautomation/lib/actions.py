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

# The attribute of a ServiceItem, and the key in the service file. Do not change it once released.
KEY = 'auto_actions'


class Kind:
    """
    The kinds of actions. The values are in service files.
    """
    Scene = 'obs scene'
    Recording = 'obs recording'
    Alert = 'alert'
    Web = 'web'


KINDS = [Kind.Scene, Kind.Recording, Kind.Alert, Kind.Web]
START, STOP = 'start', 'stop'


class ItemAction:
    """
    One thing to do. The value is the name of a scene, START or STOP, the text of an alert, or a web address.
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
        if not isinstance(value, str) or not value or (data['kind'] == Kind.Recording and value not in (START, STOP)):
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
        Kind.Alert: translate('ServiceAutomationPlugin', 'Show an alert'),
        Kind.Web: translate('ServiceAutomationPlugin', 'Call a web address'),
    }[kind]


def recording_text(value):
    """
    What START and STOP are called.
    """
    return {START: translate('ServiceAutomationPlugin', 'Start'),
            STOP: translate('ServiceAutomationPlugin', 'Stop')}[value]


def describe(action):
    """
    The action in one line, for a tooltip.
    """
    value = recording_text(action.value) if action.kind == Kind.Recording else action.value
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
