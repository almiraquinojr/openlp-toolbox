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
"Lines per slide" of the song editor: how the lines of a section are divided into slides, and the menu to choose it in.
"""
from PyQt5 import QtCore, QtWidgets

from openlp.core.common.i18n import translate

# The numbers of lines to choose from
LINES_PER_SLIDE = (1, 2, 3, 4)


def slide_sizes(count, most):
    """
    Divide the lines of a section into slides.

    The last slide does not get a single line when the one before it can spare one: five lines with four on a slide
    become 3 + 2 and not 4 + 1. A slide of two lines cannot, as that would only move the single line to it.

    :param count: How many lines the section has
    :param most: How many lines a slide has at most, or None for all lines on one slide
    :return: The number of lines on each slide
    """
    sizes = []
    while count:
        size = min(most or count, count)
        if count - size == 1 and size > 2:
            size -= 1
        sizes.append(size)
        count -= size
    return sizes


class LinesPerSlideMenu(QtWidgets.QMenu):
    """
    The menu to choose how many lines a slide gets, and whether that is for the whole song or for one section.
    """
    # How many lines a slide gets, or None for all lines of a section; and whether only the cursor's section changes
    chosen = QtCore.pyqtSignal(object, bool)

    def __init__(self, parent, section_name):
        """
        :param parent: The widget that owns the menu
        :param section_name: Gives the name of the section the cursor is in, or None when it is in none
        """
        super().__init__(parent)
        self._get_section_name = section_name
        self._add_caption(translate('InteractiveEditorPlugin', 'Split into slides of'))
        self.line_actions = {}
        for lines in LINES_PER_SLIDE:
            text = translate('InteractiveEditorPlugin', '1 line') if lines == 1 else \
                translate('InteractiveEditorPlugin', '{number} lines').format(number=lines)
            self._add_lines_action(lines, text)
        self._add_lines_action(None, translate('InteractiveEditorPlugin', 'Whole section on one slide'))
        self.addSeparator()
        self._add_caption(translate('InteractiveEditorPlugin', 'Apply to'))
        group = QtWidgets.QActionGroup(self)
        self.song_action = group.addAction(translate('InteractiveEditorPlugin', 'Whole song'))
        self.section_action = group.addAction('')
        for action in group.actions():
            action.setCheckable(True)
            self.addAction(action)
        self.song_action.setChecked(True)
        self.aboutToShow.connect(self.update_section)

    def _add_caption(self, text):
        """
        Add a line that cannot be chosen. (Not all styles show the text of QMenu's own sections.)
        """
        self.addAction(text).setEnabled(False)

    def _add_lines_action(self, lines, text):
        """
        Add a number of lines to choose.
        """
        action = self.line_actions[lines] = self.addAction(text)
        action.triggered.connect(lambda: self.chosen.emit(lines, self.section_action.isChecked()))

    def reset(self):
        """
        Go back to the whole song, for when another song is edited.
        """
        self.song_action.setChecked(True)

    def update_section(self):
        """
        Name the section that the cursor is in. Without one, only the whole song can be chosen.
        """
        name = self._get_section_name()
        self.section_action.setEnabled(bool(name))
        self.section_action.setText(
            translate('InteractiveEditorPlugin', 'Only {section}').format(section=name) if name else
            translate('InteractiveEditorPlugin', 'Only the section with the cursor'))
        if not name:
            self.reset()

    def _choose_scope(self):
        """
        Choose what to apply it to when that is the current line of the menu, and leave the menu open for the number.

        :return: Whether it was
        """
        action = self.activeAction()
        if action not in (self.song_action, self.section_action):
            return False
        if action.isEnabled():
            action.trigger()
        return True

    def mouseReleaseEvent(self, event):
        """
        A click on what to apply it to does not close the menu.
        """
        if not self._choose_scope():
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        """
        Neither do Enter and the space bar.
        """
        keys = (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter, QtCore.Qt.Key.Key_Space)
        if event.key() not in keys or not self._choose_scope():
            super().keyPressEvent(event)
