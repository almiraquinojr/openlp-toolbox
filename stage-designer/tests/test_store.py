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
Tests of designs, and of the stages in OpenLP's data folder.
"""
import json
import re
import zipfile

import pytest

from stagedesigner.lib.common import design as designs
from stagedesigner.lib.control import DOWN, UP, StageControl
from stagedesigner.lib.controldialog import as_time
from stagedesigner.lib.common.history import History
from stagedesigner.lib.layouts import get_layouts, lower_third, now_and_next
from stagedesigner.lib.store import CONTROL, Stage, StageError, add_image, to_slug

PNG = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8'
                    'cf50cf0000048101807b0b2ed30000000049454e44ae426082')


def with_image(store, tmp_path, name='Logo'):
    picture = tmp_path / 'My Logo!.PNG'
    picture.write_bytes(PNG)
    stage = store.create(name, now_and_next())
    design = stage.read_design()
    file_name = add_image(tmp_path, picture)
    design['landscape']['blocks'].append(designs.make_block('image', 'Logo', 0, 0, 9, 9, options={'file': file_name}))
    return store.save(stage.slug, design, images_from=tmp_path), file_name


def test_layouts_are_complete_designs(settings):
    # GIVEN: The layouts that a new stage starts from
    # WHEN: They are cleaned as a design from a file is
    # THEN: Nothing is changed
    for name, make in get_layouts():
        design = make()
        assert designs.clean_design(design) == design, name


def test_a_damaged_design_gets_usual_values():
    # GIVEN: A design with unknown, impossible and dangerous values
    # WHEN: It is cleaned
    design = designs.clean_design({
        'format': 1, 'name': 5, 'fade': 'x', 'colors': [{'id': 'a', 'color': 'red'}, {'id': 'a'}, 3],
        'landscape': {'blocks': [
            {'type': 'unknown'}, 7,
            {'type': 'text', 'x': 1e999, 'w': float('nan'), 'id': '"><script>', 'text': {'size': -4, 'color': 'url(x)',
             'bold': 1, 'align': ['left']}, 'runs': [{'data': 'password'}, {'text': 'a', 'color': '@a'}, None]},
            {'type': 'image', 'options': {'file': '../../secret.png', 'fit': 'cover'}}]}})
    text, image = design['landscape']['blocks']

    # THEN: Only what is possible is left, and the rest has its usual value
    assert design['name'] == '' and design['fade'] == 300 and design['portrait'] is None
    assert design['colors'] == [{'id': 'a', 'name': 'a', 'color': '#ffffff'}]
    assert re.fullmatch('[a-z0-9]+', text['id'])
    assert (text['x'], text['w'], text['text']['size'], text['text']['color']) == (4000, 400, 8, '#ffffff')
    assert text['text']['bold'] is False and text['text']['align'] == 'left'
    assert text['runs'] == [{'text': 'a', 'color': '@a'}]
    assert image['options'] == {'file': '', 'fit': 'cover'}


@pytest.mark.parametrize('content', [None, [], {}, {'format': 1}, {'format': 2, 'landscape': {}},
                                     {'format': '1', 'landscape': {}}])
def test_what_is_not_a_design_is_refused(content):
    # GIVEN: Something that is not a design, or of a later version
    # WHEN: It is cleaned
    # THEN: It is refused
    with pytest.raises(ValueError):
        designs.clean_design(content)


def test_blocks_with_the_same_id_get_another():
    # GIVEN: The same block twice
    block = designs.make_block('shape', 'One', 0, 0, 10, 10)

    # WHEN: The layout is cleaned
    layout = designs.clean_layout({'blocks': [block, dict(block)]}, 'landscape')

    # THEN: Each has an ID of its own
    assert len({block['id'] for block in layout['blocks']}) == 2


def test_portrait_keeps_the_places():
    # GIVEN: The layout for wide screens
    # WHEN: One for tall screens is made from it
    layout = designs.make_portrait(now_and_next()['landscape'])

    # THEN: All blocks are on the screen
    assert (layout['width'], layout['height']) == (1080, 1920)
    for block in layout['blocks']:
        assert 0 <= block['x'] and block['x'] + block['w'] <= 1081 and block['y'] + block['h'] <= 1921


@pytest.mark.parametrize('name, slug', [('Band monitor', 'band-monitor'), ('Pregação é às 10!', 'pregacao-e-as-10'),
                                        ('../..', ''), ('日本', ''), ('_x', 'x'), ('a' * 80, 'a' * 40)])
def test_the_address_of_a_name(name, slug):
    # GIVEN: A name of a stage
    # WHEN: It is made fit for an address
    # THEN: It only has small letters, digits and hyphens
    assert to_slug(name) == slug


def test_create_save_and_rename(store):
    # GIVEN: Two stages with the same name
    first, second = store.create('Band', now_and_next()), store.create('Band', now_and_next())

    # WHEN: One of them gets another name
    # THEN: Each has a folder of its own, which stays the same
    assert (first.slug, second.slug) == ('band', 'band-2')
    design = first.read_design()
    design['name'] = 'Musicians'
    renamed = store.save('band', design)
    assert (renamed.slug, renamed.name) == ('band', 'Musicians'), 'the address must stay the same'
    assert [stage.slug for stage in store.get_stages()] == ['band-2', 'band']
    assert not [path for path in store.folder.rglob('*') if path.name.startswith('.')], 'temporary files are left'


def test_a_name_cannot_get_out_of_the_page(store):
    # GIVEN: A name and a text with HTML and JavaScript
    name = '</script><script>alert(1)</script>{{design}}'
    design = now_and_next()
    design['landscape']['blocks'][0]['runs'] = [{'text': '</script><!--\u2028'}]

    # WHEN: The page is made
    page = store.create(name, design).page.read_text(encoding='utf-8')

    # THEN: They are only text in it
    assert page.count('<script') == 3 and 'alert(1)<' not in page and '<!--\\' not in page and '\u2028' not in page
    assert page.count('StageDesigner.run(') == 1


def test_own_code_is_kept(store):
    # GIVEN: A stage with the user's own CSS
    stage = store.create('Band', now_and_next())
    (stage.folder / 'custom.css').write_text('.x {}')

    # WHEN: It is saved, and copied
    store.save('band', stage.read_design())

    # THEN: The CSS is still there, also in the copy
    assert (stage.folder / 'custom.css').read_text() == '.x {}'
    copy = store.duplicate(stage, 'Other')
    assert (copy.folder / 'custom.css').read_text() == '.x {}'


def test_images_are_added_and_removed(store, tmp_path):
    # GIVEN: A stage with a picture
    stage, name = with_image(store, tmp_path)

    # WHEN: It is copied, and the picture is taken out of the design
    # THEN: The copy has the picture, and the stage no longer does
    assert name == 'my-logo.png' and (stage.folder / 'images' / name).read_bytes() == PNG
    copy = store.duplicate(stage, 'Copy')
    assert (copy.folder / 'images' / name).is_file()
    design = stage.read_design()
    design['landscape']['blocks'].pop()
    store.save(stage.slug, design)
    assert not (stage.folder / 'images' / name).exists()
    with pytest.raises(StageError):
        add_image(tmp_path, tmp_path / 'page.svg')


def test_hand_made_stages_are_left_alone(store, hand_made):
    # GIVEN: A stage made by hand
    before = {path: path.read_bytes() for path in hand_made.folder.iterdir()}

    # WHEN: Other stages are made and refreshed
    store.create('Band', now_and_next())
    store.refresh_pages()

    # THEN: It is listed, cannot be deleted, and its files are the same
    assert [(stage.slug, stage.is_designed) for stage in store.get_stages()] == [('band', True), ('by-hand', False)]
    assert hand_made.code_files() == ['stage.html', 'code.js', 'look.css']
    with pytest.raises(StageError):
        store.delete(hand_made)
    assert {path: path.read_bytes() for path in hand_made.folder.iterdir()} == before
    assert store.duplicate(hand_made, 'By hand').slug == 'by-hand-2'


def test_convert_to_code(store, tmp_path):
    # GIVEN: A stage with a picture and own CSS
    stage, name = with_image(store, tmp_path)
    (stage.folder / 'custom.css').write_text('.x {}')
    before = {path: path.read_bytes() for path in stage.folder.rglob('*') if path.is_file()}

    # WHEN: It is converted to code
    copy = store.convert(stage, 'Logo (code)')

    # THEN: There is a copy made by hand with a readable design, and the stage is the same
    assert (copy.slug, copy.is_designed) == ('logo-code', False)
    assert copy.code_files() == ['stage.html', 'custom.css', 'custom.js', 'design.js', 'stage.css', 'stage.js']
    page = copy.page.read_text(encoding='utf-8')
    assert 'StageDesigner.run(design, "logo-code")' in page and '"landscape"' not in page
    for file in ('stage.html', 'stage.css', 'stage.js'):
        text = (copy.folder / file).read_text(encoding='utf-8')
        assert 'This copy is yours' in text and 'replaced when' not in text
    script = (copy.folder / 'design.js').read_text(encoding='utf-8')
    design = json.loads(script[script.index('{'):script.rindex(';')])
    assert design == dict(stage.read_design())
    assert (copy.folder / 'images' / name).is_file() and (copy.folder / 'custom.css').read_text() == '.x {}'
    assert {path: path.read_bytes() for path in stage.folder.rglob('*') if path.is_file()} == before
    (copy.folder / 'stage.js').write_text('mine')
    store.refresh_pages()
    assert (copy.folder / 'stage.js').read_text() == 'mine'


def test_delete(store):
    # GIVEN: A stage
    stage = store.create('Band', now_and_next())

    # WHEN: It is deleted
    store.delete(stage)

    # THEN: It is gone
    assert store.get_stages() == []


def test_pages_are_refreshed_after_an_update(store):
    # GIVEN: A stage with the page of this version
    stage = store.create('Band', now_and_next())
    page = stage.page.stat().st_mtime_ns

    # WHEN: The pages are refreshed
    store.refresh_pages()

    # THEN: Only a page of another version is written
    assert stage.page.stat().st_mtime_ns == page, 'a page that is the same must not be written'
    (stage.folder / 'stage.js').write_text('old')
    store.refresh_pages()
    assert 'StageDesigner' in (stage.folder / 'stage.js').read_text(encoding='utf-8')


def test_a_damaged_stage_is_still_listed(store):
    # GIVEN: A stage with a damaged design
    stage = store.create('Band', now_and_next())

    # WHEN: The stages are listed
    (stage.folder / 'design.json').write_text('{')

    # THEN: It is there under the name of its folder, but cannot be read
    assert store.get_stages()[0].name == 'band'
    with pytest.raises(StageError):
        Stage(stage.folder).read_design()


def test_export_and_import(store, tmp_path):
    # GIVEN: A stage with a picture and own JavaScript
    stage, name = with_image(store, tmp_path)
    (stage.folder / 'custom.js').write_text('alert(1)')
    file = tmp_path / 'x.olpstage'

    # WHEN: It is exported, and imported without and with that code
    store.export(stage, file)

    # THEN: The picture is always there, and the code only when it was asked for
    assert store.has_code(file)
    plain, coded = store.import_file(file), store.import_file(file, with_code=True)
    assert (plain.slug, coded.slug) == ('logo-2', 'logo-3')
    assert plain.read_design()['landscape'] == stage.read_design()['landscape']
    assert (plain.folder / 'images' / name).read_bytes() == PNG
    assert (plain.folder / 'custom.js').read_text() == '' and (coded.folder / 'custom.js').read_text() == 'alert(1)'


def test_import_takes_nothing_else(store, tmp_path):
    # GIVEN: A file with more in it than a stage can have, and damaged files
    file = tmp_path / 'bad.olpstage'

    # WHEN: They are imported
    with zipfile.ZipFile(file, 'w') as archive:
        archive.writestr('design.json', json.dumps(dict(now_and_next(), name='Bad')))
        for name in ('../../evil.txt', 'stage.js', 'stage.html', 'images/../../evil.png'):
            archive.writestr(name, 'evil')

    # THEN: Only the design is taken, and the damaged ones are refused
    assert not store.has_code(file)
    stage = store.import_file(file)
    for path in (stage.folder / 'stage.js', stage.page):
        assert 'evil' not in path.read_text(encoding='utf-8')
    assert not list(tmp_path.parent.glob('evil*')) and not list(tmp_path.rglob('evil*'))
    for content in (b'no zip', b''):
        file.write_bytes(content)
        with pytest.raises(StageError):
            store.import_file(file)
    with zipfile.ZipFile(file, 'w') as archive:
        archive.writestr('design.json', '[' * 100000)
    with pytest.raises(StageError):
        store.import_file(file)
    assert [stage.slug for stage in store.get_stages()] == ['bad']


def test_undo_puts_changes_of_a_slider_together():
    # GIVEN: Changes of one setting shortly after another, and another change
    history = History({'x': 0})
    for value in (1, 2, 3):
        history.add({'x': value}, 'x')

    # WHEN: They are undone and redone
    history.add({'x': 3, 'y': 1})

    # THEN: Those of the one setting are a single step
    assert history.step(-1) == {'x': 3} and history.step(-1) == {'x': 0} and not history.can_undo()
    assert history.step(1) == {'x': 3}
    history.add({'x': 9})
    assert not history.can_redo()


def test_control(store, monkeypatch):
    # GIVEN: A message and a timer of a minute
    sent = []
    monkeypatch.setattr('stagedesigner.lib.control.websocket_send_message', sent.append)
    control = StageControl(store)
    now = [1000000]
    monkeypatch.setattr(control, 'now', lambda: now[0])

    # WHEN: Time passes, with a pause
    control.clear()

    # THEN: The timer says what is left, and all of it is saved and sent
    assert not (store.folder / CONTROL).exists(), 'nothing is written before it is used'
    control.set_message('  Hello ')
    control.set_timer(DOWN, 60)
    control.start()
    now[0] += 15000
    assert control.seconds() == 45
    control.pause()
    now[0] += 99000
    assert control.seconds() == 45
    control.start()
    now[0] += 50500
    assert control.seconds() == -5
    control.add_time(60)
    assert control.seconds() == 55
    saved = json.loads((store.folder / CONTROL / 'state.json').read_text())
    assert saved == sent[-1].value and saved['message'] == 'Hello' and saved['timer']['running']
    control.set_timer(UP, 99)
    control.start()
    now[0] += 3700000
    assert as_time(control.seconds()) == '1:01:40' and as_time(-9) == '-0:09'
    assert [stage.slug for stage in store.get_stages()] == []


def test_lower_third_is_for_a_stream(settings):
    # GIVEN: The layout for a stream
    design = lower_third()

    # WHEN: It is made
    # THEN: It is transparent, and hides with the screen
    assert design['background']['opacity'] == 0 and design['hide_when_blank']
