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
Tests of what a stage shows, in OpenLP's web engine, with the preview's stand-in for OpenLP.
"""
import copy

import pytest
from web import js, show_hidden, until

from stagedesigner.lib.common.design import make_block, make_portrait
from stagedesigner.lib.layouts import blank, chords, lower_third, now_and_next, speaker, whole_song
from stagedesigner.lib.common.samples import BIBLE, BLANK, LONG_BIBLE, NOTHING, OTHER, SONG, get_state
from stagedesigner.lib.webview import PreviewView

VISIBLE = '''[].filter.call(document.querySelectorAll('.sd-block'), function (e) {
    return getComputedStyle(e).visibility !== 'hidden' }).map(function (e) { return e.innerText.trim() })'''


@pytest.fixture
def show(store, qtbot):
    """Returns a function that shows a design with a sample, and gives the preview."""
    views = []

    def show(design, sample=SONG, change=None):
        state = get_state(sample)
        if change:
            change(state)
        stage = store.create('Test', dict(design, fade=0))
        view = PreviewView()
        qtbot.addWidget(view)
        view.resize(960, 540)
        show_hidden(view)
        view.set_state(state)
        view.show_stage(stage.page)
        views.append(view)
        assert until(lambda: js(view.page, 'window.stageDesigner && stageDesigner.live.kind !== undefined && '
                                'document.readyState === "complete"'))
        assert until(lambda: js(view.page, 'stageDesigner.live.service.length || stageDesigner.live.item !== null || '
                                f'{"true" if sample == NOTHING else "false"}'))
        until(lambda: False, .3)
        return view
    yield show
    for view in views:
        view.close()


def with_blocks(*blocks, **other):
    design = blank()
    design['landscape']['blocks'] = list(blocks)
    return dict(design, **other)


def slide(**options):
    return make_block('slide', 'S', 0, 0, 1800, 400, options=options)


def text_of(view, index=0):
    return js(view.page, f"document.querySelectorAll('.sd-block')[{index}].innerText.trim()")


def test_now_and_next(show):
    # GIVEN: A stage with the current and the next slide
    view = show(now_and_next())

    # WHEN: Another slide goes live
    # THEN: It shows that slide
    assert js(view.page, VISIBLE) == [
        'Amazing Grace  \u00b7  V1', js(view.page, "document.querySelector('[data-type=clock]').innerText.trim()"),
        'Amazing grace! How sweet the sound\nThat saved a wretch like me', '',
        'I once was lost, but now am found\nWas blind, but now I see', 'Repeat the last line']
    state = get_state(SONG)
    state['item']['slides'][0]['selected'], state['item']['slides'][4]['selected'] = False, True
    view.set_state(state)
    assert until(lambda: 'dangers' in text_of(view, 2)), 'the page must follow OpenLP'
    assert text_of(view, 0).endswith('V3')


def test_the_page_fits_the_screen(show):
    # GIVEN: A screen with the shape of the layout
    view = show(now_and_next())

    # WHEN: The stage is shown
    box = js(view.page, "(function(){var r=document.querySelector('.sd-stage').getBoundingClientRect();"
             "return [r.left,r.top,r.width-innerWidth,r.height-innerHeight].map(Math.round)})()")

    # THEN: It fills the screen
    assert all(abs(value) <= 2 for value in box), box


def test_chords_are_above_their_words(show):
    # GIVEN: A song with chords
    view = show(chords())

    # WHEN: It is shown with them
    chord, word = js(view.page, """(function () {
        var parts = [].slice.call(document.querySelectorAll('.sd-part')), part = parts.filter(function (p) {
            return p.querySelector('.sd-chord').textContent === 'C' })[0];
        return [part.querySelector('.sd-chord').textContent, part.textContent] })()""")

    # THEN: Each chord is with its word, also in the middle of one
    assert (chord, word) == ('C', 'Csweet ')
    assert '[' not in text_of(view, 2)
    # 'A[G]mazing' is one word
    assert js(view.page, "document.querySelector('.sd-word').innerText.replace(/\\s/g, '')") == 'AGmazing'


def test_whole_song_marks_the_current_part(show):
    # GIVEN: A stage with the whole song
    view = show(whole_song())

    # WHEN: The song is live
    chunks = js(view.page, "[].map.call(document.querySelectorAll('.sd-chunk'), function (c) {"
                "return [c.style.color !== '', c.innerText.split('\\n')[0]] })")

    # THEN: The first part is marked, and each verse has its name once
    assert [chunk[0] for chunk in chunks] == [True, False, False, False, False]
    assert [chunk[1] for chunk in chunks][:3] == ['V1', 'I once was lost, but now am found', 'V2']


def test_lower_third(show):
    # GIVEN: A lower third
    view = show(lower_third(), SONG)

    # WHEN: A song, a Bible verse of two slides and a presentation go live
    # THEN: It shows the song, the whole verse with its reference, and then nothing
    assert js(view.page, VISIBLE) == ['Amazing grace! How sweet the sound\nThat saved a wretch like me']
    view.set_state(get_state(LONG_BIBLE))
    assert until(lambda: len(js(view.page, VISIBLE)) == 4)
    text, version, reference = js(view.page, VISIBLE)[1:]
    assert text.startswith('Yea, though') and text.endswith('comfort me.'), 'the whole verse, without its number'
    assert (version, reference.lower()) == ('King James Version', 'psalm 23:4')
    view.set_state(get_state(OTHER))
    assert until(lambda: js(view.page, VISIBLE) == [])


def test_what_fades_out_keeps_its_text(show):
    # GIVEN: A lower third with a song
    view = show(lower_third(), SONG)
    # (innerText is empty for what is hidden)
    song = "document.querySelector('.sd-block .sd-content').textContent"

    # WHEN: A Bible verse goes live, and the song again
    view.set_state(get_state(BIBLE))

    # THEN: The song does not get the text of the verse while it fades out
    assert until(lambda: len(js(view.page, VISIBLE)) == 4)
    assert js(view.page, song).startswith('Amazing grace!')
    view.set_state(get_state(SONG))
    assert until(lambda: len(js(view.page, VISIBLE)) == 1)


def test_hidden_screen(show):
    # GIVEN: A stage that hides with the screen, and one that does not
    view = show(lower_third(), BLANK)

    # WHEN: The screen is hidden
    # THEN: Only the first is hidden
    assert js(view.page, "getComputedStyle(document.querySelector('.sd-stage')).opacity") == '0'
    view = show(now_and_next(), BLANK)
    assert js(view.page, "getComputedStyle(document.querySelector('.sd-stage')).opacity") == '1'


@pytest.mark.parametrize('options, sample, expected', [
    ({'part': 'last'}, SONG, 'That saved a wretch like me'),
    ({'which': 'previous'}, SONG, ''),
    ({'which': 'next', 'part': 'first'}, SONG, 'I once was lost, but now am found'),
    ({'whole': True, 'pairs': True}, SONG, 'Amazing grace! How sweet the sound, That saved a wretch like me\n'
     'I once was lost, but now am found, Was blind, but now I see'),
    ({}, BIBLE, '23:1 The LORD is my shepherd; I shall not want.'),
    ({'number': False}, BIBLE, 'The LORD is my shepherd; I shall not want.'),
])
def test_slide_options(show, options, sample, expected):
    # GIVEN: A block with a slide
    # WHEN: It has other options
    # THEN: It shows the lines that were asked for
    assert text_of(show(with_blocks(slide(**options)), sample)) == expected


@pytest.mark.parametrize('text, number, rest', [
    ('(23:4) Yea', '4', 'Yea'), ('{4} Yea', '4', 'Yea'), ('4 Yea', '4', 'Yea'), ('23v4 Yea', '4', 'Yea'),
    ('Yea', '1', 'Yea'), ('23:4-5 x', '4', '-5 x')])
def test_verse_numbers(show, text, number, rest):
    # GIVEN: A Bible verse with its number in one of the ways of OpenLP
    def change(state):
        state['item']['slides'][0]['text'] = text
    data = make_block('text', 'T', 0, 500, 900, 100, runs=[{'data': 'verse'}])

    # WHEN: The number is taken off the text
    view = show(with_blocks(slide(number=False), data), BIBLE, change)

    # THEN: It is found, and the text is without it
    assert (text_of(view), text_of(view, 1)) == (rest, number)


def test_text_is_never_html(show):
    # GIVEN: An item with HTML in all of its texts
    evil = '<img src=x onerror="window.evil=1"><b>x</b>'

    def change(state):
        item = state['item']
        item.update(title=evil, notes=evil, footer=[evil])
        item['slides'][0].update(text=evil, chords='[<i>G]' + evil.replace('<', '&lt;'), tag=evil)
        state['control']['message'] = evil
        state['service'][0]['title'] = evil

    # WHEN: It is shown in every type of block
    view = show(with_blocks(
        slide(), slide(chords=True), make_block('song', 'S', 0, 0, 900, 900), make_block('order', 'O', 0, 0, 900, 90),
        make_block('service', 'V', 0, 0, 900, 900), make_block('message', 'M', 0, 0, 900, 90),
        make_block('text', 'T', 0, 0, 900, 90, runs=[{'data': 'title'}, {'data': 'notes'}, {'data': 'footer'}])),
        SONG, change)

    # THEN: It is text, and no code runs
    assert text_of(view) == evil
    assert js(view.page, "[document.querySelectorAll('.sd-stage img, .sd-stage b, .sd-stage i').length, "
              "window.evil || 0]") == [0, 0]


def test_text_shrinks_to_fit(show):
    # GIVEN: Text that is too large for its block
    small = make_block('slide', 'S', 0, 0, 600, 120, {'size': 200})
    big = copy.deepcopy(small)
    big.update(id='big', w=1900, h=1000)
    no_fit = copy.deepcopy(small)
    no_fit.update(id='nofit')
    no_fit['text']['fit'] = False
    view = show(with_blocks(small, big, no_fit))

    # WHEN: It is shown
    sizes = js(view.page, "stageDesigner.layout.blocks.map(function (b) {"
               "return stageDesigner.blocks[b.id].fontSize })")

    # THEN: It shrinks as far as is needed, but only when that is on
    assert sizes[0] < 60 and sizes[0] < sizes[1] < 200 and sizes[2] == 200
    height = js(view.page, "document.querySelector('.sd-content').offsetHeight")
    assert 60 < height <= 121


def test_styles(show):
    # GIVEN: A block with every kind of style
    block = make_block('text', 'T', 100, 100, 600, 200, {'color': '@accent', 'outline': 4, 'back_on': True}, {
        'fill_on': True, 'fill': '#ff0000', 'fill_opacity': 50, 'gradient': True, 'fill2': '#0000ff', 'angle': 90,
        'border': 5, 'border_color': '@accent', 'radius': 30, 'opacity': 40, 'shadow': 12, 'padding': 10},
        runs=[{'text': 'a', 'bold': True}, {'text': 'b', 'color': '#00ff00', 'italic': True}])
    view = show(with_blocks(block, colors=[{'id': 'accent', 'name': 'A', 'color': '#123456'}]))

    # WHEN: It is shown
    look = js(view.page, """(function () {
        var box = getComputedStyle(document.querySelector('.sd-box'));
        var inner = getComputedStyle(document.querySelector('.sd-inner'));
        var content = document.querySelector('.sd-content'), spans = content.querySelectorAll('.sd-back span');
        return {image: box.backgroundImage, border: box.borderTopWidth + box.borderTopColor,
            radius: box.borderTopLeftRadius, shadow: box.boxShadow !== 'none', opacity: inner.opacity,
            color: getComputedStyle(content).color, bold: getComputedStyle(spans[0]).fontWeight,
            outline: getComputedStyle(content).textShadow.split(', rgb').length > 8,
            second: [getComputedStyle(spans[1]).color, getComputedStyle(spans[1]).fontStyle],
            clip: document.querySelector('.sd-clip').style.width} })()""")

    # THEN: The browser has all of them
    assert look['image'].startswith('linear-gradient(90deg, rgba(255, 0, 0, 0.5)')
    assert (look['border'], look['radius'], look['opacity']) == ('5pxrgb(18, 52, 86)', '30px', '0.4')
    assert look['color'] == 'rgb(18, 52, 86)' and look['shadow'] and look['outline'] and look['bold'] == '700'
    assert look['clip'] == '570px'
    assert look['second'] == ['rgb(0, 255, 0)', 'italic']


def test_timer_and_message(show):
    # GIVEN: A timer after its end, and a message
    def change(state):
        state['control'].update(message='Two\nlines', timer={'mode': 'down', 'duration': 65, 'running': True,
                                                             'started': state['control']['now'] - 70500, 'elapsed': 0})
    view = show(speaker(), SONG, change)

    # WHEN: They are shown, and then taken away
    texts = js(view.page, VISIBLE)

    # THEN: The timer is negative and has its colour, and then both are hidden
    assert texts[1] in ('-0:05', '-0:06') and texts[2] == 'Next: Sermon' and texts[3] == 'Two\nlines'
    color = "document.querySelector('[data-type=timer] .sd-line span').style.color"
    assert js(view.page, color) == 'rgb(240, 149, 149)'
    view.set_state(dict(get_state(SONG), control={'message': '', 'timer': {'mode': 'down', 'duration': 0}}))
    assert until(lambda: len(js(view.page, VISIBLE)) == 2), 'without a timer and a message, both are hidden'


def test_nothing_live(show):
    # GIVEN: A lower third
    view = show(lower_third(), NOTHING)

    # WHEN: Nothing is live
    # THEN: It is empty
    assert js(view.page, VISIBLE) == []


def test_tall_screens_have_their_own_layout(show, store):
    # GIVEN: A stage with a layout for tall screens
    design = now_and_next()
    design['portrait'] = make_portrait(design['landscape'])

    # WHEN: The screen becomes tall
    view = show(design)

    # THEN: That layout is shown
    assert js(view.page, 'stageDesigner.layout.width') == 1920
    view.view.setGeometry(0, 0, 300, 533)
    assert until(lambda: js(view.page, 'stageDesigner.layout.width') == 1080)


def test_only_what_is_needed_is_asked(show):
    # GIVEN: Stages with and without the next slide
    needs = 'StageDesigner.needs(stageDesigner.design)'

    # WHEN: It is looked up what they need from OpenLP
    clock = make_block('clock', 'C', 0, 0, 100, 100)

    # THEN: Only the first needs all slides
    assert js(show(with_blocks(clock, slide())).page, needs) == {'all': False, 'service': False}
    assert js(show(with_blocks(slide(which='next'))).page, needs) == {'all': True, 'service': False}


def test_stage_made_by_hand(hand_made, qtbot):
    # GIVEN: A stage made by hand for Bible verses
    view = PreviewView()
    qtbot.addWidget(view)
    view.resize(960, 540)
    show_hidden(view)
    view.set_state(get_state(BIBLE))
    view.show_stage(hand_made.page)

    # WHEN: It is shown with a sample
    text = "document.getElementById('text') && document.getElementById('text').textContent"

    # THEN: It works as on a screen, also in the older web engine
    assert until(lambda: (js(view.page, text) or '').startswith('23:1'))
    # The older web engine does not know 'end'
    assert until(lambda: js(view.page, "document.getElementById('text').getBoundingClientRect().top > innerHeight / 2"))
    view.set_state(get_state(SONG))
    assert until(lambda: js(view.page, "document.getElementById('text').textContent === ''"))
    view.close()
