/*
 * The canvas of the editor: the stage as stage.js draws it, with marks over it to select, move and resize its blocks.
 * The design itself is in the editor window, which is told what the user did.
 */
(function () {
    'use strict';
    var view = document.getElementById('view'), stage = new StageDesigner.Stage(view, {editing: true}), slow = 0, lastFit = 0;
    var marks = new Marks({
        size: function () { return stage.layout; },
        boxes: function () { return stage.layout ? stage.layout.blocks : []; },
        layout: function (place) {
            stage.resize(place.width, place.height);
            view.style.transform = 'translate(' + place.margin + 'px,' + place.margin + 'px)';
            view.style.overflow = 'visible';
        },
        isFaint: function (id) { return / sd-dim/.test(stage.blocks[id].element.className); },
        moved: function (box, isResized) {
            var parts = stage.blocks[box.id], began;
            stage.place(parts);
            if (isResized && box.text) {
                // Finding the size for a long text takes time. Then do it less often, and at the end
                began = performance.now();
                if (slow < 6 || began - lastFit > 150) {
                    stage.fit(parts);
                    lastFit = performance.now();
                    slow = lastFit - began;
                }
            }
        },
        ended: function (box) {
            slow = 0;
            stage.fit(stage.blocks[box.id]);
        },
        describe: function (box, isResized) {
            var width = stage.layout.width / 100, height = stage.layout.height / 100;
            return isResized ? (box.w / width).toFixed(1) + ' \u00d7 ' + (box.h / height).toFixed(1) + ' %' :
                (box.x / width).toFixed(1) + ', ' + (box.y / height).toFixed(1) + ' %';
        },
        drawn: function (selected) {
            // What is not shown now can be seen well while it is edited
            Object.keys(stage.blocks).forEach(function (id) {
                stage.blocks[id].element.classList.toggle('chosen', id === selected);
            });
        }
    });

    // ---- For the editor window ---------------------------------------------------------------------------------------

    window.canvas = {
        setDesign: function (design, shape, images) {
            if (marks.isDragging()) { return; }
            stage.images = images;
            stage.setDesign(design, shape);
            marks.update();
        },
        setState: function (state) { stage.update(state.item, state.status, state.service, state.control); },
        select: marks.select,
        setSnap: marks.setSnap,
        // For tests
        state: function () {
            var state = marks.state(), parts = stage.blocks[state.selected];
            state.fontSize = parts ? parts.fontSize : 0;
            state.texts = Object.keys(stage.blocks).map(function (id) { return stage.blocks[id].content.innerText; });
            return state;
        }
    };
    setInterval(function () { stage.tick(); }, 1000);
    marks.connect();
})();
