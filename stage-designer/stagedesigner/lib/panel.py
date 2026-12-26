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
The settings next to the canvas: of the selected block, or of the whole stage when none is selected.
"""
from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import translate

from .design import DATA_NAMES, SIZES, new_id
from .fields import CheckField, ChoiceField, ColorField, FontField, GroupField, IconChoiceField, NumberField, \
    PercentField, ToggleField
from .icons import icon
from .richtext import RichTextEdit, data_title


def tr(text):
    """
    Translate a text of the plugin.
    """
    return translate('StageDesignerPlugin', text)


def scrolling(widget):
    """
    The widget in an area that scrolls when the window is too low for it.
    """
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(widget)
    return area


class StagePanel(QtWidgets.QWidget):
    """
    The settings of the whole stage.
    """
    # The name of the setting in the design, and its value
    edited = QtCore.pyqtSignal(str, object)

    def __init__(self, get_colors):
        """
        :param get_colors: Returns the colours of the stage, as in the design.
        """
        super().__init__()
        self.colors = []
        self.background = {}
        layout = QtWidgets.QVBoxLayout(self)
        group = QtWidgets.QGroupBox(tr('Background'))
        form = QtWidgets.QFormLayout(group)
        self.color = ColorField(get_colors)
        self.color.edited.connect(lambda value: self._edit_background('color', value))
        form.addRow(tr('Colour:'), self.color)
        self.opacity = NumberField(0, 100, ' %')
        self.opacity.setToolTip(tr('0 % is transparent, for a stream in OBS.'))
        self.opacity.edited.connect(lambda value: self._edit_background('opacity', value))
        form.addRow(tr('Opacity:'), self.opacity)
        layout.addWidget(group)
        group = QtWidgets.QGroupBox(tr('Behaviour'))
        form = QtWidgets.QFormLayout(group)
        self.hide = CheckField(tr('Hide when the screen is hidden'))
        self.hide.setToolTip(tr('When the screen is black, or shows the theme or the desktop.'))
        self.hide.edited.connect(lambda value: self.edited.emit('hide_when_blank', value))
        form.addRow(self.hide)
        self.fade = NumberField(0, 3000, ' ms', 1000)
        self.fade.edited.connect(lambda value: self.edited.emit('fade', value))
        form.addRow(tr('Fade:'), self.fade)
        layout.addWidget(group)
        group = QtWidgets.QGroupBox(tr('Colours of This Stage'))
        group.setToolTip(tr('Changing one of these changes all blocks that use it.'))
        box = QtWidgets.QVBoxLayout(group)
        self.color_rows = QtWidgets.QVBoxLayout()
        box.addLayout(self.color_rows)
        button = QtWidgets.QPushButton(icon('add'), tr('Add Colour'))
        button.setAutoDefault(False)
        button.clicked.connect(self._add_color)
        box.addWidget(button)
        layout.addWidget(group)
        note = QtWidgets.QLabel(tr('Select a block to change how it looks.'))
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()

    def _edit_background(self, name, value):
        """
        Change one setting of the background.
        """
        self.background = dict(self.background, **{name: value})
        self.edited.emit('background', self.background)

    def load(self, design):
        """
        Show the settings of a design.
        """
        self.background = design['background']
        self.color.set_value(self.background['color'])
        self.opacity.set_value(self.background['opacity'])
        self.hide.set_value(design['hide_when_blank'])
        self.fade.set_value(design['fade'])
        if design['colors'] != self.colors:
            self.colors = [dict(color) for color in design['colors']]
            self._show_colors()

    def _show_colors(self):
        """
        Make a row for each colour.
        """
        while self.color_rows.count():
            self.color_rows.takeAt(0).widget().deleteLater()
        for index, color in enumerate(self.colors):
            row = QtWidgets.QWidget()
            layout = QtWidgets.QHBoxLayout(row)
            layout.setContentsMargins(0, 0, 0, 0)
            name = QtWidgets.QLineEdit(color['name'])
            name.setMaxLength(40)
            name.editingFinished.connect(lambda index=index, name=name: self._change(index, 'name', name.text()))
            layout.addWidget(name, 1)
            button = ColorField(lambda: [])
            button.set_value(color['color'])
            button.edited.connect(lambda value, index=index: self._change(index, 'color', value))
            layout.addWidget(button)
            remove = QtWidgets.QToolButton()
            remove.setIcon(icon('delete'))
            remove.setToolTip(tr('Remove'))
            remove.clicked.connect(lambda _, index=index: self._remove(index))
            layout.addWidget(remove)
            self.color_rows.addWidget(row)

    def _change(self, index, name, value):
        """
        Change the name or the value of a colour.
        """
        if index < len(self.colors) and value and self.colors[index][name] != value:
            self.colors[index][name] = value
            self.edited.emit('colors', [dict(color) for color in self.colors])

    def _add_color(self):
        """
        Add a colour.
        """
        self.colors.append({'id': new_id(), 'name': tr('Colour') + f' {len(self.colors) + 1}', 'color': '#2a82da'})
        self._show_colors()
        self.edited.emit('colors', [dict(color) for color in self.colors])

    def _remove(self, index):
        """
        Remove a colour.
        """
        self.colors.pop(index)
        # Not at once, as this is called by a button in the row
        QtCore.QTimer.singleShot(0, self._show_colors)
        self.edited.emit('colors', [dict(color) for color in self.colors])


class BlockPanel(QtWidgets.QTabWidget):
    """
    The settings of a block.
    """
    # The part of the block ('' for the block itself), the name of the setting, and its value
    edited = QtCore.pyqtSignal(str, str, object)
    style_copied = QtCore.pyqtSignal()
    style_pasted = QtCore.pyqtSignal()
    image_wanted = QtCore.pyqtSignal()
    selector_copied = QtCore.pyqtSignal()
    # 'center_h', 'center_v' or 'fill_width'
    placed = QtCore.pyqtSignal(str)

    def __init__(self, get_colors):
        """
        :param get_colors: Returns the colours of the stage, as in the design.
        """
        super().__init__()
        self.get_colors = get_colors
        self.fields = {}
        self.setUsesScrollButtons(False)
        self.content_tab = scrolling(self._make_content_tab())
        self.style_tab = scrolling(self._make_style_tab())
        self.layout_tab = scrolling(self._make_layout_tab())
        self.addTab(self.content_tab, icon('text'), tr('Content'))
        self.addTab(self.style_tab, icon('theme'), tr('Style'))
        self.addTab(self.layout_tab, icon('fill_width'), tr('Layout'))

    def _add(self, form, label, part, name, field):
        """
        Add a field for a setting to a form.
        """
        self.fields.setdefault((part, name), []).append(field)
        field.edited.connect(lambda value: self.edited.emit(part, name, value))
        if label:
            form.addRow(label, field)
        elif form is not None:
            form.addRow(field)
        return field

    def _color(self, form, label, part, name):
        """
        Add a field for a colour.
        """
        return self._add(form, label, part, name, ColorField(self.get_colors))

    # ---- The tabs ----------------------------------------------------------------------------------------------------

    def _make_content_tab(self):
        """
        Create the tab with what the block shows, and its font.
        """
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)
        self.option_groups = {}
        for kind in ('text', 'slide', 'song', 'order', 'service', 'clock', 'timer', 'message', 'image'):
            group = QtWidgets.QGroupBox()
            group.setTitle(tr('Text') if kind == 'text' else tr('Shows'))
            getattr(self, f'_make_{kind}_options')(group)
            layout.addWidget(group)
            self.option_groups[kind] = group
        self.font_group = self._make_font_group()
        layout.addWidget(self.font_group)
        self.effects_group = self._make_effects_group()
        layout.addWidget(self.effects_group)
        self.back_group = self._add(None, '', 'text', 'back_on', GroupField(tr('Background of Each Line')))
        form = QtWidgets.QFormLayout(self.back_group)
        self._color(form, tr('Colour:'), 'text', 'back')
        self._add(form, tr('Opacity:'), 'text', 'back_opacity', NumberField(0, 100, ' %'))
        layout.addWidget(self.back_group)
        layout.addStretch()
        return tab

    def _make_text_options(self, group):
        """
        The text itself, with buttons for the selected part of it.
        """
        layout = QtWidgets.QVBoxLayout(group)
        row = QtWidgets.QHBoxLayout()
        self.rich_text = RichTextEdit(self.get_colors)
        self.rich_text.setFixedHeight(96)
        self.rich_text.edited.connect(lambda runs: self.edited.emit('', 'runs', runs))
        self.fields[('', 'runs')] = [self.rich_text]
        for name, tooltip, action in (('bold', tr('Bold'), self.rich_text.toggle_bold),
                                      ('italic', tr('Italic'), self.rich_text.toggle_italic)):
            button = QtWidgets.QToolButton()
            button.setIcon(icon(name))
            button.setToolTip(tr('Of the selected text:') + f' {tooltip}.')
            button.setAutoRaise(True)
            button.clicked.connect(action)
            row.addWidget(button)
        self.run_color = ColorField(self.get_colors)
        self.run_color.setToolTip(tr('Colour of the selected text.'))
        self.run_color.edited.connect(self.rich_text.set_color)
        self.run_color.set_value('#ffffff')
        row.addWidget(self.run_color, 1)
        reset = QtWidgets.QToolButton()
        reset.setIcon(icon('reset'))
        reset.setToolTip(tr('Give the selected text the colour of the block.'))
        reset.setAutoRaise(True)
        reset.clicked.connect(lambda: self.rich_text.set_color(None))
        row.addWidget(reset)
        layout.addLayout(row)
        layout.addWidget(self.rich_text)
        button = QtWidgets.QPushButton(icon('add'), tr('Insert Data'))
        button.setAutoDefault(False)
        menu = QtWidgets.QMenu(button)
        for name in DATA_NAMES:
            menu.addAction(data_title(name), lambda name=name: self.rich_text.insert_data(name))
        button.setMenu(menu)
        self.insert_menu = menu
        layout.addWidget(button)

    def _make_slide_options(self, group):
        """
        Which slide, and which lines of it.
        """
        form = QtWidgets.QFormLayout(group)
        self._add(form, tr('Slide:'), 'options', 'which', ChoiceField([
            ('current', tr('Current')), ('next', tr('Next')), ('previous', tr('Previous'))]))
        self._add(form, tr('Lines:'), 'options', 'part', ChoiceField([
            ('all', tr('All')), ('first', tr('Only the First')), ('last', tr('Only the Last'))]))
        self._add(form, '', 'options', 'whole', CheckField(tr('Whole verse, when it has several slides')))
        self._add(form, '', 'options', 'pairs', CheckField(tr('Put two lines on one')))
        self._add(form, '', 'options', 'number', CheckField(tr('Number of a Bible verse')))
        self._add(form, '', 'options', 'chords', CheckField(tr('Chords')))
        self.chord_fields = {'slide': self._color(form, tr('Chord colour:'), 'options', 'chord_color')}

    def _make_song_options(self, group):
        """
        How the whole song is shown.
        """
        form = QtWidgets.QFormLayout(group)
        self._color(form, tr('Current part:'), 'options', 'current_color')
        self._color(form, tr('Verse names:'), 'options', 'tag_color')
        self._add(form, '', 'options', 'repeats', CheckField(tr('Repeat the parts that are sung again')))
        self._add(form, '', 'options', 'chords', CheckField(tr('Chords')))
        self.chord_fields['song'] = self._color(form, tr('Chord colour:'), 'options', 'chord_color')

    def _make_order_options(self, group):
        """
        How the verse order is shown.
        """
        self._color(QtWidgets.QFormLayout(group), tr('Current verse:'), 'options', 'current_color')

    def _make_service_options(self, group):
        """
        How the service is shown.
        """
        self._color(QtWidgets.QFormLayout(group), tr('Current item:'), 'options', 'current_color')

    def _make_clock_options(self, group):
        """
        How the time is shown.
        """
        form = QtWidgets.QFormLayout(group)
        self._add(form, tr('Format:'), 'options', 'clock', ChoiceField([
            ('auto', tr('As Set in OpenLP')), ('24', '15:30'), ('12', '3:30')]))
        self._add(form, '', 'options', 'seconds', CheckField(tr('Seconds')))

    def _make_timer_options(self, group):
        """
        When the timer warns.
        """
        form = QtWidgets.QFormLayout(group)
        self._add(form, tr('Warn in the last:'), 'options', 'warn', NumberField(0, 3600, ' s', 600))
        self._color(form, tr('Warning:'), 'options', 'warn_color')
        note = QtWidgets.QLabel(tr('Start it in Tools > Stage Control.'))
        note.setWordWrap(True)
        form.addRow(note)

    def _make_message_options(self, group):
        """
        How the message is shown.
        """
        form = QtWidgets.QFormLayout(group)
        self._add(form, '', 'options', 'flash', CheckField(tr('Flash')))
        note = QtWidgets.QLabel(tr('Send it in Tools > Stage Control. Without a message, this block is hidden.'))
        note.setWordWrap(True)
        form.addRow(note)

    def _make_image_options(self, group):
        """
        Which picture, and how it fits.
        """
        form = QtWidgets.QFormLayout(group)
        button = QtWidgets.QPushButton(icon('open'), tr('Choose Picture...'))
        button.setAutoDefault(False)
        button.clicked.connect(self.image_wanted.emit)
        form.addRow(button)
        self._add(form, tr('Size:'), 'options', 'fit', ChoiceField([
            ('contain', tr('Fit in the Block')), ('cover', tr('Fill the Block')), ('fill', tr('Stretch'))]))

    def _make_font_group(self):
        """
        The settings of the font.
        """
        group = QtWidgets.QGroupBox(tr('Font'))
        form = QtWidgets.QFormLayout(group)
        self._add(form, tr('Font:'), 'text', 'font', FontField())
        self._add(form, tr('Size:'), 'text', 'size', NumberField(8, 800, ' px', 300))
        self._color(form, tr('Colour:'), 'text', 'color')
        row = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for name, field in (('bold', ToggleField('bold', tr('Bold'))), ('italic', ToggleField('italic', tr('Italic'))),
                            ('caps', ToggleField('caps', tr('Capitals')))):
            layout.addWidget(self._add(None, '', 'text', name, field))
        layout.addStretch()
        form.addRow(tr('Style:'), row)
        row = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._add(None, '', 'text', 'align', IconChoiceField([
            ('left', 'align_left', tr('Left')), ('center', 'align_center', tr('Centre')),
            ('right', 'align_right', tr('Right')), ('justify', 'align_justify', tr('Justify'))])))
        layout.addWidget(self._add(None, '', 'text', 'valign', IconChoiceField([
            ('top', 'top', tr('Top')), ('middle', 'middle', tr('Middle')), ('bottom', 'bottom', tr('Bottom'))])))
        form.addRow(tr('Align:'), row)
        self._add(form, tr('Line height:'), 'text', 'line_height', NumberField(80, 300, ' %'))
        self._add(form, '', 'text', 'fit', CheckField(tr('Shrink text to fit')))
        return group

    def _make_effects_group(self):
        """
        The outline and the shadow of the text.
        """
        group = QtWidgets.QGroupBox(tr('Text Effects'))
        form = QtWidgets.QFormLayout(group)
        self._add(form, tr('Outline:'), 'text', 'outline', NumberField(0, 30, ' px'))
        self._color(form, tr('Colour:'), 'text', 'outline_color')
        self._add(form, tr('Shadow:'), 'text', 'shadow', NumberField(0, 60, ' px'))
        return group

    def _make_style_tab(self):
        """
        Create the tab with the look of the block itself.
        """
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)
        form = QtWidgets.QFormLayout()
        self._add(form, tr('Shape:'), 'style', 'shape', ChoiceField([
            ('rectangle', tr('Rectangle')), ('ellipse', tr('Ellipse'))]))
        layout.addLayout(form)
        fill = self._add(None, '', 'style', 'fill_on', GroupField(tr('Fill')))
        form = QtWidgets.QFormLayout(fill)
        self._color(form, tr('Colour:'), 'style', 'fill')
        self._add(form, tr('Opacity:'), 'style', 'fill_opacity', NumberField(0, 100, ' %'))
        self._add(form, '', 'style', 'gradient', CheckField(tr('Gradient')))
        self.gradient_fields = [self._color(form, tr('To colour:'), 'style', 'fill2'),
                                self._add(form, tr('Opacity:'), 'style', 'fill2_opacity', NumberField(0, 100, ' %')),
                                self._add(form, tr('Direction:'), 'style', 'angle', NumberField(0, 360, '\u00b0'))]
        self.fill_form = form
        layout.addWidget(fill)
        border = QtWidgets.QGroupBox(tr('Border'))
        form = QtWidgets.QFormLayout(border)
        self._add(form, tr('Width:'), 'style', 'border', NumberField(0, 60, ' px', 30))
        self._color(form, tr('Colour:'), 'style', 'border_color')
        self._add(form, tr('Corners:'), 'style', 'radius', NumberField(0, 500, ' px', 150))
        layout.addWidget(border)
        whole = QtWidgets.QGroupBox(tr('Whole Block'))
        form = QtWidgets.QFormLayout(whole)
        self._add(form, tr('Opacity:'), 'style', 'opacity', NumberField(0, 100, ' %'))
        self._add(form, tr('Shadow:'), 'style', 'shadow', NumberField(0, 120, ' px'))
        self._add(form, tr('Inner space:'), 'style', 'padding', NumberField(0, 200, ' px', 100))
        layout.addWidget(whole)
        row = QtWidgets.QHBoxLayout()
        for text, icon_name, signal in ((tr('Copy Style'), 'copy', self.style_copied),
                                        (tr('Paste Style'), 'paste', self.style_pasted)):
            button = QtWidgets.QPushButton(icon(icon_name), text)
            button.setAutoDefault(False)
            button.clicked.connect(signal.emit)
            row.addWidget(button)
        layout.addLayout(row)
        button = QtWidgets.QPushButton(icon('code'), tr('Copy CSS Selector'))
        button.setAutoDefault(False)
        button.setToolTip(tr('For your own CSS for this block, in the custom.css of the code editor.'))
        button.clicked.connect(self.selector_copied.emit)
        layout.addWidget(button)
        layout.addStretch()
        return tab

    def _make_layout_tab(self):
        """
        Create the tab with the place of the block, and what it is shown for.
        """
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)
        group = QtWidgets.QGroupBox(tr('Position'))
        form = QtWidgets.QFormLayout(group)
        for name, label in (('x', tr('Left:')), ('y', tr('Top:')), ('w', tr('Width:')), ('h', tr('Height:'))):
            self._add(form, label, '', name, PercentField())
        row = QtWidgets.QHBoxLayout()
        for name, tooltip in (('center_h', tr('In the middle of the width.')),
                              ('center_v', tr('In the middle of the height.')),
                              ('fill_width', tr('As wide as the screen.'))):
            button = QtWidgets.QToolButton()
            button.setIcon(icon(name))
            button.setToolTip(tooltip)
            button.clicked.connect(lambda _, name=name: self.placed.emit(name))
            row.addWidget(button)
        row.addStretch()
        form.addRow(row)
        layout.addWidget(group)
        group = QtWidgets.QGroupBox(tr('Show For'))
        form = QtWidgets.QFormLayout(group)
        self._add(form, '', 'show', 'songs', CheckField(tr('Songs')))
        self._add(form, '', 'show', 'bibles', CheckField(tr('Bibles')))
        self._add(form, '', 'show', 'other', CheckField(tr('Everything else')))
        layout.addWidget(group)
        self.hide_empty = self._add(None, '', '', 'hide_empty', CheckField(tr('Hide when there is nothing to show')))
        layout.addWidget(self.hide_empty)
        layout.addStretch()
        return tab

    # ---- Showing a block ---------------------------------------------------------------------------------------------

    def load(self, block, shape):
        """
        :param dict block: The block to show the settings of.
        :param shape: LANDSCAPE or PORTRAIT.
        """
        for (part, name), fields in self.fields.items():
            values = block.get(part, {}) if part else block
            if name not in values:
                continue
            for field in fields:
                if isinstance(field, PercentField):
                    field.whole = SIZES[shape][0 if name in 'xw' else 1]
                field.set_value(values[name])
        kind = block['type']
        for name, group in self.option_groups.items():
            group.setVisible(name == kind)
        is_text = 'text' in block
        for group in (self.font_group, self.effects_group):
            group.setVisible(is_text)
        has_lines = kind in ('text', 'clock', 'timer', 'message') or \
            (kind == 'slide' and not block['options']['chords'])
        self.back_group.setVisible(has_lines)
        self.setTabVisible(self.indexOf(self.content_tab), is_text or kind == 'image')
        for field in self.gradient_fields:
            field.setVisible(block['style']['gradient'])
            self.fill_form.labelForField(field).setVisible(block['style']['gradient'])
        for name in ('slide', 'song'):
            form = self.option_groups[name].layout()
            field = self.chord_fields[name]
            field.setVisible(bool(block['options'].get('chords')))
            form.labelForField(field).setVisible(bool(block['options'].get('chords')))
        self.hide_empty.setVisible(is_text)

    def edit_text(self):
        """
        Go to the text of a block with its own text.
        """
        self.setCurrentWidget(self.content_tab)
        self.rich_text.setFocus()
        self.rich_text.moveCursor(QtGui.QTextCursor.MoveOperation.End)
