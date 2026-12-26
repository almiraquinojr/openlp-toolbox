/*
 * The canvas of the editor: OpenLP's own display page in a frame as large as the screen, made smaller to fit, with the
 * marks over it. The design itself is in the editor window, which is told what the user did.
 */
(function () {
    'use strict';
    var frame = document.getElementById('screen'), page = null, size = null, theme = null, slides = [], shown = '', back = 0;
    var AREAS = ['footer', 'main'], PLACE = {x: 'x', y: 'y', w: 'width', h: 'height'};
    var boxes = [], state = null, pictures = {};
    var marks = new Marks({
        size: function () { return size; },
        boxes: function () { return boxes; },
        layout: function (place) {
            frame.style.transform = 'translate(' + place.left + 'px,' + place.top + 'px) scale(' + place.scale + ')';
        },
        isFaint: function (id) { return !!blockOf(id) && page.ThemeBlocks.isFaint(id); },
        moved: function (box) {
            if (blockOf(box.id)) {
                placeBlock(box, false);
                return;
            }
            Object.keys(PLACE).forEach(function (name) { theme['font_' + box.id + '_' + PLACE[name]] = box[name]; });
            show();
        },
        ended: function (box) { if (blockOf(box.id)) { placeBlock(box, true); } },
        describe: function (box, isResized) {
            return isResized ? box.w + ' \u00d7 ' + box.h + ' px' : box.x + ', ' + box.y + ' px';
        },
        drawn: function (selected) { if (page && page.ThemeBlocks) { page.ThemeBlocks.choose(selected); } }
    });

    function blockOf(id) {
        return ((theme && theme.designer_blocks) || []).filter(function (block) { return block.id === id; })[0];
    }

    function placeBlock(box, isDone) {
        var block = blockOf(box.id);
        ['x', 'y', 'w', 'h'].forEach(function (name) { block[name] = box[name]; });
        page.ThemeBlocks.place(block, isDone);
    }

    function showBlocks() {
        page.ThemeBlocks.show({blocks: theme.designer_blocks || [], pictures: pictures, hide_footer: theme.designer_hide_footer,
            fade: theme.display_slide_transition ? 400 : 0, width: size.width, height: size.height}, state);
    }

    function section() { return page.document.querySelector('.slides > section'); }

    /** Give the page the theme. The background is only made again when it changed, as that flickers. */
    function show() {
        if (!page || !theme || !section()) { return; }
        var background = JSON.stringify(Object.keys(theme).filter(function (name) {
            return name.indexOf('background_') === 0;
        }).map(function (name) { return theme[name]; }));
        page.requestAction('setTheme', theme);
        if (background === shown) { page.Display.applyTheme(section(), true); } else {
            shown = background;
            page.requestAction('resetTheme');
        }
        showBlocks();
    }

    function showSlides() {
        if (!page || !theme || !slides.length) { return; }
        clearTimeout(back);
        page.requestAction('setTheme', theme);
        page.requestAction('setTextSlides', slides);
        page.Reveal.slide(0, 0);
        // The page does not know yet which slide it shows the first time
        [].forEach.call(page.document.querySelectorAll('.footer-item'), function (footer, index) {
            footer.classList.toggle('active', index === 0);
        });
        shown = '';
        show();
    }

    // ---- For the editor window ---------------------------------------------------------------------------------------

    window.canvas = {
        /** @param html The text of OpenLP's display.html, with what it needs to work here. */
        load: function (html, width, height) {
            size = {width: width, height: height};
            frame.width = width;
            frame.height = height;
            frame.onload = function () {
                page = frame.contentWindow;
                // As on the real screen, so that transitions work and a transparent theme is transparent
                page.requestAction('init', {isDisplay: true});
                page.ThemeBlocks.edit();
                showSlides();
            };
            frame.srcdoc = html;
            marks.update();
        },
        /** Given apart from the theme, as they are large and seldom change. */
        setPictures: function (value) { pictures = value; },
        setTheme: function (value) {
            if (marks.isDragging()) { return; }
            theme = value;
            var blocks = theme.designer_blocks || [];
            function boxOf(block) { return {id: block.id, x: block.x, y: block.y, w: block.w, h: block.h}; }
            boxes = AREAS.filter(function (area) {
                return area !== 'footer' || !theme.designer_hide_footer;
            }).map(function (area) {
                var box = {id: area};
                Object.keys(PLACE).forEach(function (name) {
                    box[name] = Math.round(theme['font_' + area + '_' + PLACE[name]]);
                });
                return box;
            });
            boxes = blocks.filter(function (block) { return block.behind; }).map(boxOf).concat(boxes, blocks.filter(
                function (block) { return !block.behind; }).map(boxOf));
            if (isEmpty()) { showSlides(); } else { show(); }
            marks.update();
        },
        /** @param live What the blocks show: the item, the status, the service and the control state. */
        setSlides: function (value, live) {
            slides = value;
            state = live;
            showSlides();
        },
        /** Go to the next slide and back, to see the transition. */
        play: function () {
            if (!page) { return; }
            clearTimeout(back);
            page.requestAction('goToSlide', slides[1].verse);
            back = setTimeout(function () { page.requestAction('goToSlide', slides[0].verse); }, 2200);
        },
        /** Whether the text fits, as OpenLP measures it, and how many lines do. Null when there is no text yet. */
        measure: function () {
            var text = page && page.document.querySelector('.slides > section > section.present');
            if (!text) { return null; }
            var line = parseFloat(page.getComputedStyle(text.querySelector('p') || text).lineHeight);
            return {fits: page.Display.doesContentFit(), lines: Math.floor(section().clientHeight / line)};
        },
        select: marks.select,
        setSnap: marks.setSnap,
        hideMarks: function () { document.body.className = 'plain'; },
        // For tests
        state: marks.state,
        page: function () { return page; }
    };
    function isEmpty() { return !page || !section(); }
    marks.connect();
})();
