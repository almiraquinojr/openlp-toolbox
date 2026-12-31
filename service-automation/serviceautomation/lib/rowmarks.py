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
What is drawn in a row of the service next to the title: small icons at the right for what the item does by itself, and
a line under the title while it is doing its actions.
"""
import qtawesome as qta
from PyQt5 import QtCore, QtGui, QtWidgets

from .actionsitem import ICON as ACTIONS_ICON
from .ending import Action

END_ICONS = {Action.Next: 'mdi.arrow-down', Action.Item: 'mdi.subdirectory-arrow-right', Action.Again: 'mdi.repeat',
             Action.Blank: 'mdi.monitor-off', Action.Theme: 'mdi.palette-outline'}
REMOVED_ICON = 'mdi.alert-outline'
# While it does its actions, on a light and on a dark list
BUSY_COLOURS = '#1b7a3d', '#5fd38d'
GAP = 3
MARGIN = 4


class RowMarks:
    """
    What one row has.
    """
    def __init__(self, start='', has_actions=False, end_icon=None, end_text='', busy_line=None):
        """
        :param start: The time at which the item starts, or an empty text.
        :param has_actions: Whether it does something when it goes live.
        :param end_icon: The name of the icon for what happens when it ends, or None.
        :param end_text: What is behind that icon, such as the number of an item.
        :param busy_line: What it does next, or None when it is not doing its actions.
        """
        self.start = start
        self.has_actions = has_actions
        self.end_icon = end_icon
        self.end_text = end_text
        self.busy_line = busy_line

    @property
    def is_busy(self):
        """
        Whether there is a second line.
        """
        return self.busy_line is not None

    def pieces(self):
        """
        :return: The icons and texts from left to right: whether it is an icon, its name or the text, and whether it is
            about actions that are being done.
        """
        pieces = []
        if self.start:
            pieces.append((False, self.start, False))
        if self.has_actions or self.is_busy:
            pieces.append((True, ACTIONS_ICON, self.is_busy))
        if self.end_icon:
            pieces.append((True, self.end_icon, False))
        if self.end_text:
            pieces.append((False, self.end_text, False))
        return pieces


def drawing_font(widget):
    """
    The font of a widget, to draw with. Its name and size are set, or a painter would use those of the application,
    which OpenLP enlarges on a screen with scaling.

    :return: The ``QFont``.
    """
    font, info = QtGui.QFont(widget.font()), QtGui.QFontInfo(widget.font())
    font.setFamily(info.family())
    font.setPointSizeF(info.pointSizeF())
    return font


def text_colour(option):
    """
    The colour that the style gives the title. The palette does not tell: Windows' own style has another colour for
    selected rows, and a style sheet has colours of its own.

    :param option: The ``QStyleOptionViewItem`` of the row.
    :return: The ``QColor``.
    """
    trial = QtWidgets.QStyleOptionViewItem(option)
    size = option.fontMetrics.height()
    trial.rect = QtCore.QRect(0, 0, 8 * size, 2 * size)
    trial.features &= ~QtWidgets.QStyleOptionViewItem.HasDecoration
    trial.direction = QtCore.Qt.LeftToRight
    trial.displayAlignment = QtCore.Qt.AlignCenter
    # A filled block
    trial.text = '\u2588' * 3
    image = QtGui.QImage(trial.rect.size(), QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(option.palette.color(QtGui.QPalette.Base))
    painter = QtGui.QPainter(image)
    option.widget.style().drawControl(QtWidgets.QStyle.CE_ItemViewItem, trial, painter, option.widget)
    painter.end()
    room = option.widget.style().subElementRect(QtWidgets.QStyle.SE_ItemViewItemText, trial, option.widget)
    return image.pixelColor(room.center())


def draw_row(painter, option, marks):
    """
    Draw a row with its marks. The style draws all but those, so that the row looks like the others.

    :param painter: The ``QPainter``.
    :param option: The ``QStyleOptionViewItem``, with the title and icon of the row in it.
    :param marks: The ``RowMarks``.
    """
    style, colour = option.widget.style(), text_colour(option)
    is_rtl = option.direction == QtCore.Qt.RightToLeft
    metrics = option.fontMetrics
    size = metrics.height()
    pieces = marks.pieces()
    widths = [size if is_icon else metrics.horizontalAdvance(text) for is_icon, text, _ in pieces]
    marks_width = sum(widths) + GAP * len(widths) + MARGIN if widths else 0
    room = style.subElementRect(QtWidgets.QStyle.SE_ItemViewItemText, option, option.widget)
    padding = style.pixelMetric(QtWidgets.QStyle.PM_FocusFrameHMargin, option, option.widget) + 1
    width = (room.right() - option.rect.left() if is_rtl else option.rect.right() - room.left()) - 2 * padding
    option.text = metrics.elidedText(option.text, QtCore.Qt.ElideRight, max(width - marks_width, 0))
    if marks.is_busy:
        # The style leaves room for the second line, which has a colour of its own
        option.text += '\u2028\u00a0'
    style.drawControl(QtWidgets.QStyle.CE_ItemViewItem, option, painter, option.widget)

    is_selected = bool(option.state & QtWidgets.QStyle.State_Selected)
    # Light text is on a dark list
    busy_colour = colour if is_selected else QtGui.QColor(BUSY_COLOURS[colour.lightness() > 128])
    lines = 2 if marks.is_busy else 1
    top = option.rect.top() + (option.rect.height() - lines * size) // 2

    def place(left, width, line=0):
        rect = QtCore.QRect(left, top + line * size, width, size)
        return QtWidgets.QStyle.visualRect(option.direction, option.rect, rect)

    painter.save()
    painter.setFont(drawing_font(option.widget))
    left = option.rect.right() - marks_width + GAP
    for (is_icon, text, is_busy), piece_width in zip(pieces, widths):
        piece_colour = busy_colour if is_busy else colour
        if is_icon:
            qta.icon(text, color=piece_colour).paint(painter, place(left, piece_width))
        else:
            painter.setPen(piece_colour)
            painter.drawText(place(left, piece_width), QtCore.Qt.AlignCenter, text)
        left += piece_width + GAP
    if marks.is_busy:
        painter.setPen(busy_colour)
        start = option.rect.right() - room.right() + option.rect.left() if is_rtl else room.left()
        painter.drawText(place(start + padding, width, line=1), int(QtWidgets.QStyle.visualAlignment(
            option.direction, QtCore.Qt.AlignLeft) | QtCore.Qt.AlignVCenter),
            metrics.elidedText(marks.busy_line, QtCore.Qt.ElideRight, width))
    painter.restore()
