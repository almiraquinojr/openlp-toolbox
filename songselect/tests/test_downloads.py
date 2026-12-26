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
Tests for finding and importing the songs downloaded from SongSelect.
"""
import os
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from openlp.core.common.registry import Registry
from openlp.core.db.manager import DBManager
from openlp.plugins.songs.lib import upgrade
from openlp.plugins.songs.lib.db import Song, init_schema

from songselect.lib import downloads
from songselect.lib.downloads import Download, DownloadFolder, import_download, is_in_library

RESOURCES = Path(__file__).parent / 'resources'
CHORDPRO = ('{title: Chord Song}\n{artist: Someone Else}\n{comment: Verse 1}\n[G]Line one [C]of the verse\n'
            '[D]Line two\n\nCCLI Song # 7654321\n© 2020 Someone\nCCLI License # 999\n')


@pytest.fixture
def manager(settings, tmp_path):
    """A real, empty song database"""
    manager = DBManager('songs', init_schema, db_file_path=tmp_path / 'songs.sqlite', upgrade_mod=upgrade)
    yield manager
    manager.session.close()
    manager.session.get_bind().dispose()


def lyrics(title='Test', number='11'):
    return '{title}\n\n\nVerse 1\nA line\n\n\nSomeone\nCCLI Song #{number}\n© 2023 Us\nCCLI License #22\n'.format(
        title=title, number=number)


def test_text_download():
    # GIVEN: The lyrics that SongSelect gives as a text file
    text = downloads.read_text(RESOURCES / 'TestSong2023.txt')

    # WHEN: They are read
    download = Download(Path('a.txt'), 0, text)

    # THEN: They have a title and number, and are a song
    assert '\r' not in text
    assert (download.title, download.ccli_number, download.is_chordpro) == ('Test Song', '123456', False)
    assert download.is_song


def test_chordpro_download():
    # GIVEN: A song that SongSelect gives as ChordPro
    # WHEN: It is read
    download = Download(Path('a.txt'), 0, CHORDPRO)

    # THEN: It has a title and number, and is ChordPro
    assert (download.title, download.ccli_number, download.is_chordpro) == ('Chord Song', '7654321', True)


@pytest.mark.parametrize('line, number', [
    ('CCLI Song # 0000001', '0000001'), ('CCLI-Liednummer: 2672885', '2672885'), ('CCLI Song #42', '42')])
def test_ccli_number(line, number):
    """The song's number is found in any language, and not taken for the licence number below it"""
    # GIVEN: A song with its number in one of the languages, and a licence number below it
    # WHEN: It is read
    # THEN: It has the song's number
    assert Download(Path('a.txt'), 0, 'Title\n\n' + line + '\nCCLI License # 99\n').ccli_number == number


@pytest.mark.parametrize('text', ['', 'Shopping list\nmilk\n', 'Our CCLI licence is 1234\n'])
def test_other_text_files_are_not_songs(text):
    # GIVEN: A text file that is not from SongSelect
    # WHEN: It is read
    # THEN: It is no song
    assert not Download(Path('a.txt'), 0, text).is_song


def test_read_text_encodings(tmp_path):
    # GIVEN: A file in each of the encodings that a browser may save
    path = tmp_path / 'song.txt'
    for encoding in ('utf-8', 'utf-8-sig', 'cp1252'):
        path.write_bytes('Canção\r\n© 2020'.encode(encoding))

        # WHEN: It is read
        # THEN: The text is the same
        assert downloads.read_text(path) == 'Canção\n© 2020'


def test_scan(tmp_path):
    """Recent SongSelect files are listed, newest first; everything else is ignored"""
    # GIVEN: A folder with songs, old and new, and other files
    now = time.time()
    for name, text, age in [('old.txt', lyrics('Old'), 25 * 3600), ('first.txt', lyrics('First'), 60),
                            ('second.TXT', lyrics('Second'), 5), ('notes.txt', 'notes', 5), ('empty.txt', '', 5),
                            ('song.txt.crdownload', lyrics('Unfinished'), 5),
                            ('big.txt', lyrics('Big') + 'x' * downloads.MAX_SIZE, 5)]:
        (tmp_path / name).write_text(text, encoding='utf-8')
        os.utime(tmp_path / name, (now - age, now - age))
    (tmp_path / 'folder.txt').mkdir()

    # WHEN: It is looked through
    # THEN: Only the recent songs are found, the newest first
    assert [download.title for download in DownloadFolder(tmp_path).scan()] == ['Second', 'First']


def test_scan_reads_only_changed_files(tmp_path):
    # GIVEN: A download that is not finished
    path = tmp_path / 'song.txt'
    path.write_text('Title\n')    # Not finished yet
    folder = DownloadFolder(tmp_path)

    # WHEN: The folder is looked through
    # THEN: There is no song
    assert folder.scan() == []

    # WHEN: The download is finished
    path.write_text(lyrics('Title'), encoding='utf-8')

    # THEN: The song is found
    assert [download.title for download in folder.scan()] == ['Title']

    # WHEN: The folder is looked through once more
    with patch.object(downloads, 'read_text') as read_text:
        assert len(folder.scan()) == 1

    # THEN: The file is not read again, as it is the same
    read_text.assert_not_called()


def test_scan_missing_folder(tmp_path):
    # GIVEN: A folder that is not there
    # WHEN: It is looked through
    # THEN: That fails
    with pytest.raises(OSError):
        DownloadFolder(tmp_path / 'missing').scan()


@pytest.mark.parametrize('name, number, copyright', [
    ('TestSong2023.txt', '123456', '© 2023 OpenLP Music'), ('TestSong.txt', '0000000', '© 2011 OpenLP Programmer')])
def test_import_lyrics(manager, name, number, copyright):
    """Both of SongSelect's text layouts end up as a complete song"""
    # GIVEN: A song in one of the layouts of SongSelect, which is not in the library
    path = RESOURCES / name
    assert not is_in_library(manager, number)

    # WHEN: It is imported
    assert import_download(manager, Download(path, 0, downloads.read_text(path)))

    # THEN: It is in the library, with all that the file has
    song = manager.get_all_objects(Song)[0]
    assert song.title == 'Test Song' and song.ccli_number == number
    assert song.copyright.startswith(copyright)
    assert sorted(author.display_name for author in song.authors) == ['Author One', 'Author Two']
    assert 'Line Four Verse Two' in song.lyrics and song.lyrics.count('<verse ') == 2
    assert is_in_library(manager, number)


def test_import_chordpro(manager):
    """The CCLI number is kept, which OpenLP's own importer drops"""
    # GIVEN: A song as ChordPro
    # WHEN: It is imported
    assert import_download(manager, Download(Path('a.txt'), 0, CHORDPRO))

    # THEN: It is in the library with its number, which is not in the lyrics
    song = manager.get_all_objects(Song)[0]
    assert (song.title, song.ccli_number) == ('Chord Song', '7654321')
    assert 'Line one' in song.lyrics and 'CCLI' not in song.lyrics


@pytest.mark.parametrize('text', ['Title only\nCCLI Song # 5\n', '{title: No verses}\nCCLI Song # 5\n'])
def test_import_incomplete_song(manager, text):
    # GIVEN: A file without a part that a song needs
    # WHEN: It is imported
    # THEN: That fails, and nothing is added
    assert not import_download(manager, Download(Path('a.txt'), 0, text))
    assert manager.get_all_objects(Song) == []


def test_import_error(manager):
    # GIVEN: An importer that fails
    with patch.object(downloads.LyricsImport, 'do_import_txt_file', side_effect=ValueError):
        # WHEN: A song is imported
        # THEN: That is told, and OpenLP's settings are back
        assert not import_download(manager, Download(Path('a.txt'), 0, lyrics()))
    assert Registry().get('settings') is not None
