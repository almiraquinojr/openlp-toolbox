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
Tests of what the plugin does with themes.
"""
import json

import pytest
from conftest import make_image

from openlp.core.common.registry import Registry
from openlp.core.lib.theme import Theme
from openlp.core.state import State
from themedesigner.lib import themes
from themedesigner.lib.common.library import IMAGE
from themedesigner.lib.themes import FOOTER, MAIN, ThemeError


@pytest.fixture
def design(manager):
    """The design of the theme with an image."""
    return themes.to_design(manager.get_theme_data('Sunset'))


def on_disk(manager, name):
    return json.loads((manager.theme_path / name / f'{name}.json').read_text())


def test_design_is_a_copy(manager, design):
    # GIVEN: The design of a theme
    # WHEN: It is changed
    design['font_main_size'] = 99

    # THEN: The theme of OpenLP is not, and the theme made of the design is
    assert manager.get_theme_data('Sunset').font_main_size == 52
    assert themes.to_theme(design).font_main_size == 99


def test_save_without_changes_keeps_everything(manager, design):
    # GIVEN: A theme on disk
    before = on_disk(manager, 'Sunset')

    # WHEN: Its design is saved without changes
    background = themes.save(design)

    # THEN: Only OpenLP's note of where the image came from is different
    after = on_disk(manager, 'Sunset')
    assert {name for name in after if after[name] != before[name]} <= {'background_source'}
    assert background == manager.theme_path / 'Sunset' / 'sunset.png' and background.is_file()


def test_save_copies_the_background(manager, design, picture):
    # GIVEN: A design with another picture
    design['background_filename'] = picture

    # WHEN: It is saved
    background = themes.save(design)
    manager.load_themes()

    # THEN: OpenLP has it in the theme's folder, and the old one is still there for undo
    assert background.read_bytes() == picture.read_bytes()
    assert manager.get_theme_data('Sunset').background_filename == background
    assert (manager.theme_path / 'Sunset' / 'sunset.png').is_file()


def test_another_background_with_the_same_name(manager, design, tmp_path):
    # GIVEN: Another picture with the name of the one the theme has
    (tmp_path / 'other').mkdir()
    old = (manager.theme_path / 'Sunset' / 'sunset.png').read_bytes()
    design['background_filename'] = make_image(tmp_path / 'other' / 'sunset.png', '#00ff00')

    # WHEN: It is saved, twice
    background = themes.save(design)
    again = themes.save(design)

    # THEN: It has a name of its own, and the old one is as it was
    assert background.name == again.name == 'sunset-2.png'
    assert (manager.theme_path / 'Sunset' / 'sunset.png').read_bytes() == old


@pytest.mark.parametrize('kind', ['image', 'video', 'stream'])
def test_save_needs_a_background(manager, design, kind):
    # GIVEN: A design with a type of background for which nothing was chosen
    before = on_disk(manager, 'Sunset')
    design.update(background_type=kind, background_filename=None)

    # WHEN: It is saved
    # THEN: That fails, and the theme stays as it was
    with pytest.raises(ThemeError):
        themes.save(design)
    assert on_disk(manager, 'Sunset') == before


def test_save_with_a_background_that_is_gone(manager, design, picture):
    # GIVEN: A design with a file that was removed after it was chosen
    design['background_filename'] = picture
    picture.unlink()

    # WHEN: It is saved
    # THEN: That fails with the name of the file
    with pytest.raises(ThemeError, match='sea.png'):
        themes.save(design)


def test_save_tells_that_writing_failed(manager, design, monkeypatch):
    # GIVEN: A disk that cannot be written to, which OpenLP only puts in its log
    monkeypatch.setattr(manager, 'save_theme', lambda theme: None)
    design['font_main_size'] = 77

    # WHEN: The design is saved
    # THEN: That fails
    with pytest.raises(ThemeError):
        themes.save(design)


def test_a_stream(manager, design):
    # GIVEN: A design with a live stream
    design.update(background_type='stream', background_filename='devicestream:dshow://')

    # WHEN: It is saved
    assert themes.save(design) is None
    manager.load_themes()

    # THEN: OpenLP has it as its own wizard saves it
    theme = manager.get_theme_data('Sunset')
    assert theme.background_filename == theme.background_source == 'devicestream:dshow://'


def test_default_place_is_that_of_openlp(manager):
    # GIVEN: OpenLP's place for a new theme
    theme = Theme()

    # WHEN: Areas get the default place
    main, footer = themes.default_place(MAIN), themes.default_place(FOOTER)

    # THEN: It is the same, and OpenLP moves them when the screen changes
    assert main == {'font_main_x': theme.font_main_x, 'font_main_y': theme.font_main_y,
                    'font_main_width': theme.font_main_width, 'font_main_height': theme.font_main_height,
                    'font_main_override': False}
    assert footer['font_footer_y'] == 972 and footer['font_footer_override'] is False


@pytest.mark.parametrize('place, expected', [
    ((100, 50, 800, 600), (100, 50, 800, 600)), ((-40, -5, 800, 600), (0, 0, 800, 600)),
    ((1500, 900, 800, 600), (1500, 900, 420, 180)), ((5000, 5000, 1, 1), (1910, 1070, 10, 10))])
def test_places_are_on_the_screen(manager, place, expected):
    # GIVEN: A screen of 1920 x 1080
    # WHEN: An area is put somewhere
    settings = themes.make_place(MAIN, *place)

    # THEN: It is on the screen, where OpenLP leaves it
    assert themes.get_place(settings, MAIN) == expected
    assert settings['font_main_override'] is True


@pytest.mark.parametrize('name', ['full', *themes.LAYOUTS])
def test_layouts(manager, design, name):
    # GIVEN: A design
    # WHEN: It gets a layout
    design.update(themes.make_layout(name))

    # THEN: Both areas are on the screen, and the footer is below the main text
    (x, y, width, height), (left, top, footer_width, footer_height) = (themes.get_place(design, area)
                                                                       for area in (MAIN, FOOTER))
    assert x >= 0 and x + width <= 1920 and left + footer_width <= 1920
    assert y + height <= top and top + footer_height <= 1080


def test_look_of_another_theme(manager, design):
    # GIVEN: The design of a theme with another name and place
    plain = themes.to_design(manager.get_theme_data('Plain'))
    plain.update(themes.make_place(MAIN, 300, 200, 500, 400))

    # WHEN: It gets the look of the theme with an image
    plain.update(themes.get_look(design))

    # THEN: It has the font and background, but its own name and place
    assert plain['font_main_name'] == 'Georgia' and plain['background_type'] == 'image'
    assert plain['theme_name'] == 'Plain' and themes.get_place(plain, MAIN) == (300, 200, 500, 400)
    assert plain['font_main_override'] is True


def test_looks_can_be_saved(manager):
    # GIVEN: What a new theme can start from
    looks = themes.get_looks()
    assert len(looks) == 6

    # WHEN: Each is saved
    for number, (_name, design) in enumerate(looks):
        themes.save(dict(design, theme_name=f'Look {number}'))
    manager.load_themes()

    # THEN: OpenLP has all of them
    assert {f'Look {number}' for number in range(6)} <= set(manager.get_theme_names())


def test_used_files_has_each_file_once(manager, design):
    # GIVEN: A copy of the theme with an image
    themes.save(dict(design, theme_name='Copy'))
    manager.load_themes()

    # WHEN: The images of all themes are asked for
    files = themes.used_files(IMAGE)

    # THEN: The image is there once
    assert [file.name for file in files] == ['sunset.png']


def test_rename_tells_the_plugins(manager, design, state, monkeypatch):
    # GIVEN: A plugin that uses the theme, and another that does not
    class User:
        def __init__(self, theme):
            self.theme = theme

        def uses_theme(self, name):
            return self.theme == name

        def rename_theme(self, old, new):
            self.theme = new
    users = [User('Sunset'), User('Plain')]
    monkeypatch.setattr(State(), 'list_plugins', lambda: users)
    themes.save(dict(design, theme_name='Evening'))

    # WHEN: The old name is removed
    themes.finish_rename('Sunset', 'Evening', [])

    # THEN: The plugin uses the new name, and the old theme is gone
    assert [user.theme for user in users] == ['Evening', 'Plain']
    assert not (Registry().get('theme_manager').theme_path / 'Sunset').exists()
