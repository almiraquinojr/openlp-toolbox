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
Tests for the VerseTagHighlighter class.
"""
from unittest.mock import patch

from PyQt5 import QtGui
from interactiveeditor.lib.versehighlighter import VerseTagHighlighter, TAG_PATTERN


class TestTagPattern:
    """Tests for the TAG_PATTERN regex"""

    def test_verse_tag_matches(self):
        # GIVEN: The label of a verse
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Verse 1]') is not None

    def test_chorus_tag_matches(self):
        # GIVEN: The label of a chorus
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Chorus 1]') is not None

    def test_bridge_tag_matches(self):
        # GIVEN: The label of a bridge
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Bridge 2]') is not None

    def test_pre_chorus_tag_matches(self):
        # GIVEN: The label of a pre-chorus, with its hyphen
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Pre-Chorus 1]') is not None

    def test_intro_tag_matches(self):
        # GIVEN: The label of an intro
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Intro 1]') is not None

    def test_ending_tag_matches(self):
        # GIVEN: The label of an ending
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Ending 1]') is not None

    def test_other_tag_matches(self):
        # GIVEN: The label of another section
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Other 1]') is not None

    def test_tag_without_number_matches(self):
        # GIVEN: A label without a number
        # WHEN: It is matched
        # THEN: It is a label
        assert TAG_PATTERN.match('[Verse]') is not None

    def test_normal_text_does_not_match(self):
        # GIVEN: A line of the lyrics
        # WHEN: It is matched
        # THEN: It is no label
        assert TAG_PATTERN.match('Amazing grace how sweet the sound') is None

    def test_partial_tag_does_not_match(self):
        # GIVEN: A label that is not closed
        # WHEN: It is matched
        # THEN: It is no label
        assert TAG_PATTERN.match('[Verse 1') is None

    def test_unknown_type_does_not_match(self):
        # GIVEN: A label with a name that OpenLP does not have
        # WHEN: It is matched
        # THEN: It is no label
        assert TAG_PATTERN.match('[Refrain 1]') is None


class TestVerseTagHighlighter:
    """Tests for the VerseTagHighlighter class"""

    def test_highlighter_creation(self):
        """Test that the highlighter can be created"""
        # GIVEN: A document
        document = QtGui.QTextDocument()

        # WHEN: The highlighter is made for it
        highlighter = VerseTagHighlighter(document)

        # THEN: It has no dictionary yet
        assert highlighter.spelling_dictionary is None

    def test_highlight_tag_line(self):
        """Test that tag lines are highlighted"""
        # GIVEN: A highlighter
        document = QtGui.QTextDocument()
        highlighter = VerseTagHighlighter(document)

        # WHEN: It gets a line with a label
        with patch.object(highlighter, 'setFormat') as mock_set_format:
            highlighter.highlightBlock('[Verse 1]')

            # THEN: The line is formatted
            mock_set_format.assert_called_once()

    def test_highlight_non_tag_line_no_spellcheck(self):
        """Test that non-tag lines without spellcheck dictionary are not highlighted"""
        # GIVEN: A highlighter without a dictionary
        document = QtGui.QTextDocument()
        highlighter = VerseTagHighlighter(document)

        # WHEN: It gets a line of the lyrics
        with patch.object(highlighter, 'setFormat') as mock_set_format:
            highlighter.highlightBlock('Amazing grace how sweet the sound')

            # THEN: The line is not formatted
            mock_set_format.assert_not_called()
