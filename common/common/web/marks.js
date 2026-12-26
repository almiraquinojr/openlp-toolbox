/*
 * The marks over what is on the canvas of an editor, to select, move and resize it. Python puts this in the page.
 *
 *     var marks = new Marks({
 *         size: function () {},                   // {width, height} of the screen, or null when there is nothing yet
 *         boxes: function () {},                  // What can be selected, the front one last: {id, x, y, w, h}
 *         layout: function (place) {},            // Show the screen at {left, top, scale}, in {width, height}
 *         isFaint: function (id) {},              // Whether a box is not shown now, so that others are selected first
 *         moved: function (box, isResized) {},    // The box has another place, while it is dragged
 *         ended: function (box) {},               // The box was dropped
 *         describe: function (box, isResized) {}, // The text under a box that is dragged
 *         drawn: function (selected) {}           // The marks were drawn
 *     });
 *
 * What the user did goes to marks.bridge. window.STYLE is the text of marks.css and stage.css.
 */
function Marks(scene) {
    'use strict';
    var MARGIN = 24, SNAP = 6, GRID = 20, SMALLEST = 10;
    var HANDLES = [[0, 0], [.5, 0], [1, 0], [1, .5], [1, 1], [.5, 1], [0, 1], [0, .5]];
    var CURSORS = ['nwse', 'ns', 'nesw', 'ew', 'nwse', 'ns', 'nesw', 'ew'];
    var self = this, marks = document.createElement('div'), pattern = document.createElement('div');
    var style = document.createElement('style'), badge, guideX, guideY, size = null;
    var selected = '', scale = 1, left = 0, top = 0, snap = true, drag = null, pointer = null, waiting = false, over = '';
    style.textContent = window.STYLE;
    document.head.appendChild(style);
    marks.id = 'marks';
    marks.tabIndex = 0;
    pattern.id = 'pattern';
    document.body.insertBefore(pattern, document.body.firstChild);
    document.body.appendChild(marks);
    badge = add('badge');
    guideX = add('guide');
    guideY = add('guide');
    self.bridge = null;

    function add(name) {
        var element = document.createElement('div');
        element.className = name;
        marks.appendChild(element);
        return element;
    }

    function find(id) { return scene.boxes().filter(function (box) { return box.id === id; })[0]; }

    function tellPlace(box) { if (self.bridge) { self.bridge.placed(box.id, box.x, box.y, box.w, box.h); } }

    function layout() {
        size = scene.size();
        if (!size) { return; }
        var width = innerWidth - 2 * MARGIN, height = innerHeight - 2 * MARGIN;
        scale = Math.max(.01, Math.min(width / size.width, height / size.height));
        left = MARGIN + (width - size.width * scale) / 2;
        top = MARGIN + (height - size.height * scale) / 2;
        pattern.style.cssText = 'left:' + left + 'px;top:' + top + 'px;width:' + size.width * scale + 'px;height:' +
            size.height * scale + 'px';
        scene.layout({left: left, top: top, scale: scale, width: width, height: height, margin: MARGIN});
        draw();
    }

    function setPlace(element, box) {
        element.style.left = left + box.x * scale + 'px';
        element.style.top = top + box.y * scale + 'px';
        element.style.width = Math.max(4, box.w * scale) + 'px';
        element.style.height = Math.max(4, box.h * scale) + 'px';
    }

    /** The marks of all boxes. */
    function draw() {
        var old = marks.querySelectorAll('.mark'), i, mark, list = scene.boxes();
        for (i = 0; i < old.length; i++) { marks.removeChild(old[i]); }
        for (i = 0; i < list.length; i++) {
            mark = document.createElement('div');
            mark.className = 'mark' + (list[i].id === selected ? ' on' : list[i].id === over ? ' over' : '');
            setPlace(mark, list[i]);
            marks.insertBefore(mark, badge);
            if (list[i].id === selected) { drawHandles(mark); }
        }
        scene.drawn(selected);
    }

    function drawHandles(mark) {
        HANDLES.forEach(function (handle, index) {
            // On a small box they would cover all of it
            if ((handle[0] === .5 && mark.offsetWidth < 50) || (handle[1] === .5 && mark.offsetHeight < 50)) { return; }
            var element = document.createElement('div');
            element.className = 'handle';
            element.style.left = handle[0] * 100 + '%';
            element.style.top = handle[1] * 100 + '%';
            element.style.cursor = CURSORS[index] + '-resize';
            element.handle = handle;
            mark.appendChild(element);
        });
    }

    /** The front box at a place, but the selected one when it is there too, so it can be moved from under others. */
    function boxAt(x, y) {
        var list = scene.boxes(), i, box, found = '', faint = '';
        x = (x - left) / scale;
        y = (y - top) / scale;
        for (i = list.length - 1; i >= 0; i--) {
            box = list[i];
            // Thin lines are hard to hit
            if (x >= box.x - 4 && x <= box.x + box.w + 4 && y >= box.y - 4 && y <= box.y + box.h + 4) {
                if (box.id === selected) { return selected; }
                // What is not shown now, such as a message, does not get in the way of what is
                if (scene.isFaint(box.id)) { faint = faint || box.id; } else { found = found || box.id; }
            }
        }
        return found || faint;
    }

    function select(id) {
        if (id === selected) { return; }
        selected = id;
        draw();
        if (self.bridge) { self.bridge.selected(id); }
    }

    // ---- Moving and resizing -----------------------------------------------------------------------------------------

    function edges(id) {
        var width = size.width, height = size.height, x = [0, width / 2, width], y = [0, height / 2, height];
        scene.boxes().forEach(function (box) {
            if (box.id !== id) {
                x.push(box.x, box.x + box.w / 2, box.x + box.w);
                y.push(box.y, box.y + box.h / 2, box.y + box.h);
            }
        });
        return {x: x, y: y};
    }

    /** The nearest edge for one of the values: {move, at} */
    function nearest(values, list) {
        var best = null, distance = SNAP / scale;
        values.forEach(function (value) {
            list.forEach(function (edge) {
                if (Math.abs(edge - value) < distance) {
                    distance = Math.abs(edge - value);
                    best = {move: edge - value, at: edge};
                }
            });
        });
        return best;
    }

    function toGrid(value) { return Math.round(value / GRID) * GRID; }

    marks.addEventListener('pointerdown', function (event) {
        var handle = event.target.handle, id;
        marks.focus();
        if (event.button !== 0) { return; }
        if (!handle) {
            id = boxAt(event.clientX, event.clientY);
            select(id);
            if (!id) { return; }
        }
        marks.setPointerCapture(event.pointerId);
        drag = {x: event.clientX, y: event.clientY, box: Object.assign({}, find(selected)), handle: handle || null,
            edges: edges(selected), moved: false};
    });

    marks.addEventListener('pointermove', function (event) {
        var id;
        if (!drag) {
            id = event.target.handle ? selected : boxAt(event.clientX, event.clientY);
            if (id !== over) { over = id; draw(); }
            if (!event.target.handle) { marks.style.cursor = id ? 'move' : 'default'; }
            return;
        }
        pointer = {x: event.clientX, y: event.clientY, free: event.altKey, keep: event.shiftKey};
        if (!waiting) {
            waiting = true;
            requestAnimationFrame(apply);
        }
    });

    function apply() {
        waiting = false;
        if (!drag || !pointer) { return; }
        var box = find(selected), start = drag.box, handle = drag.handle, foundX = null, foundY = null;
        var dx = (pointer.x - drag.x) / scale, dy = (pointer.y - drag.y) / scale, free = pointer.free || !snap, right, bottom;
        if (!drag.moved && Math.abs(pointer.x - drag.x) < 3 && Math.abs(pointer.y - drag.y) < 3) { return; }
        drag.moved = true;
        if (!handle) {
            if (pointer.keep) { if (Math.abs(dx) > Math.abs(dy)) { dy = 0; } else { dx = 0; } }
            box.x = start.x + dx;
            box.y = start.y + dy;
            if (!free) {
                foundX = nearest([box.x, box.x + box.w / 2, box.x + box.w], drag.edges.x);
                foundY = nearest([box.y, box.y + box.h / 2, box.y + box.h], drag.edges.y);
                box.x = foundX ? box.x + foundX.move : dx ? toGrid(box.x) : box.x;
                box.y = foundY ? box.y + foundY.move : dy ? toGrid(box.y) : box.y;
            }
        } else {
            right = start.x + start.w;
            bottom = start.y + start.h;
            if (pointer.keep && handle[0] !== .5 && handle[1] !== .5) {
                dy = dx * start.h / start.w * (handle[0] === handle[1] ? 1 : -1);
            }
            box.x = start.x; box.y = start.y; box.w = start.w; box.h = start.h;
            if (handle[0] !== .5) {
                foundX = edge(handle[0] ? right + dx : start.x + dx, drag.edges.x, free);
                if (handle[0]) { box.w = Math.max(SMALLEST, foundX.value - start.x); } else {
                    box.x = Math.min(foundX.value, right - SMALLEST);
                    box.w = right - box.x;
                }
            }
            if (handle[1] !== .5) {
                foundY = edge(handle[1] ? bottom + dy : start.y + dy, drag.edges.y, free);
                if (handle[1]) { box.h = Math.max(2, foundY.value - start.y); } else {
                    box.y = Math.min(foundY.value, bottom - 2);
                    box.h = bottom - box.y;
                }
            }
        }
        box.x = Math.round(box.x); box.y = Math.round(box.y); box.w = Math.round(box.w); box.h = Math.round(box.h);
        scene.moved(box, !!handle);
        showGuides(foundX && foundX.at !== undefined ? foundX.at : null, foundY && foundY.at !== undefined ? foundY.at : null);
        moveMark(box, handle);
    }

    function edge(value, list, free) {
        var found = free ? null : nearest([value], list);
        return found ? {value: value + found.move, at: found.at} : {value: free ? value : toGrid(value)};
    }

    function moveMark(box, handle) {
        var mark = marks.querySelector('.mark.on');
        if (mark) { setPlace(mark, box); }
        badge.style.display = 'block';
        badge.style.left = left + (box.x + box.w / 2) * scale + 'px';
        badge.style.top = Math.min(innerHeight - 24, top + (box.y + box.h) * scale + 8) + 'px';
        badge.textContent = scene.describe(box, !!handle);
    }

    function showGuides(x, y) {
        guideX.style.cssText = x === null ? '' : 'display:block;width:1px;left:' + (left + x * scale) + 'px;top:' + top + 'px;height:' +
            size.height * scale + 'px';
        guideY.style.cssText = y === null ? '' : 'display:block;height:1px;top:' + (top + y * scale) + 'px;left:' + left + 'px;width:' +
            size.width * scale + 'px';
    }

    function endDrag() {
        if (!drag) { return; }
        if (waiting) { apply(); }
        var box = find(selected), moved = drag.moved;
        drag = pointer = null;
        badge.style.display = 'none';
        showGuides(null, null);
        if (moved && box) {
            scene.ended(box);
            tellPlace(box);
        }
    }
    marks.addEventListener('pointerup', endDrag);
    marks.addEventListener('pointercancel', endDrag);
    marks.addEventListener('dblclick', function () { if (selected && self.bridge) { self.bridge.edit(selected); } });

    document.addEventListener('keydown', function (event) {
        var step = event.shiftKey ? GRID : 2, moves = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
        var move = moves[event.key], box = selected && find(selected);
        if (!move || !box || drag || event.ctrlKey || event.metaKey) { return; }
        event.preventDefault();
        box.x += move[0] * step;
        box.y += move[1] * step;
        scene.moved(box, false);
        draw();
        tellPlace(box);
    });

    addEventListener('resize', layout);

    // ---- For the page ------------------------------------------------------------------------------------------------

    /** Call this when the boxes, or the size of the screen, were changed. */
    self.update = function () {
        if (selected && !find(selected)) { selected = ''; }
        layout();
    };
    self.isDragging = function () { return !!drag; };
    self.select = function (id) { selected = id; draw(); };
    self.setSnap = function (on) { snap = on; };
    /** Tell the editor window that the page is ready, and what the user does after that. */
    self.connect = function () {
        new QWebChannel(qt.webChannelTransport, function (channel) {
            self.bridge = channel.objects.bridge;
            self.bridge.loaded();
        });
    };
    // For tests
    self.state = function () { return {selected: selected, scale: scale, left: left, top: top}; };
}
