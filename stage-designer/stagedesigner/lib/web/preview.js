/*
 * Runs before the code of a stage in a preview, and stands in for OpenLP: it answers the page's requests to OpenLP's web
 * API and its WebSocket with a sample. This works for any stage, also for those made by hand. It is not part of a stage.
 */
(function (initial) {
    'use strict';
    var state = initial, sockets = [], RealRequest = window.XMLHttpRequest, realFetch = window.fetch;

    function status() {
        return {counter: 1, service: 1, slide: selected(), item: state.item && state.item.slides ? 'sample' : '',
            twelve: state.status.twelve, blank: state.status.blank, theme: state.status.theme,
            display: state.status.display, version: 3, isSecure: false, chordNotation: 'english'};
    }

    function selected() {
        var slides = state.item && state.item.slides || [];
        for (var i = 0; i < slides.length; i++) { if (slides[i].selected) { return i; } }
        return 0;
    }

    /** The answer to a request, or undefined when it is not for OpenLP. */
    function answer(url) {
        var path = String(url).replace(/[?#].*$/, ''), item = state.item || {}, slides = item.slides || [];
        if (/_stage-designer\/state\.json$/.test(path)) { return state.control; }
        if (!/\/api\//.test(path)) { return undefined; }
        path = path.replace(/\/$/, '');
        if (/\/controller\/live-items$/.test(path)) { return item; }
        if (/\/controller\/live-item$/.test(path)) {
            return slides.length ? Object.assign({}, item, {slides: [slides[selected()]]}) : item;
        }
        if (/\/core\/system$/.test(path)) { return {websocket_port: 4317, login_required: false, api_version: 2, api_revision: 6}; }
        if (/\/v2\/service\/items$/.test(path)) { return state.service; }
        // The API of older stages
        if (/\/controller\/live\/text$/.test(path)) { return {results: {item: slides.length ? 'sample' : '', slides: slides}}; }
        if (/\/service\/list$/.test(path)) { return {results: {items: state.service}}; }
        if (/\/poll$/.test(path)) { return {results: status()}; }
        return {};
    }

    function Request() {
        var real = new RealRequest(), me = this, listeners = {}, faked;
        function tell(name) {
            var event = {type: name, target: me, currentTarget: me};
            if (typeof me['on' + name] === 'function') { me['on' + name](event); }
            (listeners[name] || []).forEach(function (listener) { listener.call(me, event); });
        }
        me.readyState = 0;
        me.status = 0;
        me.responseType = '';
        me.addEventListener = function (name, listener) { (listeners[name] = listeners[name] || []).push(listener); };
        me.removeEventListener = function () {};
        me.open = function (method, url) {
            faked = answer(url);
            me.readyState = 1;
            if (faked === undefined) { real.open.apply(real, arguments); }
        };
        me.setRequestHeader = function (name, value) { if (faked === undefined) { real.setRequestHeader(name, value); } };
        me.overrideMimeType = function () {};
        me.getAllResponseHeaders = function () { return faked === undefined ? real.getAllResponseHeaders() : 'content-type: application/json\r\n'; };
        me.getResponseHeader = function (name) {
            return faked === undefined ? real.getResponseHeader(name) : /^content-type$/i.test(name) ? 'application/json' : null;
        };
        me.abort = function () { if (faked === undefined) { real.abort(); } };
        function finish(code, text, response) {
            me.readyState = 4;
            me.status = code;
            me.statusText = code === 200 ? 'OK' : '';
            if (typeof text === 'string') { me.responseText = text; }
            me.response = response;
            tell('readystatechange');
            tell('load');
            tell('loadend');
        }
        me.send = function (body) {
            if (faked !== undefined) {
                var text = JSON.stringify(faked);
                setTimeout(function () { finish(200, text, me.responseType === 'json' ? JSON.parse(text) : text); }, 0);
                return;
            }
            real.responseType = me.responseType;
            real.onload = function () { finish(real.status, me.responseType ? null : real.responseText, real.response); };
            real.onerror = function () { me.readyState = 4; tell('readystatechange'); tell('error'); tell('loadend'); };
            real.send(body);
        };
    }
    window.XMLHttpRequest = Request;

    window.fetch = function (request, options) {
        var found = answer(request && request.url || request);
        if (found === undefined) { return realFetch.call(window, request, options); }
        return Promise.resolve(new Response(JSON.stringify(found), {headers: {'Content-Type': 'application/json'}}));
    };

    function Socket(url) {
        var me = this, listeners = {};
        me.url = url;
        me.readyState = 0;
        me.binaryType = 'blob';
        me.addEventListener = function (name, listener) { (listeners[name] = listeners[name] || []).push(listener); };
        me.removeEventListener = me.send = function () {};
        me.close = function () { me.readyState = 3; };
        me.tell = function (name, event) {
            if (me.readyState !== 1) { return; }
            if (typeof me['on' + name] === 'function') { me['on' + name](event); }
            (listeners[name] || []).forEach(function (listener) { listener.call(me, event); });
        };
        me.push = function () {
            var data = JSON.stringify(/\/messages\/?$/.test(url) ? {plugin: 'stage_designer', key: 'control', value: state.control} :
                {results: status()});
            // OpenLP sends bytes
            me.tell('message', {data: me.binaryType === 'arraybuffer' ? new TextEncoder().encode(data).buffer : new Blob([data])});
        };
        sockets.push(me);
        setTimeout(function () { me.readyState = 1; me.tell('open', {}); me.push(); }, 0);
    }
    Socket.CONNECTING = 0;
    Socket.OPEN = 1;
    Socket.CLOSING = 2;
    Socket.CLOSED = 3;
    window.WebSocket = Socket;

    /**
     * The web engine of OpenLP is older than most browsers: in it, 'end' does nothing in a flexbox, for which it only
     * knows 'flex-end'.
     */
    function adapt() {
        var elements = document.querySelectorAll('body, body *'), i, style, names = ['justifyContent', 'alignItems', 'alignContent'];
        for (i = 0; i < elements.length; i++) {
            style = getComputedStyle(elements[i]);
            if (!/flex/.test(style.display)) { continue; }
            names.forEach(function (name) {
                if (style[name] === 'end' || style[name] === 'start') { elements[i].style[name] = 'flex-' + style[name]; }
            });
        }
    }

    /** What is transparent gets a pattern behind it. */
    function showTransparency() {
        var none = 'rgba(0, 0, 0, 0)', page = document.documentElement;
        if (getComputedStyle(page).backgroundColor === none && getComputedStyle(page).backgroundImage === 'none' &&
                getComputedStyle(document.body).backgroundColor === none && getComputedStyle(document.body).backgroundImage === 'none') {
            page.style.background = 'repeating-conic-gradient(#8a8a8a 0 25%, #787878 0 50%) 0 0/80px 80px';
        }
    }

    window.addEventListener('load', function () {
        adapt();
        showTransparency();
        setTimeout(adapt, 300);
    });

    window.stagePreview = {
        set: function (newState) {
            state = newState;
            sockets.forEach(function (socket) { socket.push(); });
            setTimeout(adapt, 100);
        }
    };
})
