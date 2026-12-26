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
The window to edit a stage on a canvas.
"""
import logging
import tempfile
from pathlib import Path

from PyQt5 import QtCore, QtWidgets

from openlp.core.lib.ui import critical_error_message_box

from .common.blockediting import BlockEditing
from .common.blockpanel import BlockPanel
from .common.design import LANDSCAPE, PORTRAIT, make_block, make_portrait
from .common.designer import DesignerDialog
from .common.icons import icon
from .common.samples import LIVE, SONG, get_samples, get_state
from .control import tell_saved
from .panel import StagePanel, tr
from .store import IMAGE_SUFFIXES, IMAGES, StageError, add_image
from .webview import StageCanvas

log = logging.getLogger(__name__)

BLOCK_ROLE = QtCore.Qt.ItemDataRole.UserRole
MAX_IMAGE_SIZE = 20 * 1024 * 1024


def new_blocks():
    """
    The blocks to add, as (type, name, function that makes one) triples.
    """
    def make(kind, *place, **settings):
        """
        A function that makes such a block, with a name.
        """
        return lambda name: make_block(kind, name, *place, **settings)
    return [
        ('text', tr('Text'), make('text', 560, 440, 800, 160, runs=[{'text': tr('Your text')}])),
        ('slide', tr('Slide'), make('slide', 160, 300, 1600, 440, text={'size': 96})),
        ('song', tr('Whole Song'), make('song', 160, 160, 1600, 800,
                                        text={'size': 56, 'color': '#a8a8a8', 'valign': 'top'})),
        ('order', tr('Verse Order'), make('order', 160, 940, 1600, 90, text={'size': 52})),
        ('service', tr('Service'), make('service', 1200, 200, 640, 600, text={'size': 44, 'valign': 'top'})),
        ('clock', tr('Clock'), make('clock', 760, 480, 400, 120, text={'size': 80, 'align': 'center'})),
        ('timer', tr('Timer'), make('timer', 560, 380, 800, 300, text={'size': 240, 'align': 'center'})),
        ('message', tr('Message'), make('message', 260, 460, 1400, 180,
                                        text={'size': 72, 'align': 'center', 'bold': True},
                                        style={'fill_on': True, 'fill': '#a32d2d', 'radius': 20, 'padding': 16})),
        ('image', tr('Picture'), make('image', 660, 340, 600, 400)),
        ('shape', tr('Shape'), make('shape', 560, 390, 800, 300, style={'fill_on': True})),
    ]


class EditorDialog(BlockEditing, DesignerDialog):
    """
    Edits a copy of the design, which is saved at the end.
    """
    def __init__(self, parent, store, stage):
        """
        :param Stage stage: The stage to edit.
        """
        super().__init__(parent, tr('Edit Stage View'), stage.read_design(), 'stage_designer/editor geometry')
        self.store = store
        self.stage = stage
        self.shape = LANDSCAPE
        self.selected = ''
        self._is_filling = False
        # Pictures that are added are here until the stage is saved
        self._temporary = tempfile.TemporaryDirectory(prefix='stage-designer-', ignore_cleanup_errors=True)
        self.workspace = Path(self._temporary.name)
        (self.workspace / IMAGES).mkdir()
        for path in (stage.folder / IMAGES).glob('*'):
            if path.suffix.lower() in IMAGE_SUFFIXES:
                (self.workspace / IMAGES / path.name).write_bytes(path.read_bytes())
        self._setup_ui()
        self.add_block_shortcuts()
        self.sample_box.setCurrentIndex(max(0, self.sample_box.findData(SONG)))
        self._show_sample()
        self.show_all()

    # ---- User interface ----------------------------------------------------------------------------------------------

    def _setup_ui(self):
        """
        Create the toolbar, the list of blocks, the canvas and the settings.
        """
        self.setObjectName('stage_editor')
        self.setWindowIcon(icon('stage'))
        layout = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel(tr('Name:')))
        self.name_edit = QtWidgets.QLineEdit(self.design['name'])
        self.name_edit.setMaxLength(100)
        self.name_edit.setMaximumWidth(280)
        self.name_edit.textEdited.connect(self._on_name)
        top.addWidget(self.name_edit)
        top.addSpacing(12)
        top.addWidget(QtWidgets.QLabel(tr('Screen:')))
        self.shape_box = QtWidgets.QComboBox()
        self.shape_box.addItem(icon('landscape'), tr('Wide (16:9)'), LANDSCAPE)
        self.shape_box.addItem(icon('portrait'), tr('Tall (9:16)'), PORTRAIT)
        self.shape_box.activated.connect(self._on_shape)
        top.addWidget(self.shape_box)
        self.remove_shape_button = QtWidgets.QToolButton()
        self.remove_shape_button.setIcon(icon('delete'))
        self.remove_shape_button.setToolTip(tr('Remove the layout for tall screens, which then show the wide one.'))
        self.remove_shape_button.clicked.connect(self._remove_portrait)
        top.addWidget(self.remove_shape_button)
        top.addStretch()
        top.addWidget(QtWidgets.QLabel(tr('Preview with:')))
        self.sample_box = QtWidgets.QComboBox()
        for key, name in get_samples():
            self.sample_box.addItem(name, key)
        self.sample_box.activated.connect(self._show_sample)
        top.addWidget(self.sample_box)
        layout.addLayout(top)
        layout.addWidget(self._make_toolbar())
        self.splitter = QtWidgets.QSplitter()
        self.splitter.setChildrenCollapsible(False)
        left = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(left)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(QtWidgets.QLabel(tr('Blocks, the front one first:')))
        self.block_list = QtWidgets.QListWidget()
        self.block_list.setIconSize(QtCore.QSize(18, 18))
        self.block_list.setAlternatingRowColors(True)
        self.block_list.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.InternalMove)
        self.block_list.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed |
                                        QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked)
        self.block_list.currentItemChanged.connect(self._on_list_selected)
        self.block_list.itemChanged.connect(self._on_renamed)
        self.block_list.model().rowsMoved.connect(self._on_reordered)
        box.addWidget(self.block_list)
        stage_button = QtWidgets.QPushButton(icon('stage'), tr('Whole Stage'))
        stage_button.setAutoDefault(False)
        stage_button.setToolTip(tr('The background, colours and behaviour of the stage.'))
        stage_button.clicked.connect(lambda: self.select(''))
        box.addWidget(stage_button)
        self.splitter.addWidget(left)
        self.canvas = StageCanvas(self, self.workspace)
        self.canvas.setMinimumWidth(320)
        self.canvas.bridge.was_selected.connect(self.select)
        self.canvas.bridge.was_placed.connect(self._on_placed)
        self.canvas.bridge.was_opened.connect(self._on_opened)
        self.splitter.addWidget(self.canvas)
        self.panels = QtWidgets.QStackedWidget()
        self.panels.setMinimumWidth(310)
        self.stage_panel = StagePanel(lambda: self.design['colors'])
        self.stage_panel.edited.connect(self._on_stage_edited)
        self.block_panel = BlockPanel(lambda: self.design['colors'], font_note=tr(
            'A screen that does not have this font uses another one.'))
        self.connect_block_panel(self.block_panel)
        self.block_panel.image_wanted.connect(self.choose_image)
        self.block_panel.selector_copied.connect(self.copy_selector)
        self.panels.addWidget(self.stage_panel)
        self.panels.addWidget(self.block_panel)
        self.splitter.addWidget(self.panels)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([170, 800, 330])
        layout.addWidget(self.splitter, 1)
        layout.addWidget(self.make_button_box(tr('Save, show it on the screens, and go on.')))
        self.restore_size()

    def _make_toolbar(self):
        """
        Create the toolbar, with a button for each type of block.
        """
        bar = self.make_toolbar()
        for kind, name, make in new_blocks():
            action = bar.add_toolbar_action('add_' + kind, text=name, icon=icon(kind), tooltip=tr('Add:') + ' ' + name)
            action.triggered.connect(lambda _, name=name, make=make: self.add_block(make(name)))
        bar.addSeparator()
        self.add_tool('duplicate', tr('Duplicate'), self.duplicate, 'Ctrl+D')
        self.add_tool('delete', tr('Delete'), self.delete, 'Del')
        self.add_tool('front', tr('Bring Forward'), lambda: self.move_layer(1), 'Ctrl+]')
        self.add_tool('back', tr('Send Backward'), lambda: self.move_layer(-1), 'Ctrl+[')
        self.add_snap_tool(tr('Snap to the grid and to other blocks (hold Alt to turn it off for a moment).'))
        return bar

    # ---- The design --------------------------------------------------------------------------------------------------

    @property
    def layout_design(self):
        """The layout of the shape that is shown."""
        return self.design[self.shape]

    @property
    def blocks(self):
        """
        The blocks of the shape that is shown, the last one in front.
        """
        return self.layout_design['blocks']

    @property
    def screen_size(self):
        """
        The width and height that places are in.
        """
        return self.layout_design['width'], self.layout_design['height']

    def load_block(self):
        """
        Show the settings of the selected block.
        """
        self.block_panel.load(self.block(), self.screen_size)

    def after_delete(self):
        """
        Show that a block is gone.
        """
        self.selected = ''
        self.changed()
        self._fill_list()
        self.select('')

    @property
    def design_name(self):
        """
        What the title of the window says.
        """
        return self.design['name']

    def show_design(self):
        """
        Show the design on the canvas.
        """
        self.canvas.set_design(self.design, self.shape)

    def update_actions(self):
        """
        Turn on what is possible with the selected block.
        """
        super().update_actions()
        for name in ('duplicate', 'delete', 'front', 'back'):
            self.toolbar.actions[name].setEnabled(bool(self.block()))

    def show_all(self):
        """
        Show the design after it was replaced by another one.
        """
        if not self.design[self.shape]:
            self.shape = LANDSCAPE
        self.shape_box.setCurrentIndex(self.shape_box.findData(self.shape))
        self.remove_shape_button.setVisible(self.shape == PORTRAIT)
        self.name_edit.setText(self.design['name'])
        self.show_design()
        self._fill_list()
        self.select(self.selected if self.block() else '')
        self.update_actions()

    def _fill_list(self):
        """
        Show the blocks in the list, the front one first.
        """
        self._is_filling = True
        self.block_list.clear()
        for block in reversed(self.blocks):
            item = QtWidgets.QListWidgetItem(icon(block['type']), block['name'] or block['type'])
            item.setData(BLOCK_ROLE, block['id'])
            item.setFlags((item.flags() | QtCore.Qt.ItemFlag.ItemIsEditable) & ~QtCore.Qt.ItemFlag.ItemIsDropEnabled)
            self.block_list.addItem(item)
            if block['id'] == self.selected:
                self.block_list.setCurrentItem(item)
        self._is_filling = False

    # ---- Selecting ---------------------------------------------------------------------------------------------------

    def select(self, block_id):
        """
        :param str block_id: The ID of a block, or '' for the whole stage.
        """
        self.selected = block_id if self.block(block_id) or not block_id else ''
        self._is_filling = True
        for row in range(self.block_list.count()):
            if self.block_list.item(row).data(BLOCK_ROLE) == self.selected:
                self.block_list.setCurrentRow(row)
        if not self.selected:
            self.block_list.setCurrentRow(-1)
        self._is_filling = False
        self.canvas.select(self.selected)
        self._show_panel()
        self.update_actions()

    def _show_panel(self):
        """
        Show the settings of the selected block, or of the whole stage.
        """
        block = self.block() if self.selected else None
        if block:
            self.load_block()
        self.stage_panel.load(self.design)
        self.panels.setCurrentWidget(self.block_panel if block else self.stage_panel)

    def _on_list_selected(self, item):
        """
        A block was selected in the list.
        """
        if item and not self._is_filling:
            self.select(item.data(BLOCK_ROLE))

    def _on_renamed(self, item):
        """
        A block got another name in the list.
        """
        block = self.block(item.data(BLOCK_ROLE))
        if not self._is_filling and block:
            block['name'] = item.text()[:100]
            self.changed()

    def _on_reordered(self):
        """
        A block was dragged to another place in the list.
        """
        order = [self.block_list.item(row).data(BLOCK_ROLE) for row in range(self.block_list.count())]
        self.blocks.sort(key=lambda block: -order.index(block['id']))
        self.changed()

    def _on_opened(self, block_id):
        """
        A block was double-clicked.
        """
        block = self.block(block_id)
        if block and block['type'] == 'text':
            self.activateWindow()
            self.block_panel.edit_text()
        elif block and block['type'] == 'image':
            self.choose_image()

    # ---- Changes -----------------------------------------------------------------------------------------------------

    def _on_name(self, text):
        """
        The stage got another name.
        """
        self.design['name'] = text
        self.changed('name')

    def _on_stage_edited(self, name, value):
        """
        A setting of the whole stage was changed.
        """
        self.design[name] = value
        self.changed(('stage', name))
        if name == 'colors':
            self._show_panel()

    def _on_placed(self, block_id, x, y, w, h):
        """
        A block was moved or resized on the canvas.
        """
        block = self.block(block_id)
        if block:
            block.update(x=x, y=y, w=max(4, w), h=max(2, h))
            self.changed((block_id, 'place'))
            self.load_block()

    def add_block(self, block):
        """
        Add a block in front of the others.
        """
        if self.shape == PORTRAIT:
            block = make_portrait({'width': 0, 'height': 0, 'blocks': [block]})['blocks'][0]
        self.blocks.append(block)
        self.selected = block['id']
        self.changed()
        self._fill_list()
        self.select(block['id'])
        self.block_panel.setCurrentIndex(0)
        if block['type'] == 'image' and not block['options']['file']:
            self.choose_image()

    def move_layer(self, by):
        """
        Put the block in front of the next one (1), or behind the one before it (-1).
        """
        block = self.block()
        if block:
            index = self.blocks.index(block)
            self.blocks.insert(max(0, index + by), self.blocks.pop(index))
            self.changed()
            self._fill_list()

    def copy_selector(self):
        """
        Copy what the block is called in CSS. It is the same in the layout for tall screens.
        """
        if self.block():
            QtWidgets.QApplication.clipboard().setText(f'#block-{self.selected}')

    def choose_image(self):
        """
        Let the user choose the picture of the selected block.
        """
        block = self.block()
        if not block:
            return
        pattern = ' '.join('*' + suffix for suffix in IMAGE_SUFFIXES)
        path = QtWidgets.QFileDialog.getOpenFileName(self, tr('Choose Picture'), '', f'{tr("Pictures")} ({pattern})')[0]
        if path:
            self.set_image(Path(path))

    def set_image(self, path):
        """
        Show a picture in the selected block.
        """
        block = self.block()
        try:
            if path.stat().st_size > MAX_IMAGE_SIZE:
                raise StageError(tr('This picture is larger than 20 MB, which is too much for the screens.'))
            block['options']['file'] = add_image(self.workspace, path)
        except (OSError, StageError) as error:
            critical_error_message_box(message=tr('The picture could not be added.') + '\n\n' + str(error), parent=self)
            return
        self.changed()

    # ---- The layout for tall screens ---------------------------------------------------------------------------------

    def _on_shape(self):
        """
        Show the layout for the other shape of screens, after offering to make it.
        """
        shape = self.shape_box.currentData()
        if shape == PORTRAIT and not self.design[PORTRAIT]:
            answer = QtWidgets.QMessageBox.question(
                self, tr('Layout for Tall Screens'),
                tr('Tall screens, such as a tablet that is held upright, now show the wide layout. Make a layout of '
                   'their own, starting from the wide one?'))
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                self.shape_box.setCurrentIndex(self.shape_box.findData(LANDSCAPE))
                return
            self.add_portrait()
            return
        self.shape = shape
        self.show_all()

    def add_portrait(self):
        """
        Make a layout for tall screens from the wide one.
        """
        self.design[PORTRAIT] = make_portrait(self.design[LANDSCAPE])
        self.shape = PORTRAIT
        self.changed()
        self.show_all()

    def _remove_portrait(self):
        """
        Remove the layout for tall screens.
        """
        self.design[PORTRAIT] = None
        self.shape = LANDSCAPE
        self.changed()
        self.show_all()

    # ---- The preview -------------------------------------------------------------------------------------------------

    def _show_sample(self):
        """
        Show the chosen sample on the canvas.
        """
        self.canvas.set_state(get_state(self.sample_box.currentData()))

    def on_live_changed(self):
        """
        Something else is live in OpenLP.
        """
        if self.sample_box.currentData() == LIVE:
            self._show_sample()

    # ---- Saving ------------------------------------------------------------------------------------------------------

    def save(self):
        """
        Save the stage, and show it on the screens that have it open.

        :return: Whether that worked.
        """
        if not self.design['name'].strip():
            self.name_edit.setFocus()
            critical_error_message_box(message=tr('Give the stage a name.'), parent=self)
            return False
        try:
            self.stage = self.store.save(self.stage.slug, self.design, images_from=self.workspace)
        except OSError as error:
            log.exception('Could not save the stage')
            critical_error_message_box(message=tr('The stage could not be saved.') + '\n\n' + str(error), parent=self)
            return False
        self.mark_saved()
        tell_saved(self.stage.slug)
        return True

    def done(self, result):
        """
        Remove the copies of the pictures.
        """
        super().done(result)
        self._temporary.cleanup()
