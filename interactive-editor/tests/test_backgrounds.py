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
Tests for the backgrounds of single slides: saving them, finding their slides again, and showing them in OpenLP.
"""
import json
from unittest.mock import MagicMock

import pytest
from PyQt5 import QtGui

from interactiveeditor.lib import slidebackgrounds
from interactiveeditor.lib.backgrounds import CUSTOM, METADATA_KEY, SONGS, BackgroundStore, Part, add_media, \
    background_css, background_image, background_video, media_folder, list_media, match_entries, remove_media, \
    set_slide_backgrounds, split_verse, to_entries
from openlp.core.common.registry import Registry
from openlp.core.lib.serviceitem import ServiceItem

RED, BLUE = 'color:#ff0000', 'color:#0000ff'
SONG = [('v1', 'One'), ('v1', 'Two words here'), ('c1', 'Praise God'), ('c1', 'Praise God'), ('v2', 'Four')]


def _with(parts, *backgrounds):
    return [Part(*part, background) for part, background in zip(parts, backgrounds)]


def _picture(path, color='#00ff00'):
    image = QtGui.QImage(32, 18, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor(color))
    assert image.save(str(path))
    return path


@pytest.fixture
def store(data_folder):
    return BackgroundStore()


def test_save_and_load(store):
    """Backgrounds come back on the same slides, also of slides with the same words, and per song"""
    # GIVEN: A song and a custom slide with backgrounds
    backgrounds = [None, RED, None, BLUE, None]
    store.save(SONGS, 1, 'Song', _with(SONG, *backgrounds))
    store.save(CUSTOM, 1, 'Notices', _with([('', 'Hello')], RED))

    # WHEN: They are loaded
    # THEN: Each has its own on the same slides, and another song has none
    assert store.load(SONGS, 1, 'Song', SONG) == backgrounds
    assert store.load(CUSTOM, 1, 'Notices', [('', 'Hello')]) == [RED]
    assert store.load(SONGS, 2, 'Song', SONG) == [None] * 5
    assert store.count_uses(RED) == 2 and store.count_uses(BLUE) == 1

    # WHEN: The song is saved without backgrounds
    store.save(SONGS, 1, 'Song', _with(SONG, *[None] * 5))

    # THEN: Nothing is left of it in the file
    assert store.count_uses(RED) == 1
    assert '1' not in json.loads(store.path.read_text('utf-8'))[SONGS]


def test_number_used_again(store):
    """The database gives a new song the number of a deleted one: it does not get its backgrounds"""
    # GIVEN: A song with a background
    store.save(SONGS, 1, 'Song', _with(SONG, RED, None, None, None, None))

    # WHEN: A song with the same number is loaded
    # THEN: It has none when the words are different, and keeps them when only the title is
    assert store.load(SONGS, 1, 'Other', [('v1', 'Something else')]) == [None]
    # A song that was only renamed keeps them
    assert store.load(SONGS, 1, 'Other', SONG)[0] == RED


def test_broken_file(store):
    """A file that cannot be read is put aside, and does not stop anything"""
    # GIVEN: A file that is damaged
    store.path.write_text('{"songs": ', 'utf-8')

    # WHEN: Backgrounds are loaded and saved
    # THEN: It starts empty, works, and the damaged file is still there under another name
    assert store.load(SONGS, 1, 'Song', SONG) == [None] * 5
    store.save(SONGS, 1, 'Song', _with(SONG, RED, None, None, None, None))
    assert store.load(SONGS, 1, 'Song', SONG)[0] == RED
    assert store.path.with_suffix('.broken').is_file()


@pytest.mark.parametrize('parts, expected', [
    # Formatting, line breaks and optional splits do not matter
    ([('v1', '{st}One{/st}'), ('v1', 'Two\n[---]\nwords here')], [None, RED]),
    # A slide added before it, and one taken away
    ([('v1', 'New'), ('v1', 'One'), ('v1', 'Two words here')], [None, None, RED]),
    ([('v1', 'Two words here')], [RED]),
    # A small change, and other text in its place
    ([('v1', 'One'), ('v1', 'Two words there')], [None, RED]),
    ([('v1', 'One'), ('v1', 'xyz')], [None, None]),
    # Not in another section
    ([('v2', 'Two words here')], [None]),
])
def test_text_changed_elsewhere(parts, expected):
    # GIVEN: A song with a background, of which the words were changed without the editor
    entries = to_entries(_with(SONG, None, RED, None, None, None))

    # WHEN: The backgrounds are matched with the new words
    # THEN: They are on the slides that are most like the old ones
    assert match_entries(parts, entries) == expected


def test_split_verse():
    """The parts of a verse are the slides it makes"""
    # GIVEN: A verse with forced splits and an optional one
    # WHEN: It is divided into slides
    parts = split_verse('V1', 'One\n[--}{--]\ntwo\n[---]\nthree\n[--}{--]\n')

    # THEN: Only the forced ones divide it
    assert parts == [('v1', 'One'), ('v1', 'two\n[---]\nthree')]


def test_images(data_folder, tmp_path, qapp):
    """Images are copied, once, under a free name"""
    # GIVEN: Images in other folders
    (tmp_path / 'other').mkdir()

    # WHEN: They are added
    first = add_media(_picture(tmp_path / 'a.png'), None)

    # THEN: Each is copied once, and one with the name of another gets a number
    assert first == 'image:a.png' and background_image(first).parent == media_folder()
    assert add_media(_picture(tmp_path / 'other' / 'same.png'), None) == first
    second = add_media(_picture(tmp_path / 'other' / 'a.png', '#ff0000'), None)
    assert second == 'image:a (2).png' and list_media() == [second, first]

    # WHEN: A file that is no image is added
    (tmp_path / 'text.png').write_text('not a picture')

    # THEN: It is refused
    assert add_media(tmp_path / 'text.png', None) is None and add_media(tmp_path / 'none.png', None) is None

    # WHEN: An image is removed
    remove_media(first)

    # THEN: Its file is gone
    assert background_image(first) is None and list_media() == [second]


def _stills(source, first, still):
    _picture(first, '#000000')
    _picture(still)
    return True


def test_videos(data_folder, tmp_path, qapp):
    """A video is copied with two stills. Without VLC, or when it cannot be played, it is not added"""
    # GIVEN: A video
    source = tmp_path / 'Sea.MP4'
    source.write_bytes(b'video')

    # WHEN: It is added on a computer that cannot play it
    # THEN: It is refused
    assert add_media(source, lambda *paths: False) is None and list_media() == []

    # WHEN: It is added on one that can
    video = add_media(source, _stills)

    # THEN: It is copied with its stills
    assert video == 'video:Sea.MP4' and list_media() == [video]

    # WHEN: It is added again
    # THEN: It is the same one
    assert add_media(source, None) == video
    assert background_video(video) == media_folder() / 'Sea.MP4' and background_video('image:Sea.MP4') is None
    assert background_css(video).endswith("/stills/Sea.MP4.jpg')")
    assert background_css(video, is_first_frame=True).endswith("/stills/Sea.MP4.first.jpg')")

    # WHEN: It is removed
    remove_media(video)

    # THEN: Its files are gone
    assert not list(media_folder().rglob('*.*'))
    assert background_video(video) is None and background_css(video) is None


def test_css(data_folder, tmp_path, qapp):
    """What the display page gets. A service file from someone else cannot get to other files, or add its own style"""
    # GIVEN: An image with characters in its name that mean something in CSS
    css = background_css(add_media(_picture(tmp_path / "It's (1) a.png"), None))

    # THEN: They are encoded
    assert css.startswith("url('file:///") and css.count("'") == 2 and css.endswith("It%27s%20%281%29%20a.png')")
    assert background_css(RED) == '#ff0000'

    # WHEN: The background is something that this plugin does not make
    for wrong in (None, '', 'image:../a.png', f'image:{tmp_path}/x.png', 'image:gone.png', 'color:red;}', 'other'):
        # THEN: There is no CSS for it
        assert background_css(wrong) is None


# ---- In OpenLP -------------------------------------------------------------------------------------------------------

@pytest.fixture
def active(settings, state):
    """The plugin active, with a renderer that puts one line on a slide"""
    renderer = MagicMock()
    renderer.format_slide.side_effect = lambda text, item: text.split('\n')
    Registry().register('renderer', renderer)
    plugin = MagicMock()
    Registry().register('interactive_editor_plugin', plugin)
    return plugin


@pytest.fixture
def item(active, monkeypatch):
    monkeypatch.setattr(ServiceItem, '_create_slides', slidebackgrounds._wrap_create_slides(ServiceItem._create_slides))
    plugin = MagicMock()
    plugin.name = 'songs'
    return ServiceItem(plugin)


def _backgrounds(item):
    return [slide.get('metadata', {}).get(METADATA_KEY) for slide in item.slides]


def test_verse_order(item):
    """Slides get the background of their part wherever the verse order has it, also twice in a row"""
    # GIVEN: A song that is shown in its verse order, with a chorus that comes twice
    item.add_from_text('Title', 'O1', metadata={'songs_first_slide_type': 1})
    for label, text in (('V1', 'One'), ('V1', '{uc}Two words here{/uc}'), ('C1', 'Praise God'), ('C1', 'Praise God'),
                        ('C1', 'Praise God'), ('C1', 'Praise God'), ('V1', 'One')):
        item.add_from_text(text, label)

    # WHEN: It gets its backgrounds
    set_slide_backgrounds(item.slides, _with(SONG, None, RED, None, BLUE, None))

    # THEN: Each slide has that of its words, and what OpenLP noted is still there
    assert _backgrounds(item) == [None, None, RED, None, BLUE, None, BLUE, None]
    assert item.slides[0]['metadata'] == {'songs_first_slide_type': 1}

    # WHEN: The backgrounds are taken away
    set_slide_backgrounds(item.slides, [])

    # THEN: Nothing is left of them
    assert not any(_backgrounds(item)) and 'metadata' not in item.slides[2]


def test_custom_slides(item):
    """Custom slides have no sections: they are taken in order"""
    # GIVEN: Custom slides, of which two have the same words
    for text in ('Same', '', 'Same'):
        item.add_from_text(text)

    # WHEN: They get their backgrounds
    set_slide_backgrounds(item.slides, _with([('', 'Same'), ('', ''), ('', 'Same')], None, RED, BLUE))

    # THEN: Each has its own, in the order of the slides
    assert _backgrounds(item) == [None, RED, BLUE]


def test_slide_split_by_the_renderer(item):
    """All slides that a text is split into have its background, and a service file keeps it"""
    # GIVEN: A text that OpenLP makes two slides of
    item.add_from_text('a\nb', 'V1')
    item.add_from_text('c', 'V2')

    # WHEN: It gets a background
    set_slide_backgrounds(item.slides, _with([('v1', 'a\nb'), ('v2', 'c')], RED, None))

    # THEN: Both have it
    assert [slide.get('background') for slide in item.rendered_slides] == [RED, RED, None]

    # WHEN: They are saved in a service file, and loaded again
    saved = json.loads(json.dumps(item.get_service_repr(False)))
    loaded = ServiceItem(None)
    loaded.set_from_service({'serviceitem': saved})

    # THEN: Both still have it
    assert [slide.get('background') for slide in loaded.rendered_slides] == [RED, RED, None]

    # WHEN: The backgrounds are taken away
    # Taken away again
    set_slide_backgrounds(item.slides, [])
    item.render_text_items()

    # THEN: None has it
    assert not any('background' in slide for slide in item.rendered_slides)


def test_generated_items_have_saved_backgrounds(active, store):
    """Songs get their backgrounds when OpenLP makes a service item of them, unless the plugin is inactive"""
    # GIVEN: A song with a background
    store.save(SONGS, 7, 'Song', _with([('v1', 'One')], RED))

    def generate(media_item, service_item, **kwargs):
        service_item.add_from_text('One', 'V1')
        service_item.edit_id = 7
        return True
    wrapped = slidebackgrounds._wrap_generate(generate, SONGS, lambda media_item, item_id: ('Song', [('v1', 'One')]))

    # WHEN: OpenLP makes an item for the service of it, with the plugin switched on or off
    for is_active, expected in ((True, [RED]), (False, [None])):
        active.is_active.return_value = is_active
        service_item = ServiceItem(None)

        # THEN: It only has the background when it is on
        assert wrapped(None, service_item, item=None) is True
        assert _backgrounds(service_item) == expected


def test_error_does_not_stop_a_song(active):
    """A song is shown without its backgrounds when they cannot be read"""
    # GIVEN: Backgrounds that cannot be read
    def fail(media_item, item_id):
        raise OSError
    wrapped = slidebackgrounds._wrap_generate(lambda media_item, service_item, **kwargs: True, SONGS, fail)

    # WHEN: OpenLP makes an item for the service
    # THEN: It does, without them
    assert wrapped(None, ServiceItem(None)) is True


def test_display(active):
    """The page is only changed for slides with a background, and gets no names of our own"""
    # GIVEN: A display
    display, original = MagicMock(is_display=False, _slide_videos=None), MagicMock()
    load_verses = slidebackgrounds._wrap_load_verses(original)
    plain = [{'verse': 0, 'text': 'a'}]

    # WHEN: It gets slides without a background
    load_verses(display, plain, True)

    # THEN: OpenLP does it as always
    original.assert_called_once_with(display, plain, True)
    display._run_javascript.assert_not_called()

    # WHEN: It gets a slide with one
    load_verses(display, plain + [{'verse': 1, 'text': 'b', 'background': RED}])

    # THEN: The page is made ready for it, once, and gets it as CSS
    display._run_javascript.assert_called_once_with(slidebackgrounds.PAGE_SCRIPT)
    assert [verse['background'] for verse in original.call_args[0][1]] == [None, '#ff0000']

    # WHEN: The plugin is switched off
    active.is_active.return_value = False
    load_verses(display, [{'verse': 1, 'text': 'b', 'background': RED}])

    # THEN: The page gets no background
    assert original.call_args[0][1][0]['background'] is None
    display._run_javascript.assert_called_once()


def test_display_with_a_video(active, data_folder, tmp_path, qapp):
    """The audience's display gets the first frame and plays the video. The previews get the other still"""
    # GIVEN: A slide with a video, on the display and in the preview
    (tmp_path / 'a.mp4').write_bytes(b'video')
    video = add_media(tmp_path / 'a.mp4', _stills)
    verses = [{'verse': 0, 'text': 'a'}, {'verse': 1, 'text': 'b', 'background': video}]
    display, preview = MagicMock(is_display=True), MagicMock(is_display=False, _slide_videos=None)
    Registry().register('live_controller', MagicMock(displays=[display]))
    original = MagicMock()
    load_verses = slidebackgrounds._wrap_load_verses(original)

    # WHEN: The display gets it
    load_verses(display, verses)

    # THEN: It has the first frame, and the video to play
    shown = original.call_args[0][1]
    assert [verse['video'] for verse in shown] == [False, True] and '.first.jpg' in shown[1]['background']
    display._slide_videos.set_paths.assert_called_once_with([None, background_video(video)])

    # WHEN: The preview gets it
    load_verses(preview, verses)

    # THEN: It only has a still
    shown = original.call_args[0][1]
    assert not shown[1]['video'] and shown[1]['background'].endswith("/a.mp4.jpg')")
    assert preview._slide_videos is None

    # WHEN: The display gets slides without a video
    # Slides without any stop what plays
    load_verses(display, verses[:1])

    # THEN: Nothing is left to play
    display._slide_videos.set_paths.assert_called_with([])
