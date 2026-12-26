/*
 * The canvas of the editor: the stage as stage.js draws it, with marks over it to select, move and resize its blocks.
 * The design itself is in the editor window, which is told what the user did.
 */
(function () {
    'use strict';
    var MARGIN = 24, SNAP = 6, GRID = 20, SMALLEST = 10;
    var HANDLES = [[0, 0], [.5, 0], [1, 0], [1, .5], [1, 1], [.5, 1], [0, 1], [0, .5]];
    var CURSORS = ['nwse', 'ns', 'nesw', 'ew', 'nwse', 'ns', 'nesw', 'ew'];
    var view = document.getElementById('view'), marks = document.getElementById('marks'), pattern = document.getElementById('pattern');
    var stage = new StageDesigner.Stage(view, {editing: true}), bridge = null;
    var selected = '', scale = 1, left = 0, top = 0, snap = true, drag = null, pointer = null, waiting = false, over = '';
    var badge = add('badge'), guideX = add('guide'), guideY = add('guide'), slow = 0, lastFit = 0;

    function add(name) {
        var element = document.createElement('div');
        element.className = name;
        marks.appendChild(element);
        return element;
    }

    function block(id) { return stage.blocks[id] && stage.blocks[id].block; }

    function layout() {
        if (!stage.layout) { return; }
        var width = innerWidth - 2 * MARGIN, height = innerHeight - 2 * MARGIN;
        stage.resize(width, height);
        scale = stage.scale;
        left = MARGIN + (width - stage.layout.width * scale) / 2;
        top = MARGIN + (height - stage.layout.height * scale) / 2;
        view.style.transform = 'translate(' + MARGIN + 'px,' + MARGIN + 'px)';
        view.style.overflow = 'visible';
        pattern.style.cssText = 'left:' + left + 'px;top:' + top + 'px;width:' + stage.layout.width * scale + 'px;height:' +
            stage.layout.height * scale + 'px';
        draw();
    }

    function setPlace(element, box) {
        element.style.left = left + box.x * scale + 'px';
        element.style.top = top + box.y * scale + 'px';
        element.style.width = Math.max(4, box.w * scale) + 'px';
        element.style.height = Math.max(4, box.h * scale) + 'px';
    }

    /** The marks of all blocks. */
    function draw() {
        var old = marks.querySelectorAll('.mark'), i, mark, list = stage.layout.blocks;
        for (i = 0; i < old.length; i++) { marks.removeChild(old[i]); }
        for (i = 0; i < list.length; i++) {
            mark = document.createElement('div');
            mark.className = 'mark' + (list[i].id === selected ? ' on' : list[i].id === over ? ' over' : '');
            setPlace(mark, list[i]);
            // What is not shown now can be seen well while it is edited
            stage.blocks[list[i].id].element.classList.toggle('chosen', list[i].id === selected);
            marks.insertBefore(mark, badge);
            if (list[i].id === selected) { drawHandles(mark); }
        }
    }

    function drawHandles(mark) {
        HANDLES.forEach(function (handle, index) {
            // On a small block they would cover all of it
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

    /** The front block at a place, but the selected one when it is there too, so it can be moved from under others. */
    function blockAt(x, y) {
        var list = stage.layout.blocks, i, box, found = '', faint = '';
        x = (x - left) / scale;
        y = (y - top) / scale;
        for (i = list.length - 1; i >= 0; i--) {
            box = list[i];
            // Thin lines are hard to hit
            if (x >= box.x - 4 && x <= box.x + box.w + 4 && y >= box.y - 4 && y <= box.y + box.h + 4) {
                if (box.id === selected) { return selected; }
                // What is not shown now, such as a message, does not get in the way of what is
                if (/ sd-dim/.test(stage.blocks[box.id].element.className)) { faint = faint || box.id; } else {
                    found = found || box.id;
                }
            }
        }
        return found || faint;
    }

    function select(id) {
        if (id === selected) { return; }
        selected = id;
        draw();
        if (bridge) { bridge.selected(id); }
    }

    // ---- Moving and resizing -----------------------------------------------------------------------------------------

    function edges(id) {
        var width = stage.layout.width, height = stage.layout.height, x = [0, width / 2, width], y = [0, height / 2, height];
        stage.layout.blocks.forEach(function (box) {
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
            id = blockAt(event.clientX, event.clientY);
            select(id);
            if (!id) { return; }
        }
        marks.setPointerCapture(event.pointerId);
        drag = {x: event.clientX, y: event.clientY, box: Object.assign({}, block(selected)), handle: handle || null,
            edges: edges(selected), moved: false};
    });

    marks.addEventListener('pointermove', function (event) {
        var id;
        if (!drag) {
            id = event.target.handle ? selected : blockAt(event.clientX, event.clientY);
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
        var parts = stage.blocks[selected], box = parts.block, start = drag.box, handle = drag.handle, foundX = null, foundY = null;
        var dx = (pointer.x - drag.x) / scale, dy = (pointer.y - drag.y) / scale, free = pointer.free || !snap, right, bottom, began;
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
        stage.place(parts);
        if (handle && parts.block.text) {
            // Finding the size for a long text takes time. Then do it less often, and at the end
            began = performance.now();
            if (slow < 6 || began - lastFit > 150) {
                stage.fit(parts);
                lastFit = performance.now();
                slow = lastFit - began;
            }
        }
        showGuides(foundX && foundX.at !== undefined ? foundX.at : null, foundY && foundY.at !== undefined ? foundY.at : null);
        moveMark(box, handle);
    }

    function edge(value, list, free) {
        var found = free ? null : nearest([value], list);
        return found ? {value: value + found.move, at: found.at} : {value: free ? value : toGrid(value)};
    }

    function moveMark(box, handle) {
        var mark = marks.querySelector('.mark.on'), width = stage.layout.width / 100, height = stage.layout.height / 100;
        if (mark) { setPlace(mark, box); }
        badge.style.display = 'block';
        badge.style.left = left + (box.x + box.w / 2) * scale + 'px';
        badge.style.top = Math.min(innerHeight - 24, top + (box.y + box.h) * scale + 8) + 'px';
        badge.textContent = handle ? (box.w / width).toFixed(1) + ' \u00d7 ' + (box.h / height).toFixed(1) + ' %' :
            (box.x / width).toFixed(1) + ', ' + (box.y / height).toFixed(1) + ' %';
    }

    function showGuides(x, y) {
        guideX.style.cssText = x === null ? '' : 'display:block;width:1px;left:' + (left + x * scale) + 'px;top:' + top + 'px;height:' +
            stage.layout.height * scale + 'px';
        guideY.style.cssText = y === null ? '' : 'display:block;height:1px;top:' + (top + y * scale) + 'px;left:' + left + 'px;width:' +
            stage.layout.width * scale + 'px';
    }

    function endDrag() {
        if (!drag) { return; }
        if (waiting) { apply(); }
        var box = block(selected), moved = drag.moved;
        drag = pointer = null;
        slow = 0;
        badge.style.display = 'none';
        showGuides(null, null);
        if (moved && box) {
            stage.fit(stage.blocks[selected]);
            if (bridge) { bridge.placed(selected, box.x, box.y, box.w, box.h); }
        }
    }
    marks.addEventListener('pointerup', endDrag);
    marks.addEventListener('pointercancel', endDrag);
    marks.addEventListener('dblclick', function () { if (selected && bridge) { bridge.edit(selected); } });

    document.addEventListener('keydown', function (event) {
        var step = event.shiftKey ? GRID : 2, moves = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]};
        var move = moves[event.key], box = selected && block(selected);
        if (!move || !box || drag || event.ctrlKey || event.metaKey) { return; }
        event.preventDefault();
        box.x += move[0] * step;
        box.y += move[1] * step;
        stage.place(stage.blocks[selected]);
        draw();
        bridge.placed(selected, box.x, box.y, box.w, box.h);
    });

    addEventListener('resize', layout);

    // ---- For the editor window ---------------------------------------------------------------------------------------

    window.canvas = {
        setDesign: function (design, shape, images) {
            if (drag) { return; }
            stage.images = images;
            stage.setDesign(design, shape);
            if (selected && !block(selected)) { selected = ''; }
            layout();
        },
        setState: function (state) { stage.update(state.item, state.status, state.service, state.control); },
        select: function (id) { selected = id; draw(); },
        setSnap: function (on) { snap = on; },
        // For tests
        state: function () {
            var parts = stage.blocks[selected];
            return {selected: selected, scale: scale, left: left, top: top, fontSize: parts ? parts.fontSize : 0,
                texts: Object.keys(stage.blocks).map(function (id) { return stage.blocks[id].content.innerText; })};
        }
    };
    marks.tabIndex = 0;
    setInterval(function () { stage.tick(); }, 1000);
    new QWebChannel(qt.webChannelTransport, function (channel) {
        bridge = channel.objects.bridge;
        bridge.loaded();
    });
})();
