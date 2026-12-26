/*
 * The blocks of a theme on OpenLP's display page, drawn by stage.js: some behind the text of the slide, others in front.
 * Runs on OpenLP's screens and previews, and on the canvas of the editor.
 */
(function () {
    'use strict';
    if (window.ThemeBlocks) { return; }
    var hosts = {}, stages = {}, state = null, pictures = {}, isEditing = false;

    function setUp() {
        if (hosts.front) { return; }
        var style = document.createElement('style'), footer = Display._footerContainer;
        // OpenLP's text is at 2, and its backgrounds are below that
        style.textContent = window.THEME_BLOCKS_STYLE + '.theme-blocks { position: absolute; left: 0; top: 0; width: 100%; ' +
            'height: 100%; overflow: hidden; pointer-events: none; transition: none; }' +
            '.theme-blocks.behind { z-index: 1; } .theme-blocks.front { z-index: 3; }' +
            'body.transition .theme-blocks { transition: opacity 800ms ease-in-out; }' +
            'body.disable-transitions .theme-blocks { transition: none; }' +
            '.sd-dim { opacity: .12; } .sd-dim.chosen { opacity: .8; }';
        document.head.appendChild(style);
        ['behind', 'front'].forEach(function (name) {
            hosts[name] = document.createElement('div');
            hosts[name].className = 'theme-blocks ' + name;
            footer.parentNode.appendChild(hosts[name]);
            stages[name] = new StageDesigner.Stage(hosts[name], {editing: isEditing});
        });
        // They come and go with the footer, as when only the background is shown
        new MutationObserver(followFooter).observe(footer, {attributes: true, attributeFilter: ['style']});
        Reveal.addEventListener('slidechanged', fill);
        setInterval(function () { stages.behind.tick(); stages.front.tick(); }, 1000);
    }

    function followFooter() {
        ['behind', 'front'].forEach(function (name) {
            var opacity = Display._footerContainer.style.opacity;
            if (hosts[name].style.opacity !== opacity) { hosts[name].style.opacity = opacity; }
        });
    }

    /** Show the data of the slide that is on the page. */
    function fill() {
        var index = Reveal.getIndices().v || 0, item = state && state.item;
        if (item && item.slides) {
            item.slides.forEach(function (slide, number) { slide.selected = number === index; });
        }
        ['behind', 'front'].forEach(function (name) {
            if (state) { stages[name].update(item, state.status, state.service, state.control); }
        });
    }

    window.ThemeBlocks = {
        /** Show blocks. settings: {blocks, pictures (by name), hide_footer, fade, width, height}; newState: what is live, if that changed. */
        show: function (settings, newState) {
            setUp();
            pictures = settings.pictures || pictures;
            state = newState || state;
            ['behind', 'front'].forEach(function (name) {
                stages[name].pictures = pictures;
                stages[name].setDesign({
                    colors: [], background: {color: '#000000', opacity: 0}, hide_when_blank: false, fade: settings.fade,
                    landscape: {width: settings.width, height: settings.height, blocks: settings.blocks.filter(function (block) {
                        return !!block.behind === (name === 'behind');
                    })}
                }, 'landscape');
                stages[name].resize(settings.width, settings.height);
            });
            Display._footerContainer.style.visibility = settings.hide_footer ? 'hidden' : '';
            followFooter();
            fill();
        },
        clear: function () {
            if (hosts.front) { window.ThemeBlocks.show({blocks: [], fade: 0, width: 1, height: 1}); }
        },
        edit: function () { isEditing = true; },
        /** The block was dragged. */
        place: function (block, isDone) {
            ['behind', 'front'].forEach(function (name) {
                var parts = stages[name].blocks[block.id];
                if (parts) {
                    parts.block = block;
                    stages[name].place(parts);
                    if (block.text && (isDone || block.text.fit)) { stages[name].fit(parts); }
                }
            });
        },
        choose: function (id) {
            ['behind', 'front'].forEach(function (name) {
                var blocks = stages[name] ? stages[name].blocks : {};
                Object.keys(blocks).forEach(function (key) { blocks[key].element.classList.toggle('chosen', key === id); });
            });
        },
        isFaint: function (id) {
            var parts = (stages.behind && stages.behind.blocks[id]) || (stages.front && stages.front.blocks[id]);
            return !!parts && parts.element.classList.contains('sd-dim');
        }
    };
})();
