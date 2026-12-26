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
The versions of OpenLP that the plugins support.
"""
import re

# The 3.1.x releases the plugins were written for: 3.1.7 and later
SUPPORTED_SERIES = (3, 1)
FIRST_SUPPORTED_PATCH = 7


def is_supported(version):
    """
    Whether the plugins support an OpenLP version.

    :param version: The version, such as '3.1.7' or '3.1.8.dev2'.
    """
    match = re.match(r'(\d+)\.(\d+)\.(\d+)', version or '')
    if not match:
        return False
    major, minor, patch = (int(number) for number in match.groups())
    return (major, minor) == SUPPORTED_SERIES and patch >= FIRST_SUPPORTED_PATCH
