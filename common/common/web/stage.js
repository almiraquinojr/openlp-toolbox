/*
 * Draws a stage of Stage Designer: on the screens, in the previews and on the canvas of the editor.
 * Made by Stage Designer, and replaced when the stage is saved. Put your own code in custom.js.
 *
 * It is written for the browsers of older TVs: no modules, arrow functions, template strings, fetch or flexbox.
 * All text of songs and other items is added as text nodes, never as HTML.
 */
(function (root) {
    'use strict';

    var CONTROL_FOLDER = '../_stage-designer/';
    var MIN_FONT = 8;

    // ---- Tools ----------------------------------------------------------------------------------------------------

    function make(parent, className, tag) {
        var element = document.createElement(tag || 'div');
        if (className) { element.className = className; }
        if (parent) { parent.appendChild(element); }
        return element;
    }

    function empty(element) {
        while (element.firstChild) { element.removeChild(element.firstChild); }
    }

    function setClass(element, name, on) {
        var classes = (' ' + element.className + ' ').replace(' ' + name + ' ', ' ');
        classes = classes.replace(/^\s+|\s+$/g, '');
        element.className = on ? (classes ? classes + ' ' : '') + name : classes;
    }

    function prefixed(element, name, value) {
        element.style['-webkit-' + name] = value;
        element.style['Webkit' + name.charAt(0).toUpperCase() + name.slice(1)] = value;
        element.style[name] = value;
    }

    function rgba(color, percent) {
        var match = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(color || '');
        if (!match) { return 'rgba(0,0,0,0)'; }
        return 'rgba(' + parseInt(match[1], 16) + ',' + parseInt(match[2], 16) + ',' + parseInt(match[3], 16) + ',' +
            (percent === undefined ? 100 : percent) / 100 + ')';
    }

    function two(number) { return (number < 10 ? '0' : '') + number; }

    function lines(text) { return String(text === undefined || text === null ? '' : text).split(/\r?\n/); }

    function trim(text) { return String(text).replace(/^[\s\u00a0]+|[\s\u00a0]+$/g, ''); }

    // ---- What is live -----------------------------------------------------------------------------------------------

    // The number OpenLP puts before a verse, such as '23:1 ', '(23:1) ' or '[2] '
    var VERSE_NUMBER = /^\s*(?:[(\[{]\s*(?:(\d+)[:.,v])?(\d+)\s*[)\]}]|(\d+)[:.,v](\d+)|(\d+)(?=[\s\u00a0]))[\s\u00a0]*/;

    /** The live item with what the blocks ask for: made once for each change. */
    function Live(item, status, service, control) {
        this.item = item && item.slides ? item : null;
        this.status = status || {};
        this.service = service || [];
        this.control = control || {};
        this.slides = this.item ? this.item.slides : [];
        this.index = 0;
        for (var i = 0; i < this.slides.length; i++) {
            if (this.slides[i].selected) { this.index = i; }
        }
        this.kind = !this.item ? 'none' : this.item.name === 'songs' ? 'songs' : this.item.name === 'bibles' ? 'bibles' :
            'other';
    }

    Live.prototype.verseNumber = function (index) {
        var slide = this.slides[index], match;
        // The later slides of a long verse do not have its number
        while (slide && index > 0 && this.slides[index - 1].tag === slide.tag) { slide = this.slides[--index]; }
        match = slide && VERSE_NUMBER.exec(slide.text || '');
        return match ? match[2] || match[4] || match[5] : '';
    };

    /**
     * The lines of a slide.
     * options: chords, whole (all slides of the same verse), number (keep the number of a Bible verse),
     * part ('all', 'first' or 'last'), pairs (two lines on one)
     */
    Live.prototype.slideLines = function (index, options) {
        var from = index, to = index, texts = [], result, i, text, joined;
        if (!this.slides[index]) { return []; }
        if (options.whole) {
            while (from > 0 && this.slides[from - 1].tag === this.slides[index].tag) { from--; }
            while (to < this.slides.length - 1 && this.slides[to + 1].tag === this.slides[index].tag) { to++; }
        }
        for (i = from; i <= to; i++) {
            text = options.chords && this.slides[i].chords ? plain(this.slides[i].chords) : this.slides[i].text || '';
            if (this.kind === 'bibles' && options.number === false) { text = text.replace(VERSE_NUMBER, ''); }
            texts.push(text);
        }
        result = lines(texts.join(this.kind === 'bibles' ? ' ' : '\n'));
        while (result.length > 1 && !trim(result[result.length - 1])) { result.pop(); }
        if (options.part === 'first') { result = result.slice(0, 1); }
        if (options.part === 'last') { result = result.slice(-1); }
        if (options.pairs && result.length > 2) {
            joined = [];
            for (i = 0; i < result.length; i += 2) {
                text = trim(result[i]).replace(/,$/, '');
                joined.push(result[i + 1] ? text + ', ' + trim(result[i + 1]).replace(/,$/, '') : text);
            }
            result = joined;
        }
        return result;
    };

    /** Text with chords still has the HTML of the slide. */
    function plain(html) {
        return String(html).replace(/<br\s*\/?>/gi, '\n').replace(/<[^>]*>/g, '').replace(/&nbsp;/g, '\u00a0')
            .replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
    }

    Live.prototype.nextItem = function () {
        for (var i = 0; i < this.service.length; i++) {
            if (this.service[i].selected) { return this.service[i + 1] ? this.service[i + 1].title : ''; }
        }
        return '';
    };

    /** The value of a piece of data in a text. */
    Live.prototype.data = function (name, now, options) {
        var item = this.item, footer, at, number, bibles, slide = this.slides[this.index];
        switch (name) {
        case 'clock': return clockText(now, options || {}, this.status);
        case 'next_item': return this.nextItem();
        case 'message': return this.control.message || '';
        }
        if (!item) { return ''; }
        switch (name) {
        case 'title': return item.title || '';
        case 'verse':
            return this.kind === 'bibles' ? this.verseNumber(this.index) || String(slide ? slide.tag : '') :
                String(slide ? slide.tag : '');
        case 'reference':
            footer = trim(plain((item.footer || [])[0] || ''));
            if (this.kind !== 'bibles') { return item.title || ''; }
            number = this.verseNumber(this.index);
            at = footer.search(/[:.,v]\d[^:]*$/);
            return number && at > 0 ? footer.substring(0, at + 1) + number : footer;
        case 'version':
            bibles = item.data && item.data.bibles;
            return bibles && bibles[0] ? bibles[0].version || '' : '';
        case 'footer': return trim(plain((item.footer || []).join('\n')));
        // (What OpenLP keeps for the reports of songs: the title, the authors, the copyright and the number)
        case 'authors': return this.kind === 'songs' && item.audit && item.audit[1] ? [].concat(item.audit[1]).join(', ') : '';
        case 'copyright': return this.kind === 'songs' && item.audit ? trim(item.audit[2] || '') : '';
        case 'notes': return trim(plain(item.notes || ''));
        case 'slide_notes': return slide ? trim(slide.slide_notes || '') : '';
        case 'slide': return this.slideLines(this.index, {}).join('\n');
        case 'next_slide': return this.slideLines(this.index + 1, {}).join('\n');
        case 'next_line': return this.slideLines(this.index + 1, {part: 'first'}).join('\n');
        case 'position': return this.slides.length ? this.index + 1 + '/' + this.slides.length : '';
        }
        return '';
    };

    function clockText(now, options, status) {
        var date = new Date(now), hours = date.getHours(), format = options.clock || 'auto';
        var twelve = format === '12' || (format === 'auto' && status.twelve);
        var text = twelve ? String(hours % 12 || 12) : two(hours);
        return text + ':' + two(date.getMinutes()) + (options.seconds ? ':' + two(date.getSeconds()) : '');
    }

    /** The timer: {text, over (after its end), low (almost at its end)} */
    function timerValue(timer, now, warn) {
        timer = timer || {};
        var passed = (timer.elapsed || 0) + (timer.running ? now - timer.started : 0), left, seconds, text, over;
        if (timer.mode === 'up') {
            seconds = Math.max(0, Math.floor(passed / 1000));
        } else {
            left = Math.ceil(((timer.duration || 0) * 1000 - passed) / 1000);
            over = left < 0;
            seconds = Math.abs(left);
        }
        text = seconds >= 3600 ? Math.floor(seconds / 3600) + ':' + two(Math.floor(seconds / 60) % 60) :
            String(Math.floor(seconds / 60));
        return {
            text: (over ? '-' : '') + text + ':' + two(seconds % 60), over: !!over,
            low: timer.mode !== 'up' && !!timer.duration && (over || seconds <= (warn || 0))
        };
    }

    // ---- The stage -------------------------------------------------------------------------------------------------

    /**
     * options: editing (all blocks are shown, and nothing moves), images (where the pictures are)
     */
    function Stage(host, options) {
        this.host = host;
        this.options = options || {};
        this.images = this.options.images || '';
        this.element = make(host, 'sd-stage');
        this.blocks = {};
        this.live = new Live();
        this.offset = 0;
        this.design = null;
    }

    Stage.prototype.now = function () { return new Date().getTime() + this.offset; };

    Stage.prototype.color = function (value) {
        var colors = this.design.colors || [], i;
        if (value && value.charAt(0) === '@') {
            for (i = 0; i < colors.length; i++) {
                if ('@' + colors[i].id === value) { return colors[i].color; }
            }
            return '#ffffff';
        }
        return value;
    };

    /** The layout for the shape of the screen. shape: 'portrait' or 'landscape', else that of the window. */
    Stage.prototype.setDesign = function (design, shape) {
        this.design = design;
        this.shape = shape;
        this.pickLayout();
        this.build();
    };

    Stage.prototype.pickLayout = function () {
        var width = root.innerWidth, height = root.innerHeight;
        var portrait = this.shape ? this.shape === 'portrait' : height > width;
        this.layout = portrait && this.design.portrait ? this.design.portrait : this.design.landscape;
    };

    Stage.prototype.build = function () {
        var list = this.layout.blocks, kept = {}, i, block, parts;
        this.element.style.width = this.layout.width + 'px';
        this.element.style.height = this.layout.height + 'px';
        this.element.style.background = rgba(this.color(this.design.background.color), this.design.background.opacity);
        prefixed(this.element, 'transition', this.options.editing ? 'none' : 'opacity ' + this.design.fade + 'ms');
        for (i = 0; i < list.length; i++) {
            block = list[i];
            parts = this.blocks[block.id];
            if (!parts) {
                parts = {element: make(null, 'sd-block')};
                parts.element.id = 'block-' + block.id;
                parts.inner = make(parts.element, 'sd-inner');
                parts.box = make(parts.inner, 'sd-box');
                parts.clip = make(parts.inner, 'sd-clip');
                parts.content = make(parts.clip, 'sd-content');
            }
            parts.element.setAttribute('data-name', block.name || '');
            parts.element.setAttribute('data-type', block.type);
            parts.block = block;
            parts.drawn = null;
            kept[block.id] = parts;
            // (Adding it again puts it in front of those before it)
            this.element.appendChild(parts.element);
            this.place(parts);
            this.style(parts);
        }
        for (i in this.blocks) {
            if (!kept[i]) { this.element.removeChild(this.blocks[i].element); }
        }
        this.blocks = kept;
        this.fill();
    };

    /** Fit the stage in the window, in its middle. */
    Stage.prototype.resize = function (width, height) {
        var scale = Math.min(width / this.layout.width, height / this.layout.height);
        this.scale = scale;
        prefixed(this.element, 'transform', 'translate(' + (width - this.layout.width * scale) / 2 + 'px,' +
            (height - this.layout.height * scale) / 2 + 'px) scale(' + scale + ')');
    };

    Stage.prototype.place = function (parts) {
        var block = parts.block, style = parts.element.style, space = (block.style.padding || 0) + (block.style.border || 0);
        style.left = block.x + 'px';
        style.top = block.y + 'px';
        style.width = block.w + 'px';
        style.height = block.h + 'px';
        parts.width = Math.max(1, block.w - 2 * space);
        parts.height = Math.max(1, block.h - 2 * space);
        parts.clip.style.left = parts.clip.style.top = space + 'px';
        parts.clip.style.width = parts.width + 'px';
        parts.clip.style.height = parts.height + 'px';
    };

    Stage.prototype.style = function (parts) {
        var block = parts.block, look = block.style, box = parts.box.style, text = block.text, content = parts.content.style;
        var shadows = [], i, color, width, angle;
        prefixed(parts.element, 'transition', this.options.editing ? 'none' :
            'opacity ' + this.design.fade + 'ms, visibility ' + this.design.fade + 'ms');
        parts.inner.style.opacity = look.opacity / 100;
        box.background = 'none';
        if (look.fill_on) {
            color = rgba(this.color(look.fill), look.fill_opacity);
            box.background = color;
            if (look.gradient) {
                box.background = 'linear-gradient(' + look.angle + 'deg, ' + color + ', ' +
                    rgba(this.color(look.fill2), look.fill2_opacity) + ')';
            }
        }
        box.border = look.border ? look.border + 'px solid ' + this.color(look.border_color) : 'none';
        box.borderRadius = parts.clip.style.borderRadius = '';
        if (look.shape === 'ellipse') { box.borderRadius = '50%'; } else if (look.radius) { box.borderRadius = look.radius + 'px'; }
        if (block.type === 'image') { parts.clip.style.borderRadius = box.borderRadius; }
        box.boxShadow = look.shadow ? '0 ' + Math.round(look.shadow / 3) + 'px ' + look.shadow + 'px rgba(0,0,0,.6)' : 'none';
        if (!text) { return; }
        content.fontFamily = "'" + String(text.font).replace(/['"\\;{}<>]/g, '') + "', 'Segoe UI', Roboto, Arial, sans-serif";
        content.fontWeight = text.bold ? 'bold' : 'normal';
        content.fontStyle = text.italic ? 'italic' : 'normal';
        content.color = this.color(text.color);
        content.textAlign = text.align;
        content.lineHeight = text.line_height / 100;
        setClass(parts.content, 'sd-caps', text.caps);
        // (text-stroke would also cover the inside of the letters)
        if (text.outline) {
            color = this.color(text.outline_color);
            for (i = 0; i < 16; i++) {
                angle = i * Math.PI / 8;
                shadows.push((Math.cos(angle) * text.outline).toFixed(1) + 'px ' + (Math.sin(angle) * text.outline).toFixed(1) +
                    'px 0 ' + color);
            }
        }
        if (text.shadow) {
            width = Math.round(text.shadow / 3);
            shadows.push(width + 'px ' + width + 'px ' + text.shadow + 'px rgba(0,0,0,.85)');
        }
        content.textShadow = shadows.length ? shadows.join(', ') : 'none';
    };

    // ---- What the blocks show ----------------------------------------------------------------------------------------

    /** Show other data. All of it is optional. */
    Stage.prototype.update = function (item, status, service, control) {
        this.live = new Live(item, status, service, control);
        this.fill();
    };

    Stage.prototype.fill = function () {
        var i, hidden = this.live.status.blank || this.live.status.theme || this.live.status.display;
        if (!this.design) { return; }
        setClass(this.element, 'sd-hidden', !this.options.editing && this.design.hide_when_blank && hidden);
        for (i in this.blocks) { this.fillBlock(this.blocks[i]); }
    };

    /** Only the blocks with a time in it. */
    Stage.prototype.tick = function () {
        for (var i in this.blocks) {
            if (this.blocks[i].timed) { this.fillBlock(this.blocks[i]); }
        }
    };

    Stage.prototype.isShown = function (block) {
        var show = block.show, all = show.songs && show.bibles && show.other;
        return all || !!show[this.live.kind];
    };

    Stage.prototype.fillBlock = function (parts) {
        var block = parts.block, content = this.contentOf(parts), key = JSON.stringify(content), first = parts.drawn === null;
        var on = this.isShown(block) && !(block.hide_empty && content.empty);
        if (this.options.editing) {
            setClass(parts.element, 'sd-dim', !on);
        } else {
            setClass(parts.element, 'sd-off', !on);
            // What fades out keeps its text until it is gone, instead of showing that of the next item for a moment
            if (!on && !first) { return; }
        }
        if (parts.drawn === key) { return; }
        parts.drawn = key;
        this.draw(parts, content);
        if (!first && !parts.timed && this.design.fade && !this.options.editing) {
            prefixed(parts.content, 'animation', 'none');
            // (Reading a size makes the browser start the animation again)
            void parts.content.offsetHeight;
            prefixed(parts.content, 'animation', 'sd-in ' + this.design.fade + 'ms');
        }
    };

    function textLine(text) { return [{text: text}]; }

    /**
     * {kind, empty, lines}: for 'lines', each line is a list of runs {text, bold, italic, color}.
     */
    Stage.prototype.contentOf = function (parts) {
        var block = parts.block, live = this.live, options = block.options || {}, result = {kind: 'lines', lines: []}, now = this.now();
        var i, value, slide, seen, tag, entry, step, current, timer;
        parts.timed = false;
        switch (block.type) {
        case 'text':
            result = this.richText(block, parts, now);
            break;
        case 'slide':
            step = options.which === 'next' ? 1 : options.which === 'previous' ? -1 : 0;
            slide = live.slides[live.index + step];
            if (slide && slide.img && !(live.kind === 'songs' || live.kind === 'bibles')) {
                return {kind: 'picture', source: slide.img, fit: 'contain', empty: false};
            }
            value = live.slideLines(live.index + step, options);
            result.kind = options.chords ? 'chords' : 'lines';
            for (i = 0; i < value.length; i++) { result.lines.push(options.chords ? value[i] : textLine(value[i])); }
            result.empty = !trim(value.join(''));
            result.chord_color = this.color(options.chord_color);
            break;
        case 'song':
            result = {kind: 'song', chunks: [], chords: !!options.chords, chord_color: this.color(options.chord_color),
                current_color: this.color(options.current_color), tag_color: this.color(options.tag_color)};
            seen = {};
            slide = live.slides[live.index];
            for (i = 0; i < live.slides.length; i++) {
                entry = live.slides[i];
                current = entry === slide || (!options.repeats && slide && entry.tag === slide.tag && entry.text === slide.text);
                if (!options.repeats) {
                    if (seen[entry.tag + '\n' + entry.text]) { continue; }
                    seen[entry.tag + '\n' + entry.text] = true;
                }
                result.chunks.push({tag: entry.tag !== tag ? String(entry.tag) : '', current: !!current,
                    lines: live.slideLines(i, {chords: options.chords})});
                tag = entry.tag;
            }
            result.empty = !result.chunks.length;
            break;
        case 'order':
            result = {kind: 'items', separator: '   ', items: [], current_color: this.color(options.current_color)};
            for (i = 0; i < live.slides.length; i++) {
                if (i && live.slides[i].tag === live.slides[i - 1].tag) {
                    if (i === live.index) { result.items[result.items.length - 1].current = true; }
                    continue;
                }
                value = live.kind === 'bibles' ? live.verseNumber(i) || live.slides[i].tag : live.slides[i].tag;
                result.items.push({text: String(value), current: i === live.index});
            }
            result.empty = !result.items.length;
            break;
        case 'service':
            result = {kind: 'items', separator: '\n', items: [], current_color: this.color(options.current_color)};
            for (i = 0; i < live.service.length; i++) {
                result.items.push({text: live.service[i].title, current: !!live.service[i].selected});
            }
            result.empty = !result.items.length;
            break;
        case 'clock':
            parts.timed = true;
            result.lines = [textLine(clockText(now, options, live.status))];
            break;
        case 'timer':
            parts.timed = true;
            timer = timerValue(live.control.timer, now, options.warn);
            result.lines = [[{text: timer.text, color: timer.low ? this.color(options.warn_color) : ''}]];
            result.empty = !(live.control.timer && (live.control.timer.duration || live.control.timer.mode === 'up'));
            break;
        case 'message':
            value = live.control.message || (this.options.editing ? options.sample : '');
            for (i = 0; value && i < lines(value).length; i++) { result.lines.push(textLine(lines(value)[i])); }
            result.empty = !live.control.message;
            result.flash = !!options.flash && !this.options.editing;
            break;
        case 'image':
            // (Those of a theme are given with it)
            value = this.pictures ? this.pictures[options.file] || '' :
                options.file ? this.images + encodeURIComponent(options.file) : '';
            return {kind: 'picture', source: value,
                fit: options.fit, empty: !value};
        case 'shape':
            return {kind: 'none', empty: false};
        }
        return result;
    };

    Stage.prototype.richText = function (block, parts, now) {
        var runs = block.runs || [], result = {kind: 'lines', lines: [[]], empty: true}, i, j, run, value, pieces, data = 0;
        for (i = 0; i < runs.length; i++) {
            run = runs[i];
            if (run.data) {
                data++;
                if (run.data === 'clock') { parts.timed = true; }
                value = this.live.data(run.data, now, block.options);
                if (trim(value)) { result.empty = false; }
            } else {
                value = run.text;
            }
            pieces = lines(value);
            for (j = 0; j < pieces.length; j++) {
                if (j) { result.lines.push([]); }
                result.lines[result.lines.length - 1].push({text: pieces[j], bold: !!run.bold, italic: !!run.italic,
                    color: run.color ? this.color(run.color) : ''});
            }
        }
        // A text without data is never empty, unless there is no text
        if (!data) { result.empty = !runs.length; }
        return result;
    };

    // ---- Drawing -----------------------------------------------------------------------------------------------------

    function drawRun(parent, run) {
        var span = make(parent, '', 'span');
        if (run.bold) { span.style.fontWeight = 'bold'; }
        if (run.italic) { span.style.fontStyle = 'italic'; }
        if (run.color) { span.style.color = run.color; }
        span.appendChild(document.createTextNode(run.text));
    }

    /** A line such as '[G]Amazing [C]grace', with each chord above its place. Words are not split. */
    function drawChords(parent, line, color) {
        var match, expression = /\[([^\]]*)\]|([^\[]+|\[)/g, chord = '', parts = [], words, i, word = null, part, element, any = false;
        while ((match = expression.exec(line))) {
            if (match[1] !== undefined) {
                if (chord) { parts.push([chord, '']); }
                chord = match[1];
                any = true;
            } else {
                words = match[2].match(/\S+\s*|\s+/g) || [];
                for (i = 0; i < words.length; i++) {
                    parts.push([chord, words[i]]);
                    chord = '';
                }
            }
        }
        if (chord) { parts.push([chord, '']); }
        for (i = 0; i < parts.length; i++) {
            if (!word) { word = make(parent, 'sd-word', 'span'); }
            part = make(word, 'sd-part', 'span');
            if (any) {
                element = make(part, 'sd-chord', 'span');
                element.style.color = color;
                element.appendChild(document.createTextNode(parts[i][0] || '\u00a0'));
            }
            part.appendChild(document.createTextNode(parts[i][1] || '\u00a0'));
            if (/\s$/.test(parts[i][1]) || !parts[i][1]) { word = null; }
        }
    }

    Stage.prototype.draw = function (parts, content) {
        var element = parts.content, text = parts.block.text, i, j, line, back, chunk, span;
        empty(element);
        parts.current = null;
        setClass(element, 'sd-flash', !!content.flash);
        element.style.height = content.kind === 'picture' ? '100%' : '';
        if (content.kind === 'picture') {
            element.style.top = '0';
            if (content.source) {
                span = make(element, 'sd-picture', 'img');
                span.alt = '';
                span.style.objectFit = content.fit || 'contain';
                span.src = content.source;
            }
            return;
        }
        if (content.kind === 'lines') {
            for (i = 0; i < content.lines.length; i++) {
                line = make(element, 'sd-line');
                back = line;
                if (text && text.back_on && content.lines[i].length && lineText(content.lines[i])) {
                    back = make(line, 'sd-back', 'span');
                    back.style.background = rgba(this.color(text.back), text.back_opacity);
                }
                for (j = 0; j < content.lines[i].length; j++) { drawRun(back, content.lines[i][j]); }
            }
        } else if (content.kind === 'chords') {
            for (i = 0; i < content.lines.length; i++) { drawChords(make(element, 'sd-line'), content.lines[i], content.chord_color); }
        } else if (content.kind === 'song') {
            for (i = 0; i < content.chunks.length; i++) {
                chunk = make(element, 'sd-chunk');
                if (content.chunks[i].current) {
                    chunk.style.color = content.current_color;
                    parts.current = parts.current || chunk;
                }
                if (content.chunks[i].tag) {
                    line = make(chunk, 'sd-tag');
                    line.style.color = content.tag_color;
                    line.appendChild(document.createTextNode(content.chunks[i].tag));
                }
                for (j = 0; j < content.chunks[i].lines.length; j++) {
                    line = make(chunk, 'sd-line');
                    if (content.chords) { drawChords(line, content.chunks[i].lines[j], content.chord_color); } else {
                        line.appendChild(document.createTextNode(content.chunks[i].lines[j]));
                    }
                }
            }
        } else if (content.kind === 'items') {
            for (i = 0; i < content.items.length; i++) {
                if (i) { element.appendChild(content.separator === '\n' ? document.createElement('br') : document.createTextNode(content.separator)); }
                span = make(element, 'sd-item', 'span');
                span.appendChild(document.createTextNode(content.items[i].text));
                if (content.items[i].current) {
                    span.style.color = content.current_color;
                    span.style.fontWeight = 'bold';
                    parts.current = parts.current || span;
                }
            }
        }
        this.fit(parts);
    };

    function lineText(runs) {
        for (var i = 0; i < runs.length; i++) { if (trim(runs[i].text)) { return true; } }
        return false;
    }

    /** Make the text as large as it may be and as fits, and put it at its height. */
    Stage.prototype.fit = function (parts) {
        var text = parts.block.text, element = parts.content, low, high, middle, height, top, at;
        if (!text) { return; }
        function fits(size) {
            element.style.fontSize = size + 'px';
            return element.offsetHeight <= parts.height + 1 && element.scrollWidth <= parts.width + 1;
        }
        high = text.size;
        if (!fits(high) && text.fit) {
            low = MIN_FONT;
            while (high - low > 1) {
                middle = Math.floor((low + high) / 2);
                if (fits(middle)) { low = middle; } else { high = middle; }
            }
            fits(low);
            high = low;
        }
        parts.fontSize = high;
        height = element.offsetHeight;
        top = text.valign === 'top' ? 0 : text.valign === 'bottom' ? parts.height - height : (parts.height - height) / 2;
        // What does not fit starts at the top, or has its current part in the middle
        if (height > parts.height) {
            top = 0;
            if (parts.current) {
                at = parts.current.offsetTop + parts.current.offsetHeight / 2;
                top = -Math.max(0, Math.min(height - parts.height, at - parts.height / 2));
            }
        }
        element.style.top = Math.round(top) + 'px';
    };

    Stage.prototype.refit = function () {
        for (var i in this.blocks) { if (this.blocks[i].block.type !== 'image') { this.fit(this.blocks[i]); } }
    };

    // ---- The connection to OpenLP --------------------------------------------------------------------------------------

    function getJSON(url, done) {
        var request = new XMLHttpRequest();
        request.open('GET', url + (url.indexOf('?') < 0 ? '?' : '&') + '_=' + new Date().getTime());
        request.onreadystatechange = function () {
            var data = null;
            if (request.readyState !== 4) { return; }
            if (request.status === 200) {
                try { data = JSON.parse(request.responseText); } catch (error) { data = null; }
            }
            done(data, request.getResponseHeader('Date'));
        };
        request.send();
    }

    /** OpenLP sends its messages as bytes. */
    function readMessage(data, done) {
        var reader;
        function parse(text) {
            var value;
            try { value = JSON.parse(text); } catch (error) { return; }
            done(value);
        }
        if (typeof data === 'string') { parse(data); return; }
        reader = new FileReader();
        reader.onload = function () { parse(reader.result); };
        reader.readAsText(data);
    }

    function needs(design) {
        var found = {all: false, service: false}, layouts = [design.landscape, design.portrait], i, j, k, block, runs;
        for (i = 0; i < layouts.length; i++) {
            for (j = 0; layouts[i] && j < layouts[i].blocks.length; j++) {
                block = layouts[i].blocks[j];
                runs = block.runs || [];
                if (block.type === 'song' || block.type === 'order' || (block.type === 'slide' &&
                        (block.options.which !== 'current' || block.options.whole))) { found.all = true; }
                if (block.type === 'service') { found.service = true; }
                for (k = 0; k < runs.length; k++) {
                    if (/^(next_slide|next_line|position|verse|reference)$/.test(runs[k].data)) { found.all = true; }
                    if (runs[k].data === 'next_item') { found.service = true; }
                }
            }
        }
        return found;
    }

    /** Follow OpenLP, and connect again when it was closed. */
    function follow(stage, design, name) {
        var need = needs(design), item = null, status = {}, service = [], control = {}, asked = 0, port, lost = false;

        function show() { stage.update(item, status, service, control); }

        function load() {
            var number = ++asked, waiting = 1 + (need.service ? 1 : 0), newItem = null, newService = service;
            function ready() {
                // An answer that comes after that of a later slide is too late
                if (--waiting || number !== asked) { return; }
                item = newItem;
                service = newService;
                show();
            }
            getJSON('/api/v2/controller/' + (need.all ? 'live-items' : 'live-item'), function (data) {
                newItem = data;
                if (data && data.slides && data.slides.length === 1) { data.slides[0].selected = true; }
                ready();
            });
            if (need.service) {
                getJSON('/api/v2/service/items', function (data) { newService = data || []; ready(); });
            }
        }

        function setTime(now, coarse) {
            var offset = now - new Date().getTime();
            // The date of an answer is in whole seconds
            if (!coarse || Math.abs(offset) > 2000) { stage.offset = offset; }
        }

        function loadControl() {
            getJSON(CONTROL_FOLDER + 'state.json', function (data, date) {
                if (date && !isNaN(Date.parse(date))) { setTime(Date.parse(date) + 500, true); }
                control = data || {};
                show();
            });
        }

        function connect(path, onOpen, onMessage) {
            var socket;
            function again() { lost = true; setTimeout(function () { connect(path, onOpen, onMessage); }, 2000); }
            try { socket = new WebSocket('ws://' + location.hostname + ':' + port + path); } catch (error) { again(); return; }
            socket.onopen = onOpen;
            socket.onmessage = function (event) { readMessage(event.data, onMessage); };
            socket.onclose = again;
        }

        function start() {
            getJSON('/api/v2/core/system', function (data) {
                if (!data) { setTimeout(start, 2000); return; }
                port = data.websocket_port || 4317;
                connect('', function () {
                    // The stage can have been changed in the meantime
                    if (lost) { location.reload(); }
                }, function (message) {
                    if (!message.results) { return; }
                    status = message.results;
                    show();
                    load();
                });
                connect('/messages', loadControl, function (message) {
                    if (message.plugin !== 'stage_designer') { return; }
                    if (message.key === 'saved' && message.value === name) { location.reload(); }
                    if (message.key === 'control') {
                        setTime(message.value.now, false);
                        control = message.value;
                        show();
                    }
                });
            });
        }

        start();
    }

    /** Show a design on this page. */
    function run(design, name) {
        var stage = new Stage(document.body, {images: 'images/'});
        root.stageDesigner = stage;
        function fitWindow() {
            var layout = stage.layout;
            stage.pickLayout();
            if (stage.layout !== layout) { stage.build(); }
            stage.resize(root.innerWidth, root.innerHeight);
        }
        stage.setDesign(design);
        document.body.style.background = stage.element.style.background;
        stage.element.style.background = 'none';
        fitWindow();
        root.addEventListener('resize', fitWindow);
        root.addEventListener('load', function () { stage.refit(); });
        setInterval(function () { stage.tick(); }, 200);
        follow(stage, design, name);
        return stage;
    }

    root.StageDesigner = {Stage: Stage, Live: Live, run: run, rgba: rgba, timerValue: timerValue, needs: needs};
})(window);
