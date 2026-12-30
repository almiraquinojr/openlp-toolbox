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
Tests for "Lines per slide" of the song editor.
"""
import pytest
from PyQt5 import QtCore, QtTest, QtWidgets

from interactiveeditor.lib.interactiveeditor import InteractiveEditorWidget
from interactiveeditor.lib.linesperslide import slide_sizes

SONG = '[Verse 1]\nOne\nTwo\nThree\nFour\nFive\n\n[Chorus 1]\nSix\nSeven'


@pytest.fixture
def editor(settings):
    """The interactive song editor, with its menu"""
    widget = InteractiveEditorWidget()
    widget.create_lines_menu(widget)
    yield widget
    widget.cleanup()
    widget.close()


def _place_cursor(editor, line, column=0):
    cursor = editor.text_edit.textCursor()
    cursor.setPosition(editor.text_edit.document().findBlockByNumber(line).position() + column)
    editor.text_edit.setTextCursor(cursor)


def _cursor(editor):
    cursor = editor.text_edit.textCursor()
    return cursor.block().text(), cursor.positionInBlock()


@pytest.mark.parametrize('count, most, expected', [
    (0, 2, []), (1, 4, [1]), (4, 1, [1, 1, 1, 1]), (4, 2, [2, 2]), (5, 2, [2, 2, 1]), (4, 3, [2, 2]), (7, 3, [3, 2, 2]),
    (5, 4, [3, 2]), (6, 4, [4, 2]), (9, 4, [4, 3, 2]), (9, None, [9]), (0, None, [])])
def test_slide_sizes(count, most, expected):
    """The last slide only has a single line when that cannot be helped"""
    # GIVEN: A number of lines
    # WHEN: They are divided
    result = slide_sizes(count, most)

    # THEN: No slide has too many, and there is no single line at the end when the slide before it can spare one
    assert result == expected


@pytest.mark.parametrize('most, expected', [
    (1, '[Verse 1]\nOne\n\nTwo\n\nThree\n\nFour\n\nFive\n\n[Chorus 1]\nSix\n\nSeven'),
    (2, '[Verse 1]\nOne\nTwo\n\nThree\nFour\n\nFive\n\n[Chorus 1]\nSix\nSeven'),
    (4, '[Verse 1]\nOne\nTwo\nThree\n\nFour\nFive\n\n[Chorus 1]\nSix\nSeven'),
    (None, SONG)])
@pytest.mark.parametrize('text', [
    SONG,
    # Splits made by hand, optional ones, and more than one empty line
    '[Verse 1]\nOne\n\nTwo\nThree\n[---]\nFour\n\n \n\nFive\n\n[Chorus 1]\nSix\n[--}{--]\nSeven'])
def test_whole_song(editor, text, most, expected):
    """All sections are divided again, whatever splits there were, and one undo takes that back"""
    # GIVEN: A song
    editor.text_edit.setPlainText(text)

    # WHEN: A number of lines is chosen
    editor.set_lines_per_slide(most)

    # THEN: The splits are those of that number
    assert editor.text_edit.toPlainText() == expected

    # WHEN: That is undone
    if text != expected:
        editor.text_edit.undo()

    # THEN: The song is as it was
    assert editor.text_edit.toPlainText() == text


def test_only_section(editor):
    """Only the section with the cursor changes when that is chosen"""
    # GIVEN: The cursor in the chorus
    editor.text_edit.setPlainText(SONG)
    _place_cursor(editor, 8)

    # WHEN: One line is chosen for only that section
    editor.set_lines_per_slide(1, only_section=True)

    # THEN: The verse is the same
    assert editor.text_edit.toPlainText() == SONG.replace('Six\n', 'Six\n\n')


def test_choosing_it_again_changes_nothing(editor):
    """Splits that are right already are not an edit"""
    # GIVEN: A song with two lines on a slide
    editor.text_edit.setPlainText('[Verse 1]\nOne\nTwo\n\nThree')

    # WHEN: Two lines are chosen
    editor.set_lines_per_slide(2)

    # THEN: There is nothing to undo
    assert not editor.text_edit.document().isUndoAvailable()


@pytest.mark.parametrize('text', ['', 'No label', '[Verse 1]', '[Verse 1]\n\n[Chorus 1]\n'])
@pytest.mark.parametrize('only_section', [True, False])
def test_without_lyrics_in_sections(editor, text, only_section):
    """Without lyrics in sections nothing happens"""
    # GIVEN: Text without lyrics in a section
    editor.text_edit.setPlainText(text)

    # WHEN: A number of lines is chosen
    editor.set_lines_per_slide(2, only_section)

    # THEN: The text is the same
    assert editor.text_edit.toPlainText() == text


@pytest.mark.parametrize('line, column, expected', [
    (0, 3, ('[Verse 1]', 3)), (1, 3, ('One', 3)), (2, 0, ('Two', 0)), (3, 2, ('Three', 2)), (9, 5, ('Seven', 5))])
def test_cursor_stays_in_the_text(editor, line, column, expected):
    """The cursor stays at the same place in the lyrics"""
    # GIVEN: The cursor somewhere in the song
    editor.text_edit.setPlainText(SONG)
    _place_cursor(editor, line, column)

    # WHEN: Splits are added and removed around it
    results = []
    for most in (1, None):
        editor.set_lines_per_slide(most)
        results.append(_cursor(editor))

    # THEN: It is where it was
    assert results == [expected, expected]


def test_cursor_on_a_split_goes_to_the_line_above(editor):
    """The cursor does not get lost with the split it is on"""
    # GIVEN: The cursor on a split
    editor.text_edit.setPlainText('[Verse 1]\nOne\n\nTwo')
    _place_cursor(editor, 2)

    # WHEN: The split goes away
    editor.set_lines_per_slide(None)

    # THEN: The cursor is at the end of the line above
    assert _cursor(editor) == ('One', 3)


def test_manual_editing_afterwards(editor):
    """The splits are ordinary text: typing, splitting and joining by hand all work, and are what is saved"""
    # GIVEN: A song divided into slides of two lines
    editor.text_edit.setPlainText('[Verse 1]\nOne\nTwo\nThree\nFour')
    editor.set_lines_per_slide(2)

    # WHEN: Someone types a new line at the end
    _place_cursor(editor, 5, 4)
    QtTest.QTest.keyClick(editor.text_edit, QtCore.Qt.Key_Return)
    QtTest.QTest.keyClicks(editor.text_edit, 'Five')
    editor.refresh_slides()

    # THEN: It stays on its slide, as nothing is divided again by itself
    assert editor.get_verses() == [('v1', 'One\nTwo\n[--}{--]\nThree\nFour\nFive')]

    # WHEN: Someone removes the split with Backspace, and adds one elsewhere
    _place_cursor(editor, 4)
    QtTest.QTest.keyClick(editor.text_edit, QtCore.Qt.Key_Backspace)
    _place_cursor(editor, 2)
    editor.insert_slide_split()

    # THEN: That is what is saved
    assert editor.get_verses() == [('v1', 'One\n[--}{--]\nTwo\nThree\nFour\nFive')]

    # WHEN: All of it is undone
    while editor.text_edit.document().isUndoAvailable():
        editor.text_edit.undo()

    # THEN: The song is as it was at first
    assert editor.text_edit.toPlainText() == '[Verse 1]\nOne\nTwo\nThree\nFour'


def test_formatting_stays(editor):
    """Bold text stays bold, also over a new split"""
    # GIVEN: A verse with bold text on two lines
    verse_list = QtWidgets.QTableWidget(1, 1)
    item = QtWidgets.QTableWidgetItem('One {st}two\nthree{/st} four')
    item.setData(QtCore.Qt.UserRole, 'v1')
    verse_list.setItem(0, 0, item)
    editor.set_verses(verse_list)

    # WHEN: It is split between them, and joined again
    results = []
    for most in (1, None):
        editor.set_lines_per_slide(most)
        results.append(editor.get_verses()[0][1])

    # THEN: Both parts are bold
    assert results == ['One {st}two{/st}\n[--}{--]\n{st}three{/st} four', 'One {st}two{/st}\n{st}three{/st} four']


def test_backgrounds_follow_the_first_line(editor):
    """A slide gets the background that its first line had, and one undo gives all of them back"""
    # GIVEN: Three slides of two lines, of which two have a background
    editor.text_edit.setPlainText('[Verse 1]\nA\nB\n\nC\nD\n\nE\nF')
    editor.set_backgrounds(['#111111', '#222222', None])

    def backgrounds():
        return [(part.text, part.background) for part in editor.get_parts()]
    before = backgrounds()

    # WHEN: There are three lines on a slide
    editor.set_lines_per_slide(3)

    # THEN: The second slide starts with a line of the second one
    assert backgrounds() == [('A\nB\nC', '#111111'), ('D\nE\nF', '#222222')]

    # WHEN: That is undone, and there is one line on a slide
    editor.text_edit.undo()
    assert backgrounds() == before
    editor.set_lines_per_slide(1)

    # THEN: Each line has the background it had
    assert backgrounds() == [('A', '#111111'), ('B', '#111111'), ('C', '#222222'), ('D', '#222222'), ('E', None),
                             ('F', None)]


def test_menu(editor, qtbot):
    """What to apply it to is chosen without closing the menu, and starts at the whole song"""
    # GIVEN: The menu, open, with the cursor in the chorus
    editor.text_edit.setPlainText(SONG)
    _place_cursor(editor, 8)
    menu = editor.lines_menu
    menu.popup(QtCore.QPoint(0, 0))
    assert menu.song_action.isChecked() and menu.section_action.text() == 'Only Chorus 1'

    # WHEN: That section is clicked
    qtbot.mouseClick(menu, QtCore.Qt.LeftButton, pos=menu.actionGeometry(menu.section_action).center())

    # THEN: It is chosen, and the menu is still open
    assert menu.section_action.isChecked() and menu.isVisible()

    # WHEN: One line is clicked
    qtbot.mouseClick(menu, QtCore.Qt.LeftButton, pos=menu.actionGeometry(menu.line_actions[1]).center())

    # THEN: The menu closes and only the chorus changed
    assert not menu.isVisible()
    assert editor.text_edit.toPlainText() == SONG.replace('Six\n', 'Six\n\n')

    # WHEN: Another song is edited
    editor.show_editor()

    # THEN: It is for the whole song again
    assert menu.song_action.isChecked()


def test_menu_with_the_keyboard(editor, qtbot):
    """Enter on what to apply it to keeps the menu open too"""
    # GIVEN: The menu, open, at the section
    editor.text_edit.setPlainText(SONG)
    menu = editor.lines_menu
    menu.popup(QtCore.QPoint(0, 0))
    menu.setActiveAction(menu.section_action)

    # WHEN: Enter is pressed there, and then on two lines
    qtbot.keyClick(menu, QtCore.Qt.Key_Return)
    assert menu.isVisible() and menu.section_action.isChecked()
    menu.setActiveAction(menu.line_actions[2])
    qtbot.keyClick(menu, QtCore.Qt.Key_Return)

    # THEN: The verse is divided
    assert editor.text_edit.toPlainText() == SONG.replace('Two\n', 'Two\n\n').replace('Four\n', 'Four\n\n')


def test_menu_without_a_section(editor):
    """Above the first label there is only the whole song to choose"""
    # GIVEN: The section chosen, and then the cursor in none
    editor.text_edit.setPlainText('Text\n' + SONG)
    editor.lines_menu.section_action.setChecked(True)

    # WHEN: The menu opens
    editor.lines_menu.update_section()

    # THEN: It is for the whole song
    assert editor.lines_menu.song_action.isChecked() and not editor.lines_menu.section_action.isEnabled()
