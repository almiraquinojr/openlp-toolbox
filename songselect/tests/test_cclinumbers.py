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
Tests for finding missing CCLI numbers, with a real song database.
"""
from datetime import datetime
from unittest.mock import patch

import pytest
from PyQt5 import QtCore, QtWidgets, sip

from openlp.core.db.manager import DBManager
from openlp.core.lib.formattingtags import FormattingTags
from openlp.plugins.songs.lib.db import Author, Song, init_schema

from songselect import songselectplugin  # noqa: F401 - it has the default settings
from songselect.lib import browserkeys, cclinumbersdialog, lyricswindow
from songselect.lib.browserkeys import COPY_LINK, COPY_PAGE
from songselect.lib.cclinumbers import ALL_SONGS, WITHOUT_NUMBER_OR_COPYRIGHT, author_names, has_other_authors, \
    is_same_title, read_link, read_page, save_authors, search_url, songs_to_check
from songselect.lib.cclinumbersdialog import CcliNumbersDialog
from songselect.lib.lyricswindow import lyrics_html

LINK = 'https://songselect.ccli.com/songs/{number}/{title}'
XML = ("<?xml version='1.0' encoding='UTF-8'?>\n<song version=\"1.0\"><lyrics>"
       '<verse type="v" label="1"><![CDATA[{text}]]></verse></lyrics></song>')

# What Ctrl+A and Ctrl+C give on a song's page
PAGE = '''Sign Out
Home
Free Worship Apps

Search SongSelect

Search Title, Artist, Lyric, or a combination

{title}
BASED ON RECORDING
Album
Some Album
Artist
A Band

Add to WorshipTools
Song Number
{number}
Click To Copy
Default Key
G
Lyrics Click To Copy
Verse 1
A line of the song
Authors
{authors}
Themes
PraiseWorship
Translations
Otra (Spanish)
Catalogues
Some Music
Writer, A. N.
Copyrights Click To Copy
{copyright}
Administrators
Some Publishing

\u00a9 2026 CCLI, LLC. All Rights Reserved.
Support
'''


def page(number, title, authors='Writer', copyright='\u00a9 2016 Some Music; Other Music'):
    return PAGE.format(number=number, title=title, authors=authors, copyright=copyright)


@pytest.mark.parametrize('text, number, title', [
    ('https://songselect.ccli.com/songs/7070345/build-my-life', '7070345', 'build my life'),
    (' https://songselect.ccli.com/songs/7070345/build-my-life/viewlyrics\n', '7070345', 'build my life'),
    ('https://songselect.ccli.com/Songs/7070345/build-my-life?a=b#c', '7070345', 'build my life'),
    ('https://songselect.ccli.com/songs/7070345', '7070345', ''),
    ('https://songselect.ccli.com/songs/1/gl%C3%B3ria', '1', 'glória')])
def test_read_link(text, number, title):
    # GIVEN: The address of a song's page
    # WHEN: It is read
    link = read_link(text)

    # THEN: It has the song's number and title
    assert (link.ccli_number, link.title) == (number, title)


@pytest.mark.parametrize('text', [
    '', '7070345', 'https://songselect.ccli.com/search/results?search=a', 'https://example.com/songs/1/a',
    'https://example.com/?u=https://songselect.ccli.com/songs/1/a', 'See https://songselect.ccli.com/songs/1/a',
    'https://songselect.ccli.com/songs/1/a and more', 'https://songselect.ccli.com.example.com/songs/1/a'])
def test_other_text_is_not_a_link(text):
    # GIVEN: A text that is not the address of a song's page
    # WHEN: It is read
    # THEN: It is no link
    assert read_link(text) is None


@pytest.mark.parametrize('line_end', ['\n', '\r\n'])
def test_read_page(line_end):
    # GIVEN: A copied page, with the line ends of one system
    # WHEN: It is read
    details = read_page(page(7, 'My Song', 'Ann One, Bob Two, Jr.,  Cy\u00a0Three').replace('\n', line_end))

    # THEN: It has the number, title, authors and copyright, without what is around them
    assert (details.ccli_number, details.title) == ('7', 'My Song')
    assert details.authors == ['Ann One', 'Bob Two Jr.', 'Cy Three']
    assert details.copyright == '\u00a9 2016 Some Music; Other Music'


def test_read_page_without_search_hint():
    """Not every browser copies the hint in the search box. A title can start like it."""
    # GIVEN: A page without the hint of the search box, and a title that starts like it
    text = page(7, 'Search Me, O God').replace('Search Title, Artist, Lyric, or a combination\n', '')

    # WHEN: It is read
    # THEN: It has the whole title
    assert read_page(text).title == 'Search Me, O God'


def test_read_page_without_copyright():
    """The copyright of the website is not that of the song"""
    # GIVEN: Pages without a copyright, without publishers too, and in the public domain
    # WHEN: They are read
    # THEN: Only the last has a copyright
    assert read_page(page(7, 'My Song', copyright='')).copyright == ''
    assert read_page(page(7, 'My Song', copyright='').replace('Administrators\nSome Publishing\n', '')).copyright == ''
    assert read_page(page(7, 'My Song', copyright='Public Domain')).copyright == 'Public Domain'


def test_read_part_of_a_page():
    # GIVEN: A selected part of a page
    # WHEN: It is read
    details = read_page('My Song\nSong Number\n7\nClick To Copy')

    # THEN: It has what is in that part, and the rest is empty
    assert (details.ccli_number, details.title, details.authors, details.copyright) == ('7', 'My Song', [], '')


@pytest.mark.parametrize('text', ['', 'Song Number', 'My Song\nAuthors\nWriter', 'The Song Number 7 is here'])
def test_other_text_is_not_a_page(text):
    # GIVEN: A text that is not a song's page
    # WHEN: It is read
    # THEN: It is no page
    assert read_page(text) is None


def test_search_url():
    # GIVEN: A title with characters that mean something in an address
    # WHEN: The address to search for it is made
    # THEN: They are encoded
    assert search_url('Rock & Roll + 100%') == \
        'https://songselect.ccli.com/search/results?search=Rock%20%26%20Roll%20%2B%20100%25'


@pytest.mark.parametrize('link_title, titles, same', [
    ('build my life', ('Build my Life',), True),
    ('10000 reasons bless the lord', ('10.000 Reasons (Bless the Lord)',), True),
    ('at the cross love ran red', ('At the Cross',), True),
    ('beautiful savior', ('Beautiful Saviour', None), True),
    ('gloria', ('Glória',), True),
    ('how great is our god', ('Quão grande é o meu Deus', 'How Great Is Our God'), True),
    ('graves into gardens', ('Build my Life', ''), False),
    ('', ('Build my Life',), False)])
def test_is_same_title(link_title, titles, same):
    # GIVEN: The title in a link, and those of a song
    # WHEN: They are compared
    # THEN: Differences in how a title is written do not count
    assert is_same_title(link_title, *titles) is same


@pytest.fixture
def manager(settings, tmp_path):
    manager = DBManager('songs', init_schema, db_file_path=tmp_path / 'songs.sqlite')
    author = Author(display_name='Writer')
    for title, number, temporary in (('Second', '', False), ('First', None, False), ('Third', ' ', False),
                                     ('Numbered', '5', False), ('Temporary', None, True)):
        song = Song(title=title, lyrics=XML.format(text=title + ' words'), search_title=title, search_lyrics='words',
                    ccli_number=number, temporary=temporary)
        if title == 'First':
            song.add_author(author, 'words')
            song.add_author(author, 'music')
        manager.save_object(song)
    yield manager
    manager.session.close()


@pytest.fixture
def open_url():
    with patch.object(cclinumbersdialog.QtGui.QDesktopServices, 'openUrl', return_value=True) as open_url:
        yield open_url


@pytest.fixture
def dialog(manager, open_url):
    # What was copied before the window opened is not used
    QtWidgets.QApplication.clipboard().setText(LINK.format(number=99, title='first'))
    dialog = CcliNumbersDialog(None, manager)
    yield dialog
    dialog.browser_tab.cancel()
    sip.delete(dialog)


@pytest.fixture(autouse=True)
def no_real_keys():
    """The tests never press keys in the browser of whoever runs them. There is no browser, unless a test has one"""
    with patch.object(browserkeys, 'send_keys', side_effect=AssertionError), \
            patch.object(browserkeys, 'activate_browser', return_value=False):
        yield


def copy_text(text):
    QtWidgets.QApplication.clipboard().setText(text)
    QtWidgets.QApplication.processEvents()


def copy(number, title):
    copy_text(LINK.format(number=number, title=title))


def get_song(manager, title):
    return manager.get_object_filtered(Song, Song.title == title)


def number_of(manager, title):
    return manager.get_object_filtered(Song, Song.title == title).ccli_number


def current(dialog):
    return dialog.song_list.currentItem().text(0)


def test_songs_are_listed(dialog):
    # GIVEN: A library with three songs that have no number, and one that has
    # WHEN: The window opens
    items = [dialog.song_list.topLevelItem(row) for row in range(dialog.song_list.topLevelItemCount())]

    # THEN: It lists the three with their authors, and counts them
    assert [(item.text(0), item.text(1)) for item in items] == [('First', 'Writer'), ('Second', ''), ('Third', '')]
    assert '3' in dialog.status_label.text() and dialog.saved_count == 0


def test_song_added_just_now(manager):
    """OpenLP only gives songs a sort key when it reads them from the database"""
    # GIVEN: A song that was just added
    song = Song(title='Added', lyrics='words', search_title='added', search_lyrics='words')
    manager.save_object(song)
    assert not hasattr(song, 'sort_key')

    # WHEN: The songs are listed
    # THEN: It is one of them, in its place
    assert [song.title for song in songs_to_check(manager)] == ['Added', 'First', 'Second', 'Third']


def test_copied_links_are_saved(dialog, manager, open_url):
    # GIVEN: A search for the first song
    dialog.search_button.click()
    open_url.assert_called_once_with(QtCore.QUrl(search_url('First', ['Writer'])))
    before = manager.get_object_filtered(Song, Song.title == 'First').lyrics

    # WHEN: Its link is copied
    copy(11, 'first')

    # THEN: The number is saved, and the lyrics are the same
    song = manager.get_object_filtered(Song, Song.title == 'First')
    assert (song.ccli_number, song.lyrics) == ('11', before)
    # On to the next song, which the browser's second go at the same link is not for
    assert current(dialog) == 'Second' and open_url.call_args[0][0] == QtCore.QUrl(search_url('Second'))

    # WHEN: The clipboard tells of that link once more
    dialog.on_clipboard_changed()

    # THEN: It is not used for the next song
    assert not number_of(manager, 'Second') and dialog.use_button.isHidden()

    # WHEN: The links of the other songs are copied
    copy(12, 'second')
    copy(13, 'third')

    # THEN: Each has its number, and there is nothing left to search for
    assert (number_of(manager, 'Second'), number_of(manager, 'Third')) == ('12', '13')
    assert dialog.saved_count == 3 and open_url.call_count == 3

    # WHEN: Another link is copied for the first song
    # A saved number can be corrected
    dialog.song_list.setCurrentItem(dialog.song_list.topLevelItem(0))
    copy(14, 'first')

    # THEN: Its number is replaced
    assert number_of(manager, 'First') == '14'


@pytest.mark.parametrize('authors, words', [
    (['Ann One'], 'Song%20Ann%20One'), (['Ann One', 'Bob Two', 'Cy Three'], 'Song%20Ann%20One%20Bob%20Two'),
    (['Author Unknown'], 'Song'), ([], 'Song')])
def test_search_url_with_authors(settings, authors, words):
    # GIVEN: A song's authors
    # WHEN: The address to search for it is made
    # THEN: It has the names that help to find the song
    assert search_url('Song', authors).endswith('?search=' + words)


def test_search_title_only(dialog, open_url):
    # GIVEN: A search for a song with its author
    for button in (dialog.title_button, dialog.lyrics_window.title_button):
        dialog.search_button.click()
        assert open_url.call_args[0][0] == QtCore.QUrl(search_url('First', ['Writer']))

        # WHEN: The user searches for the title only, in either window
        button.click()

        # THEN: The author is left out
        assert open_url.call_args[0][0] == QtCore.QUrl(search_url('First'))


def test_other_text_is_ignored(dialog, manager):
    # GIVEN: A window that waits for a link
    # WHEN: Some other text is copied
    QtWidgets.QApplication.clipboard().setText('first')

    # THEN: Nothing is saved
    assert dialog.saved_count == 0 and current(dialog) == 'First'


def test_other_title_needs_confirmation(dialog, manager):
    # GIVEN: A link to a song with another title
    copy(21, 'something-else')

    # THEN: It is not saved, and the user is asked
    assert not number_of(manager, 'First') and not dialog.use_button.isHidden()
    assert 'something else' in dialog.status_label.text()

    # WHEN: The user agrees
    dialog.use_button.click()

    # THEN: It is saved
    assert number_of(manager, 'First') == '21' and dialog.use_button.isHidden()

    # WHEN: Another song is chosen while the user is asked
    # Choosing another song forgets the link
    copy(22, 'something-else')
    dialog.song_list.setCurrentItem(dialog.song_list.topLevelItem(2))

    # THEN: The link is forgotten
    assert dialog.use_button.isHidden()


def test_number_in_use_needs_confirmation(dialog, manager):
    # GIVEN: A link with a number that another song has
    copy(5, 'first')

    # THEN: It is not saved, and the user is told which song that is
    assert not number_of(manager, 'First') and 'Numbered' in dialog.status_label.text()

    # WHEN: The user agrees
    dialog.use_button.click()

    # THEN: It is saved
    assert number_of(manager, 'First') == '5'


def test_search_next_is_remembered(dialog, settings, open_url):
    # GIVEN: Searching for the next song is turned off
    dialog.next_check_box.click()

    # THEN: That is remembered
    assert settings.value('songselect/search next song') is False

    # WHEN: A link is copied
    copy(31, 'first')

    # THEN: The next song is chosen, but not searched for
    assert current(dialog) == 'Second'
    open_url.assert_not_called()


def test_skip(dialog, open_url):
    # GIVEN: The first of three songs
    for title, authors in (('Second', []), ('Third', []), ('First', ['Writer'])):
        # WHEN: It is skipped, and so are those after it
        dialog.skip_button.click()

        # THEN: The next one is searched for, and after the last the first
        assert current(dialog) == title and open_url.call_args[0][0] == QtCore.QUrl(search_url(title, authors))


def test_song_deleted_meanwhile(dialog, manager):
    # GIVEN: A song that was deleted while the window is open
    manager.delete_object(Song, dialog.song_list.topLevelItem(0).data(0, QtCore.Qt.UserRole))

    # WHEN: Its link is copied
    copy(41, 'first')

    # THEN: The user is told that it is not saved
    assert dialog.saved_count == 0 and 'could not be saved' in dialog.status_label.text()


def test_saving_fails(dialog, manager):
    # GIVEN: A library that cannot be written
    with patch.object(manager, 'save_object', side_effect=OSError):
        # WHEN: A link is copied
        copy(51, 'first')

    # THEN: The user is told that it is not saved
    assert dialog.saved_count == 0 and 'could not be saved' in dialog.status_label.text()


def test_browser_does_not_open(dialog, open_url):
    # GIVEN: A computer on which no browser opens
    open_url.return_value = False
    with patch.object(QtWidgets.QMessageBox, 'warning') as warning:
        # WHEN: The user searches for a song
        dialog.search_button.click()

    # THEN: The message has the address
    assert search_url('First', ['Writer']) in warning.call_args[0][2]


def test_closed_window_ignores_links(dialog, manager):
    # GIVEN: A window that is closed
    dialog.done(0)

    # WHEN: A link is copied
    copy(61, 'first')

    # THEN: It is not saved
    assert not number_of(manager, 'First')


def test_nothing_missing(manager, open_url):
    # GIVEN: A library in which each song has a number
    for song in manager.get_all_objects(Song):
        song.ccli_number = str(song.id)
        manager.save_object(song)

    # WHEN: The window opens
    dialog = CcliNumbersDialog(None, manager)

    # THEN: There is nothing to search for
    assert not dialog.search_button.isEnabled() and 'no such songs' in dialog.status_label.text()

    # WHEN: A link is copied
    copy(71, 'first')

    # THEN: It is not saved
    assert dialog.saved_count == 0
    dialog.done(0)


# The lyrics window

def test_lyrics_html(settings):
    # GIVEN: Lyrics with chords, splits and formatting
    text = 'One & [G]two\n[--}{--]\nthree\n[---]\n{st}four{/st} <five>'
    FormattingTags.load_tags()

    # WHEN: They are shown next to the browser
    # THEN: Only the words are left, under the name of the verse
    assert lyrics_html(Song(lyrics=XML.replace('{text}', text))) == \
        '<p><b>Verse 1</b><br>One &amp; two<br>three<br>four &lt;five&gt;</p>'


def test_lyrics_that_cannot_be_read(settings):
    # GIVEN: A song with lyrics that are damaged
    # WHEN: They are shown
    # THEN: There is no text, and no error
    assert lyrics_html(Song(lyrics='not XML')) == ''


def test_lyrics_follow_the_song(dialog):
    # GIVEN: A window without a search yet
    window = dialog.lyrics_window

    # THEN: The lyrics are hidden
    assert window.isHidden()

    # WHEN: The user searches for a song
    dialog.search_button.click()

    # THEN: Its lyrics and author are shown
    assert window.isVisible() and window.windowTitle() == 'First' and window.authors_label.text() == 'Writer'
    assert 'First words' in window.lyrics_edit.toPlainText()

    # WHEN: The song gets its number
    copy(81, 'first')

    # THEN: The lyrics are those of the next song, and it says that the number is saved
    assert window.windowTitle() == 'Second' and 'Second words' in window.lyrics_edit.toPlainText()
    assert 'Saved 81' in window.status_label.text() and window.authors_label.isHidden()

    # WHEN: That song is skipped in the lyrics window
    window.skip_button.click()

    # THEN: Both windows are at the one after it
    assert window.windowTitle() == 'Third' and current(dialog) == 'Third'

    # WHEN: The window is closed
    dialog.done(0)

    # THEN: The lyrics are too
    assert window.isHidden()


def test_confirm_in_lyrics_window(dialog, manager):
    # GIVEN: A link to a song with another title, while the lyrics are shown
    dialog.search_button.click()
    copy(82, 'something-else')
    window = dialog.lyrics_window

    # THEN: The lyrics window asks about it
    assert not window.use_button.isHidden() and 'something else' in window.status_label.text()

    # WHEN: The user agrees there
    window.use_button.click()

    # THEN: The number is saved
    assert number_of(manager, 'First') == '82' and window.use_button.isHidden()


def test_lyrics_window_can_be_closed(dialog, settings):
    """It is back the next time, unless the user turns it off with the check box"""
    # GIVEN: Lyrics that are shown
    dialog.search_button.click()

    # WHEN: The user closes them
    dialog.lyrics_window.closed.emit()

    # THEN: They are hidden, but only for this time
    assert dialog.lyrics_window.isHidden() and not dialog.lyrics_check_box.isChecked()
    assert settings.value('songselect/show lyrics') is True

    # WHEN: The user searches again
    dialog.search_button.click()

    # THEN: They are still hidden
    assert dialog.lyrics_window.isHidden()

    # WHEN: The check box is turned on, and off
    dialog.lyrics_check_box.click()

    # THEN: The lyrics follow it, and that is remembered
    assert dialog.lyrics_window.isVisible()
    dialog.lyrics_check_box.click()
    assert dialog.lyrics_window.isHidden() and settings.value('songselect/show lyrics') is False


def test_lyrics_window_does_not_grow_for_hidden_buttons(dialog):
    # GIVEN: Lyrics that are shown
    dialog.search_button.click()
    window = dialog.lyrics_window
    width = window.width()

    # WHEN: There is something to say, without a question
    window.show_status('Saved', False, True)
    QtWidgets.QApplication.processEvents()

    # THEN: The window is no wider than it has to be
    assert window.width() == max(width, window.minimumSizeHint().width())


def test_lyrics_window_stays_on_the_screen(dialog):
    """Buttons can be wider in another language"""
    # GIVEN: Lyrics that are shown at the edge of the screen
    dialog.search_button.click()
    window = dialog.lyrics_window
    width = window.width()

    # WHEN: Its buttons get wider
    window.new_authors_button.setText('W' * 25)
    window.show_status('Saved', False, True)

    # THEN: The window does too, and stays on the screen
    assert window.width() > width
    assert window.frameGeometry().right() <= window.screen().availableGeometry().right()


def test_lyrics_window_place_is_remembered(dialog, manager, settings):
    # GIVEN: Lyrics that the user has moved
    dialog.search_button.click()
    dialog.lyrics_window.setGeometry(50, 60, 420, 350)

    # WHEN: The window is closed, and opened again
    dialog.done(0)
    other = CcliNumbersDialog(None, manager)
    other.search_button.click()

    # THEN: They are in the same place
    assert other.lyrics_window.geometry() == QtCore.QRect(50, 60, 420, 350)
    other.done(0)


# Copying the whole page

def test_page_fills_in_what_is_missing(dialog, manager):
    """The same authors are not asked about"""
    # GIVEN: A song with an author, but no number or copyright
    # WHEN: Its page is copied
    copy_text(page(91, 'First', 'WRITER'))

    # THEN: It gets both, and its author is the same as before
    song = get_song(manager, 'First')
    assert (song.ccli_number, song.copyright) == ('91', '\u00a9 2016 Some Music; Other Music')
    assert [(author.author.display_name, author.author_type) for author in song.authors_songs] == \
        [('Writer', 'words'), ('Writer', 'music')]
    assert current(dialog) == 'Second' and dialog.new_authors_button.isHidden()

    # WHEN: The page of a song without authors is copied
    # This one has no authors
    copy_text(page(92, 'Second', 'Ann One, Writer'))

    # THEN: It gets those of the page, of which the known one is not added again
    song = get_song(manager, 'Second')
    assert set(author_names(song)) == {'Ann One', 'Writer'} and current(dialog) == 'Third'
    assert len(manager.get_all_objects(Author, Author.display_name == 'Writer')) == 1


def test_unknown_author_is_replaced(dialog, manager):
    # GIVEN: A song of which the author is unknown
    song = get_song(manager, 'Third')
    song.add_author(Author(display_name='Author Unknown'), '')
    manager.save_object(song)
    dialog.song_list.setCurrentItem(dialog.song_list.topLevelItem(2))

    # WHEN: Its page is copied
    copy_text(page(93, 'Third', 'Ann One'))

    # THEN: It gets the author of the page, without a question
    assert author_names(get_song(manager, 'Third')) == ['Ann One']


def test_copyright_is_kept(dialog, manager):
    # GIVEN: A song with a copyright
    song = get_song(manager, 'First')
    song.copyright = 'Mine'
    manager.save_object(song)

    # WHEN: Its page is copied
    copy_text(page(94, 'First'))

    # THEN: It keeps its own copyright
    assert get_song(manager, 'First').copyright == 'Mine'


@pytest.mark.parametrize('use_window', [False, True])
def test_use_other_authors(dialog, manager, open_url, use_window):
    # GIVEN: A song with another author than its page
    dialog.search_button.click()

    # WHEN: The page is copied
    copy_text(page(95, 'First', 'Ann One, Bob Two'))
    buttons = dialog.lyrics_window if use_window else dialog

    # THEN: The number is saved, and the user is asked about the authors, in both windows
    # The number is saved, and the next song waits for the answer
    assert number_of(manager, 'First') == '95' and author_names(get_song(manager, 'First')) == ['Writer']
    assert current(dialog) == 'First' and open_url.call_count == 1 and not buttons.new_authors_button.isHidden()
    assert 'Yours: Writer\nSongSelect: Ann One, Bob Two' in buttons.status_label.text()

    # WHEN: The user takes those of SongSelect
    buttons.new_authors_button.click()

    # THEN: The song has them, and the next one is searched for
    assert set(author_names(get_song(manager, 'First'))) == {'Ann One', 'Bob Two'}
    assert dialog.song_list.topLevelItem(0).text(1) == ', '.join(author_names(get_song(manager, 'First')))
    assert current(dialog) == 'Second' and open_url.call_count == 2
    assert buttons.new_authors_button.isHidden() and buttons.keep_authors_button.isHidden()


@pytest.mark.parametrize('answer', ['keep', 'other song'])
def test_keep_authors(dialog, manager, answer):
    # GIVEN: A question about the authors of a song
    copy_text(page(96, 'First', 'Ann One'))

    # WHEN: The user keeps them, or chooses another song
    if answer == 'keep':
        dialog.lyrics_window.keep_authors_button.click()
    else:
        dialog.song_list.setCurrentItem(dialog.song_list.topLevelItem(1))

    # THEN: The authors are the same, and the question is gone
    assert author_names(get_song(manager, 'First')) == ['Writer']
    assert current(dialog) == 'Second' and dialog.new_authors_button.isHidden()


def test_page_of_another_song_then_authors(dialog, manager):
    # GIVEN: The page of a song with another title and other authors
    copy_text(page(97, 'Something Else', 'Ann One'))

    # THEN: The user is asked about the title
    assert not number_of(manager, 'First') and 'Something Else' in dialog.status_label.text()

    # WHEN: The user agrees
    dialog.use_button.click()

    # THEN: The number is saved, and the user is asked about the authors
    assert number_of(manager, 'First') == '97'
    assert dialog.use_button.isHidden() and not dialog.new_authors_button.isHidden()


def test_changing_authors_is_a_change_of_the_song(manager):
    """SongSync goes by the time a song was changed, and authors that stay keep what they wrote"""
    # GIVEN: A song that was last changed years ago
    song = get_song(manager, 'First')
    song.last_modified = datetime(2020, 1, 1)
    manager.save_object(song)

    # WHEN: Its authors are changed
    assert save_authors(manager, song.id, ['Writer', 'Ann One'])

    # THEN: It is changed now, and the author that stays still wrote both the words and the music
    song = get_song(manager, 'First')
    assert song.last_modified.year > 2020
    assert sorted((author.author.display_name, author.author_type) for author in song.authors_songs) == \
        [('Ann One', ''), ('Writer', 'music'), ('Writer', 'words')]

    # WHEN: The authors of a song that is not there are changed
    # THEN: That fails
    assert not save_authors(manager, 999, ['Writer'])


def test_has_other_authors(manager):
    # GIVEN: A song with two authors
    song = get_song(manager, 'First')
    song.add_author(Author(display_name='Jos\u00e9 Two'), '')

    # WHEN: They are compared with those of a page
    # THEN: Accents, capitals and the order do not count, but a missing author does
    assert not has_other_authors(song, ['Jose Two', 'writer']) and not has_other_authors(song, [])
    assert has_other_authors(song, ['Writer'])


def test_filter(dialog, manager):
    # GIVEN: A song that just got its number and copyright
    def titles():
        return [dialog.song_list.topLevelItem(row).text(0) for row in range(dialog.song_list.topLevelItemCount())]
    copy_text(page(98, 'First'))

    # WHEN: The songs without a number or copyright are listed
    dialog.filter_combo_box.setCurrentIndex(dialog.filter_combo_box.findData(WITHOUT_NUMBER_OR_COPYRIGHT))

    # THEN: It is not one of them
    assert titles() == ['Numbered', 'Second', 'Third']

    # WHEN: All songs are listed
    dialog.filter_combo_box.setCurrentIndex(dialog.filter_combo_box.findData(ALL_SONGS))

    # THEN: It is, and the next song is chosen
    assert titles() == ['First', 'Numbered', 'Second', 'Third']
    # Goes on where it was: the first song is done
    assert current(dialog) == 'Numbered' and '3' in dialog.status_label.text()

    # WHEN: The page of a song that has another number is copied
    # Its number is not replaced without asking
    copy_text(page(99, 'Numbered'))

    # THEN: The user is asked first
    assert number_of(manager, 'Numbered') == '5' and not dialog.use_button.isHidden()

    # WHEN: The page of a song with the number that it has is copied
    copy_text(page(5, 'Another Title'))

    # THEN: Its copyright is saved, although the title differs
    assert get_song(manager, 'Numbered').copyright and current(dialog) == 'Second'


# Copying for the user

@pytest.fixture
def pressed(qapp):
    """The keys that are pressed with Ctrl, which is let go each time. Letters, and otherwise key codes"""
    pressed = []

    def send_keys(keys):
        key = keys[1][0]
        assert keys == [(0x11, True), (key, True), (key, False), (0x11, False)]
        pressed.append(chr(key) if key != browserkeys.KEY_F6 else 'F6')
    with patch.object(browserkeys, 'IS_SUPPORTED', True), patch.object(browserkeys, 'KEY_DELAY', 5), \
            patch.object(browserkeys, 'send_keys', side_effect=send_keys):
        yield pressed


@pytest.mark.parametrize('program, keys, expected', [
    ('chrome.exe', COPY_PAGE, ['F6', 'A', 'C']), ('firefox.exe', COPY_PAGE, ['A', 'C']),
    ('chrome.exe', COPY_LINK, ['L', 'C'])])
def test_keys_in_a_browser(pressed, qtbot, program, keys, expected):
    # GIVEN: A browser in front, or OpenLP
    with patch.object(browserkeys, 'active_program', return_value=program), \
            patch.object(browserkeys, 'activate_browser', return_value=True):

        # WHEN: The page or the address is copied
        assert browserkeys.copy_in_browser(keys)

        # THEN: The keys for that are pressed in that browser
        qtbot.waitUntil(lambda: len(pressed) == len(expected), timeout=2000)
    assert pressed == expected


def test_keys_only_go_to_a_browser(pressed, qtbot):
    # GIVEN: No browser, or another program that comes in front of it
    with patch.object(browserkeys, 'activate_browser', return_value=False):
        # WHEN: The page is copied
        assert not browserkeys.copy_in_browser(COPY_PAGE)
    # The user goes to another program just after the click
    with patch.object(browserkeys, 'activate_browser', return_value=True), \
            patch.object(browserkeys, 'active_program', return_value='winword.exe'):
        assert browserkeys.copy_in_browser(COPY_PAGE)
        qtbot.wait(60)

    # THEN: No keys are pressed
    assert pressed == []


def test_keys_on_other_systems():
    # GIVEN: A system on which keys cannot be pressed
    with patch.object(browserkeys, 'IS_SUPPORTED', False), patch.object(browserkeys, 'send_keys') as send_keys:
        # WHEN: The page is copied
        assert not browserkeys.copy_in_browser(COPY_PAGE)

    # THEN: It says that it cannot, and presses nothing
    send_keys.assert_not_called()


@pytest.fixture
def press_keys():
    with patch.object(cclinumbersdialog, 'copy_in_browser', return_value=True) as press_keys:
        yield press_keys


def test_copy_buttons(dialog, manager, press_keys):
    # GIVEN: The lyrics window next to a browser
    window = dialog.lyrics_window

    # WHEN: The user copies the page with its button
    window.copy_page_button.click()

    # THEN: The keys are pressed, and the page is waited for
    press_keys.assert_called_once_with(COPY_PAGE)
    assert dialog.copy_timer.isActive()

    # WHEN: The page is copied
    copy_text(page(101, 'First'))

    # THEN: The number is saved, and the waiting is over
    assert number_of(manager, 'First') == '101' and not dialog.copy_timer.isActive()

    # WHEN: The user copies the link with its button
    window.copy_link_button.click()

    # THEN: The keys for that are pressed, and the number is saved
    press_keys.assert_called_with(COPY_LINK)
    copy(102, 'second')
    assert number_of(manager, 'Second') == '102' and not dialog.copy_timer.isActive()


def test_copy_without_browser(dialog, press_keys):
    # GIVEN: No browser to press keys in
    press_keys.return_value = False

    # WHEN: The user copies the page with the button
    dialog.lyrics_window.copy_page_button.click()

    # THEN: The user is told what to do, and nothing is waited for
    assert 'in your browser first' in dialog.lyrics_window.status_label.text() and not dialog.copy_timer.isActive()


def test_page_button_copies_the_address(dialog, manager, press_keys, qtbot):
    """With the address bar active, Ctrl+A selects the address: say so, and do not use only the number"""
    # GIVEN: A browser with its address bar active
    dialog.copy_timer.setInterval(50)

    # WHEN: The user copies the page with the button, and gets the address
    dialog.lyrics_window.copy_page_button.click()
    copy(103, 'first')

    # THEN: The user is told that no song was copied, and nothing is saved
    qtbot.waitUntil(lambda: 'No song was copied' in dialog.status_label.text(), timeout=2000)
    assert not number_of(manager, 'First')

    # WHEN: The user copies the address by hand
    # Copying it again by hand works
    copy(104, 'first')

    # THEN: The number is saved
    assert number_of(manager, 'First') == '104'


# What is missing

def test_missing_details(dialog, manager):
    # GIVEN: A song without a number and copyright
    label = dialog.lyrics_window.missing_label

    # THEN: The lyrics window names them
    assert label.text() == 'Missing: CCLI number, copyright'

    # WHEN: Its page is copied, with other authors
    # The line is right while the user is asked about the authors
    copy_text(page(111, 'First', 'Ann One'))

    # THEN: Nothing is missing while the user is asked about those
    assert current(dialog) == 'First' and label.text() == 'Nothing is missing'

    # WHEN: The user keeps the authors
    dialog.keep_authors_button.click()

    # THEN: It names what the next song does not have
    assert current(dialog) == 'Second' and label.text() == 'Missing: CCLI number, copyright, authors'

    # WHEN: That song gets its number only
    copy(112, 'second')
    dialog.song_list.setCurrentItem(dialog.song_list.topLevelItem(1))

    # THEN: The rest is still missing
    assert label.text() == 'Missing: copyright, authors'


def test_unknown_author_is_missing(manager):
    # GIVEN: A song of which the author is unknown
    song = Song(ccli_number='1', copyright='Mine')
    song.add_author(Author(display_name='Author Unknown'), '')

    # WHEN: The window looks what is missing
    # THEN: It is the authors
    assert CcliNumbersDialog.missing_text(song) == 'Missing: authors'


# Searching in the same tab

class Browser(object):
    """A browser with one tab, that does what the keys tell it"""
    def __init__(self, address):
        self.address = address
        self.typed = ''
        self.is_active = True

    def send_keys(self, keys):
        clipboard = QtWidgets.QApplication.clipboard()
        letters = [chr(key) for key, is_down in keys if is_down and key != browserkeys.KEY_CONTROL]
        if letters == ['L']:
            self.typed = self.address
        elif letters == ['C']:
            clipboard.setText(self.typed)
        elif letters == ['V']:
            self.typed = clipboard.text()
        elif letters == [chr(browserkeys.KEY_ENTER)]:
            self.address = self.typed
        return True


@pytest.fixture
def browser():
    browser = Browser(LINK.format(number=1, title='some-song'))
    with patch.object(browserkeys, 'IS_SUPPORTED', True), patch.object(browserkeys, 'KEY_DELAY', 5), \
            patch.object(browserkeys, 'activate_browser', return_value=True), \
            patch.object(browserkeys, 'active_program',
                         side_effect=lambda: 'chrome.exe' if browser.is_active else ''), \
            patch.object(browserkeys, 'send_keys', side_effect=browser.send_keys), \
            patch.object(lyricswindow, 'keep_inactive'):   # Needs the real Windows
        yield browser


def wait_for_tab(dialog, qtbot):
    qtbot.waitUntil(lambda: not dialog.browser_tab.is_busy, timeout=2000)


def test_search_in_same_tab(dialog, manager, browser, open_url, qtbot):
    # GIVEN: A browser with a search page of the plugin, and a text of the user on the clipboard
    copy_text('Something of mine')

    # WHEN: The user searches for a song
    dialog.search_button.click()
    wait_for_tab(dialog, qtbot)

    # THEN: It is found in the same tab
    assert browser.address == search_url('First', ['Writer'])
    open_url.assert_not_called()

    # THEN: The address was not used as a link, and the clipboard is as it was
    # The address of the tab was not used as a link the user copied, and the clipboard is as it was
    assert dialog.saved_count == 0 and dialog.use_button.isHidden()
    assert QtWidgets.QApplication.clipboard().text() == 'Something of mine'

    # WHEN: The song gets its number
    # Going on to the next song does the same
    copy(121, 'first')
    wait_for_tab(dialog, qtbot)

    # THEN: The next one is found in the same tab too
    assert number_of(manager, 'First') == '121' and browser.address == search_url('Second')
    assert dialog.saved_count == 1 and dialog.use_button.isHidden() and current(dialog) == 'Second'


@pytest.mark.parametrize('address', ['https://example.com/', 'https://example.com/?a=https://songselect.ccli.com/',
                                     'https://songselect.ccli.com.example.com/', ''])
def test_other_tabs_are_left_alone(dialog, browser, open_url, qtbot, address):
    """Not even when an address of SongSelect was copied before"""
    # GIVEN: A browser with a tab that is not a search page
    copy_text(search_url('Old'))
    browser.address = address

    # WHEN: The user searches for a song
    dialog.search_button.click()
    wait_for_tab(dialog, qtbot)

    # THEN: That tab stays as it is, and a new one opens
    assert browser.address == address
    open_url.assert_called_once_with(QtCore.QUrl(search_url('First', ['Writer'])))


def test_browser_goes_away(dialog, browser, open_url, qtbot):
    # GIVEN: A search that is going to use the tab of the browser
    dialog.search_button.click()

    # WHEN: Another program comes in front
    browser.is_active = False
    wait_for_tab(dialog, qtbot)

    # THEN: A new tab opens
    open_url.assert_called_once_with(QtCore.QUrl(search_url('First', ['Writer'])))


def test_skip_quickly(dialog, browser, open_url, qtbot):
    """Only the last search counts"""
    # GIVEN: A browser with a search page of the plugin
    dialog.skip_button.click()

    # WHEN: The user skips two songs at once
    dialog.skip_button.click()

    # THEN: The tab only goes to the last search
    qtbot.waitUntil(lambda: browser.address == search_url('Third'), timeout=2000)
    wait_for_tab(dialog, qtbot)
    open_url.assert_not_called()


def test_copy_button_while_the_page_changes(dialog, browser, press_keys):
    # GIVEN: A browser of which the page is changing
    dialog.search_button.click()

    # WHEN: The user copies the page with the button
    dialog.lyrics_window.copy_page_button.click()

    # THEN: No keys are pressed
    press_keys.assert_not_called()


def test_close_while_the_page_changes(dialog, browser, open_url, qtbot):
    # GIVEN: A browser of which the page is about to change
    copy_text('Something of mine')
    address = browser.address
    dialog.search_button.click()

    # WHEN: The window is closed
    dialog.done(0)
    qtbot.wait(60)

    # THEN: The page and the clipboard stay as they are
    assert browser.address == address and QtWidgets.QApplication.clipboard().text() == 'Something of mine'
    open_url.assert_not_called()
