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
The windows to make a new theme, and to edit one on a canvas.
"""
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.registry import Registry
from openlp.core.lib.ui import critical_error_message_box

from .blocks import BLOCKS, DATA, KINDS, clean_blocks, new_blocks
from .canvas import ThemeCanvas, ThemePhotographer
from .common.blockediting import BlockEditing
from .common.blockpanel import BlockPanel
from .common.designer import DesignerDialog, NewDialog
from .common.icons import icon
from .common.samples import BIBLE, LIVE, LONG_BIBLE, SONG, get_samples
from .panel import AreaPanel, BackgroundPanel, TransitionPanel, image_suffixes, no_colors
from .pictures import PICTURES, PictureError, read_picture
from .session import CANVAS, WIZARD, make_switch
from .themes import AREAS, BACKGROUND, FOOTER, MAIN, NAME_PATTERN, TRANSITION, USER_ROLE, clean_name, default_place, \
    get_look, get_looks, get_place, is_default, make_layout, make_place, screen_size, to_design, tr


def name_validator(parent):
    """
    Keeps out what cannot be in the name of a theme.
    """
    return QtGui.QRegExpValidator(QtCore.QRegExp(NAME_PATTERN), parent)


class NewThemeDialog(NewDialog):
    """
    Asks for the name of a new theme, and the look to start from.
    """
    def __init__(self, parent, session):
        """
        The pictures of the looks are taken while the window is open.

        :param Session session: What gets the name and look.
        """
        super().__init__(parent, tr('New Theme'), tr('Such as Christmas'))
        self.session = session
        self.wants_wizard = False
        self.name_edit.setValidator(name_validator(self))
        self.name_edit.setText(session.design['theme_name'])
        self.mode_switch = make_switch(self, CANVAS)
        self.mode_switch.chosen.connect(self._on_mode)
        self.name_row.addWidget(self.mode_switch)
        self.photographer = ThemePhotographer(self, SONG)
        self.photographer.taken.connect(self.show_picture)
        self.looks = get_looks()
        for index, (name, design) in enumerate(self.looks):
            self.add_choice(name)
            self.photographer.add(index, design)

    def accept(self):
        """
        Take the name and the look, when the name can be used.
        """
        name = clean_name(self.name)
        if self.session.is_free(name, self):
            self.session.design = dict(self.looks[self.list.currentRow()][1], theme_name=name)
            super().accept()

    def _on_mode(self, mode):
        """
        Make the theme in OpenLP's own wizard.
        """
        if mode == WIZARD:
            self.wants_wizard = True
            self.session.design['theme_name'] = clean_name(self.name)
            self.reject()

    def done(self, result):
        """
        Stop taking pictures.
        """
        self.photographer.stop()
        super().done(result)


class ThemeEditor(BlockEditing, DesignerDialog):
    """
    Edits a copy of the theme, which is saved at the end.
    """
    def __init__(self, parent, session):
        """
        :param Session session: What is edited.
        """
        super().__init__(parent, tr('Edit Theme'), session.design, 'theme_designer/editor geometry')
        self.session = session
        self.saved = session.saved
        self.wants_wizard = False
        # One of the parts of a theme, or the ID of a block
        self.part = MAIN
        self._is_filling = False
        self._setup_ui()
        self.add_block_shortcuts()
        self._show_sample()
        self.show_all()

    # ---- User interface ----------------------------------------------------------------------------------------------

    def _setup_ui(self):
        """
        Create the toolbar, the list of parts, the canvas and the settings.
        """
        self.setObjectName('theme_editor')
        self.setWindowIcon(icon('theme'))
        layout = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel(tr('Name:')))
        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.setMaxLength(100)
        self.name_edit.setFixedWidth(280)
        self.name_edit.setValidator(name_validator(self))
        self.name_edit.textEdited.connect(self._on_name)
        if self.session.saved_name and is_default(self.session.saved_name):
            self.name_edit.setEnabled(False)
            self.name_edit.setToolTip(tr("OpenLP's default theme cannot get another name."))
        top.addWidget(self.name_edit)
        top.addStretch()
        top.addWidget(QtWidgets.QLabel(tr('Preview with:')))
        self.sample_box = QtWidgets.QComboBox()
        for key, name in get_samples():
            if key in (SONG, BIBLE, LONG_BIBLE, LIVE):
                self.sample_box.addItem(name, key)
        self.sample_box.activated.connect(self._show_sample)
        top.addWidget(self.sample_box)
        top.addSpacing(12)
        self.mode_switch = make_switch(self, CANVAS)
        self.mode_switch.chosen.connect(self._on_mode)
        top.addWidget(self.mode_switch)
        layout.addLayout(top)
        layout.addWidget(self._make_toolbar())
        self.splitter = QtWidgets.QSplitter()
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._make_part_list())
        self.splitter.addWidget(self._make_canvas())
        self.splitter.addWidget(self._make_panels())
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([150, 800, 330])
        layout.addWidget(self.splitter, 1)
        layout.addWidget(self.make_button_box(tr('Save, and go on. OpenLP uses it for what is shown after that.')))
        self.restore_size()

    def _make_toolbar(self):
        """
        Create the toolbar, with the layouts and the looks of other themes.
        """
        bar = self.make_toolbar()
        action = bar.add_toolbar_action('add', text=tr('Add'), icon=icon('add'),
                                        tooltip=tr('Add an area: a text with data such as the Bible reference, a '
                                                   'clock, a picture or a shape.'))
        self.add_menu = QtWidgets.QMenu(self)
        for icon_name, name, make in new_blocks(*screen_size(), self.design['font_footer_name']):
            self.add_menu.addAction(icon(icon_name), name, lambda make=make: self._on_add(make()))
        action.setMenu(self.add_menu)
        bar.widgetForAction(action).setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_tool('duplicate', tr('Duplicate'), self.duplicate, 'Ctrl+D')
        self.add_tool('delete', tr('Delete'), self.delete, 'Del')
        self.add_tool('front', tr('Bring Forward'), lambda: self.move_layer(1), 'Ctrl+]')
        self.add_tool('back', tr('Send Backward, also behind the main text'), lambda: self.move_layer(-1), 'Ctrl+[')
        bar.addSeparator()
        for name, icon_name, text, tooltip in (
                ('full', 'full', tr('Full Screen'), tr("Both texts at OpenLP's default place.")),
                ('margins', 'landscape', tr('Margins'), tr('Both texts with space around them.')),
                ('third', 'lower_third', tr('Lower Third'), tr('Both texts at the bottom of the screen.')),
                ('left', 'left_half', tr('Left Half'), tr('Both texts on the left.')),
                ('right', 'right_half', tr('Right Half'), tr('Both texts on the right.'))):
            action = bar.add_toolbar_action('layout_' + name, text=text, icon=icon(icon_name), tooltip=tooltip)
            action.triggered.connect(lambda _, name=name: self.edit(make_layout(name)))
        bar.addSeparator()
        action = bar.add_toolbar_action('copy_look', text=tr('Copy Look From'), icon=icon('copy'),
                                        tooltip=tr('Take the fonts, background and transition of another theme.'))
        self.look_menu = QtWidgets.QMenu(self)
        self.look_menu.aboutToShow.connect(self._fill_look_menu)
        action.setMenu(self.look_menu)
        bar.widgetForAction(action).setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_snap_tool(tr('Snap to the grid and to the other text (hold Alt to turn it off for a moment).'))
        return bar

    def _make_part_list(self):
        """
        Create the list with the parts of a theme.
        """
        left = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(left)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QtWidgets.QLabel(tr('Parts, the front one first:')))
        self.part_list = QtWidgets.QListWidget()
        self.part_list.setIconSize(QtCore.QSize(18, 18))
        self.part_list.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed |
                                       QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked)
        self.part_list.currentItemChanged.connect(self._on_list_selected)
        self.part_list.itemChanged.connect(self._on_renamed)
        layout.addWidget(self.part_list)
        return left

    def _make_canvas(self):
        """
        Create the canvas, with whether the text fits below it.
        """
        middle = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(middle)
        layout.setContentsMargins(0, 0, 0, 0)
        self.canvas = ThemeCanvas(self)
        self.canvas.setMinimumWidth(320)
        self.canvas.bridge.was_selected.connect(lambda area: self.select(area or BACKGROUND))
        self.canvas.bridge.was_placed.connect(self._on_placed)
        self.canvas.bridge.was_opened.connect(self._on_opened)
        self.canvas.measured.connect(self._on_measured)
        layout.addWidget(self.canvas, 1)
        row = QtWidgets.QHBoxLayout()
        self.fit_icon, self.fit_label = QtWidgets.QLabel(), QtWidgets.QLabel()
        row.addWidget(self.fit_icon)
        row.addWidget(self.fit_label, 1)
        layout.addLayout(row)
        return middle

    def _make_panels(self):
        """
        Create the settings of each part.
        """
        self.panels = QtWidgets.QStackedWidget()
        self.panels.setMinimumWidth(320)
        self.area_panels = {area: AreaPanel(area) for area in AREAS}
        for area, panel in self.area_panels.items():
            panel.default_place_wanted.connect(lambda is_wanted, area=area: self._on_default_place(area, is_wanted))
            panel.place_edited.connect(lambda *place, area=area: self._on_place_edited(area, place))
            panel.font_wanted.connect(lambda area=area: self._copy_font(area))
        self.background_panel = BackgroundPanel()
        self.transition_panel = TransitionPanel()
        self.transition_panel.play_wanted.connect(self.canvas.play)
        self.part_panels = {**self.area_panels, BACKGROUND: self.background_panel, TRANSITION: self.transition_panel}
        for panel in self.part_panels.values():
            panel.edited.connect(self.edit)
            self.panels.addWidget(panel)
        self.block_panel = BlockPanel(no_colors, KINDS, DATA, in_pixels=True)
        self.block_panel.selector_button.hide()
        self.block_panel.image_wanted.connect(self.choose_picture)
        self.connect_block_panel(self.block_panel)
        self.panels.addWidget(self.block_panel)
        return self.panels

    # ---- The design --------------------------------------------------------------------------------------------------

    @property
    def design_name(self):
        """
        What the title of the window says.
        """
        return self.design['theme_name']

    def show_design(self):
        """
        Show the design on the canvas.
        """
        self.canvas.show_design(self.design)

    def show_all(self):
        """
        Show the design after it was replaced by another one.
        """
        self.name_edit.setText(self.design['theme_name'])
        self.show_design()
        self._fill_list()
        self.select(self.part if self.part in self.part_panels or self.block() else MAIN)
        self._load_panels()
        self.update_actions()

    def _load_panels(self):
        """
        Show the settings in the panels.
        """
        for panel in self.part_panels.values():
            panel.load(self.design)

    def select(self, part):
        """
        :param part: One of MAIN, FOOTER, BACKGROUND and TRANSITION, or the ID of a block.
        """
        self.part = part
        self._is_filling = True
        for row in range(self.part_list.count()):
            if self.part_list.item(row).data(USER_ROLE) == part:
                self.part_list.setCurrentRow(row)
        self._is_filling = False
        if self.block():
            self.load_block()
        self.panels.setCurrentWidget(self.block_panel if self.block() else self.part_panels[part])
        self.canvas.select(part if part in AREAS or self.block() else '')
        self.update_actions()

    def edit(self, settings):
        """
        Change settings of the design.

        :param dict settings: Their names and new values.
        """
        self.design.update(settings)
        self.changed(tuple(settings))
        self._load_panels()

    def _on_name(self, text):
        """
        The theme got another name.
        """
        self.design['theme_name'] = text
        self.changed('name')

    def _on_placed(self, area, x, y, width, height):
        """
        An area or a block was moved or resized on the canvas.
        """
        block = self.block(area)
        if block:
            block.update(x=x, y=y, w=max(4, width), h=max(2, height))
            self.changed((area, 'place'))
            self.load_block()
            return
        self.edit(make_place(area, x, y, width, height))

    def _on_place_edited(self, area, place):
        """
        Numbers of the place of an area were changed. Those that are None stay.
        """
        old = get_place(self.design, area)
        self.edit(make_place(area, *(before if value is None else value for before, value in zip(old, place))))

    def _on_default_place(self, area, is_wanted):
        """
        The place of an area is left to OpenLP, or not any more.
        """
        self.edit(default_place(area) if is_wanted else make_place(area, *get_place(self.design, area)))

    def _copy_font(self, area):
        """
        Give an area the font of the other one.
        """
        other = FOOTER if area == MAIN else MAIN
        self.edit({f'font_{area}_name': self.design[f'font_{other}_name']})

    def _fill_look_menu(self):
        """
        Offer the themes there are now.
        """
        manager = Registry().get('theme_manager')
        self.look_menu.clear()
        for name in manager.get_theme_names():
            if name != self.session.saved_name:
                action = self.look_menu.addAction(name.replace('&', '&&'))
                action.triggered.connect(lambda _, name=name: self.edit(
                    get_look(to_design(manager.get_theme_data(name)))))
        self.look_menu.setEnabled(bool(self.look_menu.actions()))

    # ---- Blocks ------------------------------------------------------------------------------------------------------

    @property
    def blocks(self):
        """
        The blocks of the theme, the last one in front.
        """
        return self.design[BLOCKS]

    @property
    def selected(self):
        """
        The ID of the selected block, or the part of the theme that is.
        """
        return self.part

    @property
    def screen_size(self):
        """
        The width and height that places are in.
        """
        return screen_size()

    def _fill_list(self):
        """
        Show the parts in the list, the front one first.
        """
        self._is_filling = True
        self.part_list.clear()

        def add(part, icon_name, text):
            """
            Add a part. Only blocks can get another name.
            """
            item = QtWidgets.QListWidgetItem(icon(icon_name), text)
            item.setData(USER_ROLE, part)
            if part not in self.part_panels:
                item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsEditable)
            self.part_list.addItem(item)
        front, behind = ([block for block in reversed(self.blocks) if block['behind'] == is_behind]
                         for is_behind in (False, True))
        for block in front:
            add(block['id'], block['type'], block['name'])
        add(MAIN, 'slide', tr('Main Text'))
        add(FOOTER, 'footer', tr('Footer'))
        for block in behind:
            add(block['id'], block['type'], block['name'])
        add(BACKGROUND, 'background', tr('Background'))
        add(TRANSITION, 'transition', tr('Transition'))
        self._is_filling = False

    def _on_list_selected(self, item):
        """
        A part was selected in the list.
        """
        if item and not self._is_filling:
            self.select(item.data(USER_ROLE))

    def _on_renamed(self, item):
        """
        A block got another name in the list.
        """
        block = self.block(item.data(USER_ROLE))
        if not self._is_filling and block:
            block['name'] = item.text()[:100]
            self.changed()

    def _on_opened(self, part):
        """
        Something was double-clicked on the canvas.
        """
        block = self.block(part)
        if not block:
            self.area_panels[part].setCurrentIndex(0)
        elif block['type'] == 'text':
            self.activateWindow()
            self.block_panel.edit_text()
        elif block['type'] == 'image':
            self.choose_picture()

    def _on_add(self, block):
        """
        Add a block from the menu. One for a picture is only added when a picture is chosen.
        """
        if block['type'] != 'image':
            self.add_block(block)
            return
        path = self._ask_picture()
        if path:
            self.set_picture(path, block)

    def _ask_picture(self):
        """
        Let the user choose a file with a picture.

        :return: Its path, or None.
        """
        patterns = ' '.join('*' + suffix for suffix in image_suffixes())
        path = QtWidgets.QFileDialog.getOpenFileName(self, tr('Choose Picture'), '',
                                                     f'{tr("Pictures")} ({patterns})')[0]
        return Path(path) if path else None

    def choose_picture(self):
        """
        Let the user choose another picture for the selected block.
        """
        path = self._ask_picture() if self.block() else None
        if path:
            self.set_picture(path)

    def set_picture(self, path, new_block=None):
        """
        Show a picture in a block, and keep it in the theme.

        :param Path path: The file.
        :param new_block: A block to add for it, in the shape of the picture. Otherwise it is for the selected block.
        """
        try:
            picture, (width, height) = read_picture(path)
        except (OSError, PictureError) as error:
            critical_error_message_box(message=tr('The picture could not be added.') + '\n\n' + str(error), parent=self)
            return
        if picture['name'] not in [other['name'] for other in self.design[PICTURES]]:
            self.design[PICTURES] = [*self.design[PICTURES], picture]
        block = new_block or self.block()
        block['options']['file'] = picture['name']
        if new_block:
            scale = min(block['w'] / width, block['h'] / height)
            right = block['x'] + block['w']
            block.update(w=max(4, round(width * scale)), h=max(2, round(height * scale)))
            block['x'] = right - block['w']
            self.add_block(block)
        else:
            self.changed()

    def add_block(self, block):
        """
        Add a block in front of the others, or of those behind the text.
        """
        self.design[BLOCKS] = clean_blocks([*self.blocks, block])
        self.part = block['id']
        self.changed()
        self._fill_list()
        self.select(block['id'])
        self.block_panel.setCurrentIndex(1 if block['type'] == 'shape' else 0)

    def load_block(self):
        """
        Show the settings of the selected block.
        """
        self.block_panel.load(self.block(), self.screen_size)

    def after_delete(self):
        """
        Show that a block is gone.
        """
        self.part = MAIN
        self.changed()
        self._fill_list()
        self.select(MAIN)

    def move_layer(self, by):
        """
        Put the block in front of the next one (1), or behind the one before it (-1). OpenLP's own texts count as one.
        """
        block = self.block()
        if not block:
            return
        text = None
        order = [other for other in self.blocks if other['behind']] + [text] + \
            [other for other in self.blocks if not other['behind']]
        index = order.index(block)
        order.insert(max(0, index + by), order.pop(index))
        block['behind'] = order.index(block) < order.index(text)
        self.design[BLOCKS] = [other for other in order if other]
        self.changed()
        self._fill_list()
        self.select(block['id'])

    def update_actions(self):
        """
        Turn on what is possible with the selected block.
        """
        super().update_actions()
        for name in ('duplicate', 'delete', 'front', 'back'):
            self.toolbar.actions[name].setEnabled(bool(self.block()))

    # ---- The preview -------------------------------------------------------------------------------------------------

    def _show_sample(self):
        """
        Show the chosen sample on the canvas.
        """
        self.canvas.show_sample(self.sample_box.currentData())

    def _on_measured(self, fits, lines):
        """
        Tell whether the text fits.
        """
        self.fit_icon.setPixmap(icon('fits' if fits else 'warning').pixmap(16, 16))
        text = tr('This text fits on one slide.') if fits else \
            tr('This text is too long for one slide. OpenLP puts the rest on the next one.')
        self.fit_label.setText(f'{text} {tr("Lines that fit: {lines}").format(lines=lines)}')

    # ---- Saving and closing ------------------------------------------------------------------------------------------

    def save(self):
        """
        Save the theme in OpenLP.

        :return: Whether that worked.
        """
        self.session.design = self.design
        if not self.session.save(self, self.history):
            self.name_edit.setFocus()
            return False
        self.name_edit.setText(self.design['theme_name'])
        self.mark_saved()
        self.session.saved = self.saved
        return True

    def _on_mode(self, mode):
        """
        Go on in OpenLP's own wizard, with the changes that are not saved yet.
        """
        if mode == WIZARD:
            self.wants_wizard = True
            self.session.design = self.design
            self.done(QtWidgets.QDialog.DialogCode.Rejected)
