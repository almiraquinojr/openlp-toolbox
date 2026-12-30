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
Actions that the user saved under a name, to use them in other items and services. They are in OpenLP's settings, so on
this computer only.
"""
import logging

from .actions import load_actions

log = logging.getLogger(__name__)

SETTING = 'service_automation/templates'


def load_templates(settings):
    """
    :param settings: OpenLP's ``Settings``.
    :return: A dictionary with a list of each ``ItemAction`` for each name, in the order of the names.
    """
    try:
        # A dictionary, as OpenLP takes any text that begins with { for that
        entries = settings.value(SETTING).get('templates', [])
        templates = {str(entry['name']): load_actions(entry['actions']) for entry in entries}
    except (ValueError, TypeError, LookupError, AttributeError):
        log.exception('The templates cannot be read')
        templates = {}
    return {name: templates[name] for name in sorted(templates, key=str.casefold) if templates[name]}


def _keep(settings, templates):
    settings.setValue(SETTING, {'templates': [
        {'name': name, 'actions': [action.to_dict() for action in actions]} for name, actions in templates.items()]})


def save_template(settings, name, actions):
    """
    :param settings: OpenLP's ``Settings``.
    :param name: The name. A template that has it already is replaced.
    :param actions: A list with each ``ItemAction``.
    """
    _keep(settings, {**load_templates(settings), name: actions})


def delete_template(settings, name):
    """
    :param settings: OpenLP's ``Settings``.
    :param name: The name of the template.
    """
    templates = load_templates(settings)
    templates.pop(name, None)
    _keep(settings, templates)
