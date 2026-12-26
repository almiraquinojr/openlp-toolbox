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
Undo and redo.
"""
import copy
import time

# Changes of the same setting after another within this time, such as with a slider, are undone together
TOGETHER = 1.0
LIMIT = 200


class History:
    """
    The versions of a design.
    """
    def __init__(self, design):
        """
        :param design: The design as it is at first.
        """
        self._versions = [copy.deepcopy(design)]
        self._index = 0
        self._last = None, 0

    def add(self, design, what=None):
        """
        :param what: What was changed, to put changes of the same thing together.
        """
        if design == self._versions[self._index]:
            return
        last, at = self._last
        now = time.monotonic()
        self._last = what, now
        del self._versions[self._index + 1:]
        if what is not None and what == last and now - at < TOGETHER and self._index:
            self._versions[self._index] = copy.deepcopy(design)
            return
        self._versions.append(copy.deepcopy(design))
        del self._versions[:-LIMIT]
        self._index = len(self._versions) - 1

    def can_undo(self):
        """
        Whether there is something to go back to.
        """
        return self._index > 0

    def can_redo(self):
        """
        Whether there is something to go forward to.
        """
        return self._index < len(self._versions) - 1

    def step(self, by):
        """
        Go back (-1) or forward (1).

        :return: The design as it was then.
        """
        self._index = max(0, min(len(self._versions) - 1, self._index + by))
        self._last = None, 0
        return copy.deepcopy(self._versions[self._index])

    def update(self, function):
        """
        Change all versions, for something that is not undone.

        :param function: Is called with each version, to change it.
        """
        for version in self._versions:
            function(version)
