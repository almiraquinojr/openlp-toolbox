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
Editing the blocks of a design.
"""
import copy

from PyQt5 import QtGui, QtWidgets

from .design import STYLE, copy_block


class BlockEditing:
    """
    What the editors with blocks have in common, for a :class:`~.designer.DesignerDialog` that has:

    * ``blocks``: the list of blocks that is edited, the last one in front
    * ``selected``: the ID of the selected block, or '' or something else when none is
    * ``screen_size``: the width and height that the places are in
    * ``add_block(block)``, ``load_block()`` to show the settings of the selected block, and ``after_delete()``
    """
    copied_block = None
    copied_style = None

    def block(self, block_id=None):
        """
        The block with an ID, or else the selected one. None if there is none.
        """
        block_id = block_id or self.selected
        return next((block for block in self.blocks if block['id'] == block_id), None)

    def connect_block_panel(self, panel):
        """
        Do what the user does in the settings of a block.
        """
        panel.edited.connect(self.on_block_edited)
        panel.style_copied.connect(self.copy_style)
        panel.style_pasted.connect(self.paste_style)
        panel.placed.connect(self.on_aligned)

    def add_block_shortcuts(self):
        """
        Add the keys that have no button.
        """
        for keys, slot in (('Ctrl+C', self.copy), ('Ctrl+V', self.paste)):
            QtWidgets.QShortcut(QtGui.QKeySequence(keys), self, slot)

    def on_block_edited(self, part, name, value):
        """
        A setting of the selected block was changed.
        """
        block = self.block()
        if not block:
            return
        (block[part] if part else block)[name] = value
        self.changed((block['id'], part, name))
        if (part, name) in (('style', 'gradient'), ('options', 'chords')):
            self.load_block()

    def on_aligned(self, how):
        """
        Put the block in the middle, or make it as wide as the screen.
        """
        block, (width, height) = self.block(), self.screen_size
        if how == 'center_h':
            block['x'] = (width - block['w']) // 2
        elif how == 'center_v':
            block['y'] = (height - block['h']) // 2
        else:
            block.update(x=0, w=width)
        self.changed()
        self.load_block()

    def duplicate(self):
        """
        Add a copy of the selected block.
        """
        if self.block():
            self.add_block(copy_block(self.block()))

    def copy(self):
        """
        Remember the selected block, to paste it.
        """
        self.copied_block = copy.deepcopy(self.block()) if self.block() else self.copied_block

    def paste(self):
        """
        Add the block that was copied, each time a bit further.
        """
        if self.copied_block:
            self.copied_block = copy_block(self.copied_block)
            self.add_block(copy.deepcopy(self.copied_block))

    def delete(self):
        """
        Remove the selected block.
        """
        block = self.block()
        if block:
            self.blocks.remove(block)
            self.after_delete()

    def copy_style(self):
        """
        Remember the style of the selected block.
        """
        if self.block():
            self.copied_style = copy.deepcopy(self.block()['style'])

    def paste_style(self):
        """
        Give the selected block the style that was copied.
        """
        block = self.block()
        if block and self.copied_style:
            block['style'] = {name: self.copied_style[name] for name in STYLE}
            self.changed()
            self.load_block()
