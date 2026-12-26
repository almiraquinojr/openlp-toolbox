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
The text box for the text of a block, in which data such as the title of the song is one coloured label.
"""
import re

from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate

from .design import DATA_NAMES

PREFIX = 'data:'
# (The colours of the text are kept as they are in the design, as they can be one of the stage's own)
COLOR_PROPERTY = QtGui.QTextFormat.Property.UserProperty + 1


def data_title(name):
    """
    What the user sees for one of :data:`~.design.DATA_NAMES`.
    """
    return {
        'title': translate('StageDesignerPlugin', 'Title'),
        'verse': translate('StageDesignerPlugin', 'Verse'),
        'reference': translate('StageDesignerPlugin', 'Bible Reference'),
        'version': translate('StageDesignerPlugin', 'Bible Version'),
        'slide': translate('StageDesignerPlugin', 'Current Slide'),
        'next_slide': translate('StageDesignerPlugin', 'Next Slide'),
        'next_line': translate('StageDesignerPlugin', 'First Line of the Next Slide'),
        'notes': translate('StageDesignerPlugin', 'Notes of the Item'),
        'slide_notes': translate('StageDesignerPlugin', 'Notes of the Slide'),
        'footer': translate('StageDesignerPlugin', 'Footer'),
        'position': translate('StageDesignerPlugin', 'Slide Number'),
        'next_item': translate('StageDesignerPlugin', 'Next Item'),
        'clock': translate('StageDesignerPlugin', 'Clock'),
        'message': translate('StageDesignerPlugin', 'Message'),
    }[name]


class RichTextEdit(QtWidgets.QTextEdit):
    """
    Text with data in it. A piece of data is a picture of its name, so it is one character for the cursor.
    """
    # The new runs, as in the design
    edited = QtCore.pyqtSignal(object)

    def __init__(self, get_colors):
        """
        :param get_colors: Returns the colours of the stage, as in the design.
        """
        super().__init__()
        self.get_colors = get_colors
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self._is_loading = False
        self.textChanged.connect(self._on_changed)

    def _on_changed(self):
        """
        Tell about a change, unless the program made it.
        """
        if not self._is_loading:
            self.edited.emit(self.runs())

    def _plain_color(self, value):
        """
        A colour of the design as #rrggbb.
        """
        for color in self.get_colors():
            if '@' + color['id'] == value:
                return color['color']
        return value

    def _label(self, name):
        """
        The picture of a piece of data.
        """
        text = data_title(name)
        metrics = QtGui.QFontMetrics(self.font())
        ratio = self.devicePixelRatioF()
        width, height = metrics.horizontalAdvance(text) + 14, metrics.height() + 2
        image = QtGui.QImage(round(width * ratio), round(height * ratio),
                             QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setBrush(self.palette().highlight())
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QtCore.QRectF(1, 0, width - 2, height), 4, 4)
        painter.setPen(self.palette().highlightedText().color())
        painter.setFont(self.font())
        painter.drawText(QtCore.QRectF(0, 0, width, height), QtCore.Qt.AlignmentFlag.AlignCenter, text)
        painter.end()
        return image, width, height

    def _data_format(self, name, base):
        """
        The format of the picture for a piece of data.

        :param name: One of the names of data.
        :param base: The format of the text around it.
        """
        image, width, height = self._label(name)
        self.document().addResource(QtGui.QTextDocument.ResourceType.ImageResource, QtCore.QUrl(PREFIX + name), image)
        image_format = QtGui.QTextImageFormat()
        image_format.merge(base)
        image_format.setName(PREFIX + name)
        image_format.setWidth(width)
        image_format.setHeight(height)
        image_format.setVerticalAlignment(QtGui.QTextCharFormat.VerticalAlignment.AlignMiddle)
        image_format.setToolTip(data_title(name))
        return image_format

    def _format_of(self, run):
        """
        The format for a run of the design.
        """
        char_format = QtGui.QTextCharFormat()
        if run.get('bold'):
            char_format.setFontWeight(QtGui.QFont.Weight.Bold)
        if run.get('italic'):
            char_format.setFontItalic(True)
        if run.get('color'):
            self._set_color(char_format, run['color'])
        return char_format

    def _set_color(self, char_format, value):
        """
        Give a format a colour of the design.
        """
        char_format.setProperty(COLOR_PROPERTY, value)
        # The colour is under the text, as white text cannot be seen on a white box
        char_format.setFontUnderline(True)
        char_format.setUnderlineColor(QtGui.QColor(self._plain_color(value)))
        char_format.setUnderlineStyle(QtGui.QTextCharFormat.UnderlineStyle.SingleUnderline)

    def set_value(self, runs):
        """
        :param runs: The runs of the design.
        """
        if runs == self.runs():
            return
        self._is_loading = True
        self.clear()
        cursor = self.textCursor()
        for run in runs:
            char_format = self._format_of(run)
            if 'data' in run:
                cursor.insertImage(self._data_format(run['data'], char_format))
            else:
                cursor.insertText(run['text'], char_format)
        self.document().clearUndoRedoStacks()
        self._is_loading = False

    def runs(self):
        """
        The text as it is in a design.
        """
        runs = []
        block = self.document().begin()
        while block.isValid():
            if block.blockNumber():
                # The end of a line has no look, so it belongs to the text before it
                if runs and 'text' in runs[-1]:
                    runs[-1]['text'] += '\n'
                else:
                    runs.append({'text': '\n'})
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                char_format = fragment.charFormat()
                look = {}
                if char_format.fontWeight() >= QtGui.QFont.Weight.DemiBold:
                    look['bold'] = True
                if char_format.fontItalic():
                    look['italic'] = True
                if char_format.property(COLOR_PROPERTY):
                    look['color'] = char_format.property(COLOR_PROPERTY)
                name = char_format.toImageFormat().name() if char_format.isImageFormat() else ''
                name = name[len(PREFIX):] if name.startswith(PREFIX) else ''
                # A fragment can have the same data more than once, and text that was typed over it
                for part in re.split('(\ufffc)', fragment.text().replace('\u2028', '\n')):
                    if part != '\ufffc':
                        self._add_run(runs, {'text': part, **look})
                    elif name in DATA_NAMES:
                        runs.append({'data': name, **look})
                iterator += 1
            block = block.next()
        return runs

    @staticmethod
    def _add_run(runs, run):
        """
        Add text to the runs, to the last one when that looks the same.
        """
        if not run['text']:
            return
        look = {name: value for name, value in run.items() if name != 'text'}
        if runs and 'text' in runs[-1] and {name: value for name, value in runs[-1].items() if name != 'text'} == look:
            runs[-1]['text'] += run['text']
        else:
            runs.append(run)

    def insert_data(self, name):
        """
        Put a piece of data at the cursor.
        """
        cursor = self.textCursor()
        base = QtGui.QTextCharFormat()
        for run in ({'bold': self.fontWeight() >= QtGui.QFont.Weight.DemiBold, 'italic': self.fontItalic(),
                     'color': self.currentCharFormat().property(COLOR_PROPERTY)},):
            base = self._format_of(run)
        cursor.insertImage(self._data_format(name, base))
        # Text after it is normal text again, not part of the picture
        self.setCurrentCharFormat(base)
        self.setFocus()

    def toggle_bold(self):
        """
        Make the selected text bold, or no longer.
        """
        is_bold = self.fontWeight() >= QtGui.QFont.Weight.DemiBold
        self._merge(lambda f: f.setFontWeight(QtGui.QFont.Weight.Normal if is_bold else QtGui.QFont.Weight.Bold))

    def toggle_italic(self):
        """
        Make the selected text italic, or no longer.
        """
        is_italic = self.fontItalic()
        self._merge(lambda f: f.setFontItalic(not is_italic))

    def set_color(self, value):
        """
        :param value: A colour of the design, or None for the colour of the block.
        """
        if value:
            self._merge(lambda f: self._set_color(f, value))
        else:
            self._merge(lambda f: (f.setProperty(COLOR_PROPERTY, ''), f.setFontUnderline(False),
                                   f.setUnderlineStyle(QtGui.QTextCharFormat.UnderlineStyle.NoUnderline)))

    def _merge(self, change):
        """
        Change the format of the selected text.
        """
        char_format = QtGui.QTextCharFormat()
        change(char_format)
        self.mergeCurrentCharFormat(char_format)
        self.setFocus()

    def keyPressEvent(self, event):
        """
        Also know the usual keys for bold and italic.
        """
        for sequence, action in ((QtGui.QKeySequence.StandardKey.Bold, self.toggle_bold),
                                 (QtGui.QKeySequence.StandardKey.Italic, self.toggle_italic)):
            if event.matches(sequence):
                action()
                return
        super().keyPressEvent(event)
