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
An item of the service that only does actions. It does not go live: what is live stays that.
"""
import qtawesome as qta

from openlp.core.lib.serviceitem import ServiceItem

# The attribute of a ServiceItem, and the key in the service file. Do not change it once released.
KEY = 'auto_actions_item'
ICON = 'mdi.flash'


def is_actions_item(item):
    """
    Whether a ``ServiceItem`` only does actions.
    """
    return getattr(item, KEY, False)


def mark_actions_item(item, is_marked):
    """
    :param item: The ``ServiceItem``.
    :param is_marked: Whether it only does actions. Anything else than True is no, as it can come from a service file.
    """
    setattr(item, KEY, is_marked is True)
    if is_actions_item(item):
        item.icon = qta.icon(ICON)


def make_actions_item(title):
    """
    :param title: Its name in the service.
    :return: A ``ServiceItem``. Without this plugin it is a custom slide, which is empty in case someone shows it.
    """
    item = ServiceItem()
    item.name = 'custom'
    item.title = title
    item.add_from_text(' ')
    mark_actions_item(item, True)
    return item
