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
Colours for HTML, CSS and JavaScript in the code editor.
"""
import re

from PyQt5 import QtGui

from openlp.core.ui.style import is_ui_theme_dark

HTML, CSS, JS = 1, 2, 3
# Where the end of a line is. In HTML: in a tag, and in the start tag of a script or a style
PLAIN, COMMENT, TEMPLATE, TAG, SCRIPT_TAG, STYLE_TAG = range(6)
LANGUAGES = {'.html': HTML, '.htm': HTML, '.svg': HTML, '.css': CSS, '.js': JS, '.json': JS}

KEYWORDS = ('async|await|break|case|catch|class|const|continue|default|delete|do|else|export|extends|false|finally|for|'
            'function|if|import|in|instanceof|let|new|null|of|return|static|super|switch|this|throw|true|try|typeof|'
            'undefined|var|void|while|yield')
STRINGS = r'"(?:\\.|[^"\\])*"?' + r"|'(?:\\.|[^'\\])*'?"
CSS_TOKENS = re.compile(
    rf'(?P<open>/\*)|(?P<string>{STRINGS})|(?P<number>#[0-9a-fA-F]{{3,8}}\b|(?<![\w-])-?\d+(?:\.\d+)?(?:%|[a-z]+)?)|'
    r'(?P<keyword>@[\w-]+|!important)|(?P<name>[\w-]+(?=\s*:(?!:)[^{]*(?:;|$)))|'
    r'(?P<function>[.#][A-Za-z_][\w-]*)|[\w-]+')
JS_TOKENS = re.compile(
    rf'(?P<open>/\*)|(?P<comment>//.*)|(?P<template>`)|(?P<string>{STRINGS})|(?P<keyword>\b(?:{KEYWORDS})\b)|'
    r'(?P<number>\b\d[\w.]*\b)|(?P<function>[A-Za-z_$][\w$]*(?=\s*\())|[A-Za-z_$][\w$]*')
HTML_TOKENS = re.compile(r'(?P<open><!--)|(?P<keyword></?[A-Za-z][\w-]*|<![A-Za-z]+)|(?P<number>&#?\w+;)')
TAG_TOKENS = re.compile(rf'(?P<string>{STRINGS})|(?P<name>[^\s"\'>/=]+)|(?P<end>/?>)')
COLORS = {
    'comment': ('#6a737d', '#8b949e'), 'string': ('#22863a', '#a5d6a7'), 'number': ('#b25000', '#f0b37e'),
    'keyword': ('#a626a4', '#d2a8ff'), 'name': ('#005cc5', '#79c0ff'), 'function': ('#6f42c1', '#ffd580'),
}


class CodeHighlighter(QtGui.QSyntaxHighlighter):
    """
    Also colours the CSS and JavaScript in an HTML file.
    """
    def __init__(self, document, suffix):
        """
        :param str suffix: That of the file, such as '.css'.
        """
        super().__init__(document)
        self.language = LANGUAGES.get(suffix)
        dark = is_ui_theme_dark()
        self.formats = {}
        for name, colors in COLORS.items():
            self.formats[name] = QtGui.QTextCharFormat()
            self.formats[name].setForeground(QtGui.QColor(colors[dark]))

    def highlightBlock(self, text):
        """
        Colour a line. Qt keeps what the end of the line before it was in.
        """
        if not self.language:
            return
        state = self.previousBlockState()
        language, where = (self.language, PLAIN) if state < 0 else divmod(state, 10)
        position = 0
        while position < len(text):
            before = position, language, where
            if where in (COMMENT, TEMPLATE):
                position, where = self._finish(text, position, language, where)
            elif language == HTML:
                position, language, where = self._html(text, position, where)
            else:
                position, language, where = self._code(text, position, language)
            if (position, language, where) == before:
                break
        self.setCurrentBlockState(language * 10 + where)

    def _color(self, name, start, end):
        """
        Colour a part of the line.
        """
        self.setFormat(start, end - start, self.formats[name])

    def _finish(self, text, position, language, where):
        """
        The rest of a comment or a template string.
        """
        if where == TEMPLATE:
            match = re.compile(r'(?:\\.|[^`\\])*(`)?').match(text, position)
            end, is_done = max(match.end(), position + 1), bool(match.group(1))
        else:
            close = '-->' if language == HTML else '*/'
            found = text.find(close, position)
            end, is_done = (len(text), False) if found < 0 else (found + len(close), True)
        self._color('string' if where == TEMPLATE else 'comment', position, end)
        return end, PLAIN if is_done else where

    def _html(self, text, position, where):
        """
        The next part of HTML outside a comment.
        """
        match = (TAG_TOKENS if where in (TAG, SCRIPT_TAG, STYLE_TAG) else HTML_TOKENS).search(text, position)
        if not match:
            return len(text), HTML, where
        kind = match.lastgroup
        if kind == 'open':
            self._color('comment', *match.span())
            return match.end(), HTML, COMMENT
        if kind == 'end':
            self._color('keyword', *match.span())
            is_empty = match.group().startswith('/')
            if where == SCRIPT_TAG and not is_empty:
                return match.end(), JS, PLAIN
            return match.end(), CSS if where == STYLE_TAG and not is_empty else HTML, PLAIN
        self._color(kind, *match.span())
        if kind == 'keyword':
            where = {'<script': SCRIPT_TAG, '<style': STYLE_TAG}.get(match.group().lower(), TAG)
        return match.end(), HTML, where

    def _code(self, text, position, language):
        """
        CSS or JavaScript, which in an HTML file goes on until its end tag.
        """
        limit = len(text)
        if self.language == HTML:
            found = text.lower().find('</script' if language == JS else '</style', position)
            if found == position:
                return position, HTML, PLAIN
            limit = found if found >= 0 else limit
        match = (JS_TOKENS if language == JS else CSS_TOKENS).search(text, position, limit)
        if not match:
            return limit, language, PLAIN
        kind = match.lastgroup
        if kind == 'open':
            self._color('comment', *match.span())
            return match.end(), language, COMMENT
        if kind == 'template':
            self._color('string', *match.span())
            return match.end(), language, TEMPLATE
        if kind:
            self._color(kind, *match.span())
        return max(match.end(), position + 1), language, PLAIN
