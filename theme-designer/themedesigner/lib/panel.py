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
The settings next to the canvas: of the text of an area, the background, or the transition.
"""
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.i18n import UiStrings
from openlp.core.lib.theme import HorizontalType, TransitionDirection, TransitionSpeed, TransitionType, VerticalType
from openlp.core.lib.ui import critical_error_message_box
from openlp.core.ui.media import VIDEO_EXT
from openlp.core.ui.media.vlcplayer import get_vlc

from .blocks import HIDE_FOOTER
from .common.designer import picture_list, scrolling
from .common.fields import CheckField, ChoiceField, ColorField, FontField, GroupField, IconChoiceField, NumberField, \
    ToggleField
from .common.icons import icon
from .common.library import IMAGE, VIDEO, has_library, list_library
from .themes import FILE_KINDS, GRADIENT, MAIN, PLACE, SOLID, STREAM, TRANSPARENT, USER_ROLE, get_place, \
    screen_size, tr, used_files

PICTURE_SIZE = 124, 70


def image_suffixes():
    """
    The images Qt can show, such as '.jpg'.
    """
    return ['.' + bytes(suffix).decode().lower() for suffix in QtGui.QImageReader.supportedImageFormats()]


def suffixes_of(kind):
    """
    The files that can be a background.

    :param kind: IMAGE or VIDEO
    """
    return image_suffixes() if kind == IMAGE else [pattern.lstrip('*').lower() for pattern in VIDEO_EXT]


def add_file(files, kind, path, picture=None):
    """
    Add an image or video to a list of pictures.

    :param picture: A small picture of it, if there is one.
    """
    pixmap = QtGui.QPixmap(str(picture or path)) if kind == IMAGE else QtGui.QPixmap()
    if pixmap.isNull():
        shown = icon('video' if kind == VIDEO else 'image')
    else:
        pixmap = pixmap.scaled(*PICTURE_SIZE, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                               QtCore.Qt.TransformationMode.SmoothTransformation)
        shown = QtGui.QIcon(pixmap)
        # Else the picture is coloured when it is selected
        shown.addPixmap(pixmap, QtGui.QIcon.Mode.Selected)
    item = QtWidgets.QListWidgetItem(shown, path.stem)
    item.setData(USER_ROLE, str(path))
    item.setToolTip(str(path))
    files.addItem(item)


class LibraryDialog(QtWidgets.QDialog):
    """
    Lets the user choose an image or video from OpenLP's own libraries.
    """
    def __init__(self, parent, kind):
        """
        :param kind: IMAGE or VIDEO
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle(tr("Images in OpenLP's Library") if kind == IMAGE else tr("Videos in OpenLP's Library"))
        self.resize(640, 420)
        layout = QtWidgets.QVBoxLayout(self)
        self.files = picture_list(*PICTURE_SIZE)
        for file in list_library(kind, suffixes_of(kind)):
            add_file(self.files, kind, file.path, file.picture)
        self.files.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.files)
        if not self.files.count():
            layout.addWidget(QtWidgets.QLabel(tr('There is nothing in this library yet.')))
        buttons = QtWidgets.QDialogButtonBox.StandardButton
        self.button_box = QtWidgets.QDialogButtonBox(buttons.Ok | buttons.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        self.files.itemSelectionChanged.connect(self._update)
        self._update()

    def _update(self):
        """
        Something has to be chosen.
        """
        self.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.path))

    @property
    def path(self):
        """
        The chosen file, or None.
        """
        items = self.files.selectedItems()
        return Path(items[0].data(USER_ROLE)) if items else None


class Fields:
    """
    The fields of a panel that show one setting of a design each. The panel has an ``edited`` signal, with a dictionary
    of the settings that were changed.
    """
    def __init__(self):
        """
        Without fields yet.
        """
        super().__init__()
        self.fields = {}

    def add(self, form, label, name, field, show=None, read=None):
        """
        Add a field for a setting.

        :param form: The layout to add it to, or None.
        :param label: The text before it, or '' for none.
        :param name: The name of the setting.
        :param show: Makes what the field shows from the setting.
        :param read: Makes the setting from what the field shows.
        """
        self.fields[name] = field, show or (lambda value: value)
        field.edited.connect(lambda value: self.edited.emit({name: read(value) if read else value}))
        if form is not None:
            form.addRow(*([label, field] if label else [field]))
        return field

    def load(self, design):
        """
        Show the settings of a design.
        """
        for name, (field, show) in self.fields.items():
            field.set_value(show(design[name]))


def in_row(*widgets):
    """
    A widget with others next to each other.
    """
    row = QtWidgets.QWidget()
    layout = QtWidgets.QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch()
    return row


def in_group(layout, title):
    """
    Add a group with a title.

    :return: The layout for its fields.
    """
    group = QtWidgets.QGroupBox(title)
    layout.addWidget(group)
    return QtWidgets.QFormLayout(group)


def note(text):
    """
    A text that explains something.
    """
    label = QtWidgets.QLabel(text)
    label.setWordWrap(True)
    return label


def button(icon_name, text, slot):
    """
    A button that Enter does not press.
    """
    push_button = QtWidgets.QPushButton(icon(icon_name), text)
    push_button.setAutoDefault(False)
    push_button.clicked.connect(lambda: slot())
    return push_button


def no_colors():
    """
    A theme has no colours of its own to choose from.
    """
    return []


class AreaPanel(Fields, QtWidgets.QTabWidget):
    """
    The settings of the main text or the footer.
    """
    edited = QtCore.pyqtSignal(dict)
    # Whether the place is left to OpenLP
    default_place_wanted = QtCore.pyqtSignal(bool)
    # x, y, width and height, of which those that stay are None
    place_edited = QtCore.pyqtSignal(object, object, object, object)
    font_wanted = QtCore.pyqtSignal()

    def __init__(self, area):
        """
        :param area: MAIN or FOOTER
        """
        super().__init__()
        self.area = area
        self.addTab(scrolling(self._make_text_tab()), icon('text'), tr('Text'))
        self.addTab(self._make_layout_tab(), icon('fill_width'), tr('Layout'))

    def _make_text_tab(self):
        """
        Create the tab with the font and its effects.
        """
        font = f'font_{self.area}_'
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)
        form = in_group(layout, tr('Font'))
        self.add(form, tr('Font:'), font + 'name', FontField())
        self.add(form, tr('Size:'), font + 'size', NumberField(1, 999, ' pt', 150))
        self.add(form, tr('Colour:'), font + 'color', ColorField(no_colors))
        form.addRow(tr('Style:'), in_row(self.add(None, '', font + 'bold', ToggleField('bold', tr('Bold'))),
                                         self.add(None, '', font + 'italics', ToggleField('italic', tr('Italic')))))
        if self.area == MAIN:
            form.addRow(tr('Align:'), in_row(
                self.add(None, '', 'display_horizontal_align', IconChoiceField([
                    (HorizontalType.Left, 'align_left', tr('Left')),
                    (HorizontalType.Center, 'align_center', tr('Centre')),
                    (HorizontalType.Right, 'align_right', tr('Right')),
                    (HorizontalType.Justify, 'align_justify', tr('Justify'))])),
                self.add(None, '', 'display_vertical_align', IconChoiceField([
                    (VerticalType.Top, 'top', tr('Top')), (VerticalType.Middle, 'middle', tr('Middle')),
                    (VerticalType.Bottom, 'bottom', tr('Bottom'))]))))
        form = in_group(layout, tr('Spacing'))
        # OpenLP has what is added to the usual height
        self.add(form, tr('Line height:'), font + 'line_adjustment', NumberField(10, 350, ' %', 250),
                 lambda value: value + 100, lambda value: value - 100)
        # OpenLP's wizard also has decimals here
        self.add(form, tr('Letters:'), font + 'letter_adjustment', NumberField(-50, 250, ' px', 50, decimals=2))
        if self.area == MAIN:
            for name, title, high in (('outline', tr('Outline'), 20), ('shadow', tr('Shadow'), 50)):
                group = self.add(None, '', font + name, GroupField(title))
                form = QtWidgets.QFormLayout(group)
                self.add(form, tr('Colour:'), f'{font}{name}_color', ColorField(no_colors))
                self.add(form, tr('Size:'), f'{font}{name}_size', NumberField(0, high, ' pt', 20))
                layout.addWidget(group)
        else:
            self.add(None, '', HIDE_FOOTER, CheckField(tr('Hide it, as other areas show this')))
            layout.insertWidget(0, self.fields[HIDE_FOOTER][0])
            layout.addWidget(note(tr('OpenLP always shows the footer on the left, without an outline or shadow.')))
        text = tr('Same Font as Footer') if self.area == MAIN else tr('Same Font as Main Text')
        layout.addWidget(button('copy', text, self.font_wanted.emit))
        layout.addStretch()
        return tab

    def _make_layout_tab(self):
        """
        Create the tab with the place of the area.
        """
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)
        form = in_group(layout, tr('Position'))
        self.default_place = CheckField(tr("OpenLP's default place"))
        self.default_place.edited.connect(self.default_place_wanted.emit)
        form.addRow(self.default_place)
        width, height = screen_size()
        self.place_fields = []
        for index, (label, high) in enumerate(((tr('Left:'), width), (tr('Top:'), height), (tr('Width:'), width),
                                               (tr('Height:'), height))):
            field = NumberField(0, high, ' px')
            field.edited.connect(lambda value, index=index: self._on_place(index, value))
            form.addRow(label, field)
            self.place_fields.append(field)
        tools = []
        for icon_name, tooltip, slot in (
                ('center_h', tr('In the middle of the width.'), lambda: self._center(0, width)),
                ('center_v', tr('In the middle of the height.'), lambda: self._center(1, height)),
                ('fill_width', tr('As wide as the screen.'), lambda: self.place_edited.emit(0, None, width, None))):
            tool = QtWidgets.QToolButton()
            tool.setIcon(icon(icon_name))
            tool.setToolTip(tooltip)
            tool.clicked.connect(lambda _, slot=slot: slot())
            tools.append(tool)
        form.addRow(in_row(*tools))
        layout.addWidget(note(tr('In pixels of your screen, which is {width} x {height}.').format(
            width=width, height=height)))
        layout.addStretch()
        return tab

    def _on_place(self, index, value):
        """
        One of the numbers of the place was changed.
        """
        place = [None] * len(PLACE)
        place[index] = value
        self.place_edited.emit(*place)

    def _center(self, index, whole):
        """
        Put the area in the middle.

        :param index: 0 for the width, 1 for the height.
        :param whole: The width or height of the screen.
        """
        self._on_place(index, (whole - self.place_fields[index + 2].spin.value()) // 2)

    def load(self, design):
        """
        Show the settings of a design.
        """
        super().load(design)
        self.default_place.set_value(not design[f'font_{self.area}_override'])
        for field, value in zip(self.place_fields, get_place(design, self.area)):
            field.set_value(value)


class BackgroundPanel(Fields, QtWidgets.QWidget):
    """
    The settings of the background.
    """
    edited = QtCore.pyqtSignal(dict)

    def __init__(self):
        """
        With a page for each type of background.
        """
        super().__init__()
        self.design = {}
        # The file or stream that each type had last, for when the user goes back to it
        self.chosen = {}
        self.file_lists = {}
        # Of the pages of videos and streams, which have the same setting
        self.border_fields = {}
        layout = QtWidgets.QVBoxLayout(self)
        group = QtWidgets.QGroupBox(tr('Background'))
        grid = QtWidgets.QGridLayout(group)
        self.kind_buttons = {}
        buttons = QtWidgets.QButtonGroup(self)
        for index, (kind, name) in enumerate((
                (SOLID, tr('Colour')), (GRADIENT, tr('Gradient')), (IMAGE, tr('Image')), (VIDEO, tr('Video')),
                (TRANSPARENT, tr('Transparent')), (STREAM, tr('Live Stream')))):
            tool = QtWidgets.QToolButton()
            tool.setText(name)
            tool.setIcon(icon(kind))
            tool.setIconSize(QtCore.QSize(24, 24))
            tool.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tool.setCheckable(True)
            # The usual style hardly shows which one is on
            tool.setStyleSheet('QToolButton:checked { background: palette(highlight); border-radius: 2px; }')
            tool.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
            tool.clicked.connect(lambda _, kind=kind: self._on_kind(kind))
            buttons.addButton(tool)
            grid.addWidget(tool, index // 3, index % 3)
            self.kind_buttons[kind] = tool
        layout.addWidget(group)
        self.pages = {SOLID: self._make_color_page(), GRADIENT: self._make_gradient_page(),
                      IMAGE: self._make_file_page(IMAGE), VIDEO: self._make_file_page(VIDEO),
                      TRANSPARENT: note(tr('What is behind the text shows through, such as in a stream.')),
                      STREAM: self._make_stream_page()}
        for page in self.pages.values():
            layout.addWidget(page)
        layout.addStretch()

    def _make_color_page(self):
        """
        Create the settings of one colour.
        """
        group = QtWidgets.QGroupBox(tr('Colour'))
        self.add(QtWidgets.QFormLayout(group), tr('Colour:'), 'background_color', ColorField(no_colors))
        return group

    def _make_gradient_page(self):
        """
        Create the settings of a gradient.
        """
        group = QtWidgets.QGroupBox(tr('Gradient'))
        form = QtWidgets.QFormLayout(group)
        self.add(form, tr('From:'), 'background_start_color', ColorField(no_colors))
        self.add(form, tr('To:'), 'background_end_color', ColorField(no_colors))
        self.add(form, tr('Direction:'), 'background_direction', IconChoiceField([
            ('horizontal', 'right', tr('To the right')), ('vertical', 'down', tr('Down')),
            ('leftTop', 'down_right', tr('From the top left')), ('leftBottom', 'up_right', tr('From the bottom left')),
            ('circular', 'circular', tr('From the middle'))]))
        form.addRow(button('swap', tr('Swap Colours'), self._swap_colors))
        return group

    def _make_file_page(self, kind):
        """
        Create the list of images or videos.
        """
        group = QtWidgets.QGroupBox(tr('Image') if kind == IMAGE else tr('Video'))
        layout = QtWidgets.QVBoxLayout(group)
        layout.addWidget(QtWidgets.QLabel(tr('Used in your themes:')))
        files = picture_list(*PICTURE_SIZE)
        files.setSpacing(4)
        files.setMinimumHeight(190)
        for path in used_files(kind):
            add_file(files, kind, path)
        files.itemClicked.connect(lambda item: self.choose(kind, item.data(USER_ROLE)))
        layout.addWidget(files)
        text = tr("From OpenLP's Images...") if kind == IMAGE else tr("From OpenLP's Media...")
        library_button = button('library', text, lambda: self.choose_from_library(kind))
        library_button.setEnabled(has_library(kind))
        layout.addWidget(library_button)
        layout.addWidget(button('open', tr('Choose File...'), lambda: self.choose_file(kind)))
        if kind == VIDEO:
            layout.addLayout(self._make_border_form(tr('Colour before it plays:'), 'video'))
            layout.addWidget(note(tr('The video plays on the screen, not on this canvas.')))
        self.file_lists[kind] = files
        return group

    def _make_stream_page(self):
        """
        Create the settings of a live stream.
        """
        group = QtWidgets.QGroupBox(tr('Live Stream'))
        layout = QtWidgets.QVBoxLayout(group)
        self.stream_edit = QtWidgets.QLineEdit()
        self.stream_edit.setReadOnly(True)
        self.stream_edit.setPlaceholderText(tr('None chosen'))
        layout.addWidget(self.stream_edit)
        layout.addWidget(button('video', tr('Camera or Other Device...'), lambda: self.choose_stream(True)))
        layout.addWidget(button('stream', tr('Network Stream...'), lambda: self.choose_stream(False)))
        layout.addLayout(self._make_border_form(tr('Colour before it plays:'), 'stream'))
        layout.addWidget(note(tr('The stream plays on the screen, not on this canvas.')))
        return group

    def _make_border_form(self, label, key):
        """
        The colour that is there until something plays, which the pages of videos and streams both have.
        """
        form = QtWidgets.QFormLayout()
        field = ColorField(no_colors)
        field.edited.connect(lambda value: self.edited.emit({'background_border_color': value}))
        self.border_fields[key] = field
        form.addRow(label, field)
        return form

    def _on_kind(self, kind):
        """
        Another type of background was chosen.
        """
        settings = {'background_type': kind}
        if kind in (*FILE_KINDS, STREAM):
            settings['background_filename'] = self.chosen.get(kind)
        self.edited.emit(settings)

    def _swap_colors(self):
        """
        Turn the gradient around.
        """
        self.edited.emit({'background_start_color': self.design['background_end_color'],
                          'background_end_color': self.design['background_start_color']})

    def choose(self, kind, file):
        """
        Take a file or stream as the background.
        """
        self.edited.emit({'background_type': kind, 'background_filename': Path(file) if kind in FILE_KINDS else file})

    def choose_from_library(self, kind):
        """
        Let the user choose from what is in OpenLP.
        """
        dialog = LibraryDialog(self, kind)
        if dialog.exec() and dialog.path:
            self.choose(kind, dialog.path)

    def choose_file(self, kind):
        """
        Let the user choose any file.
        """
        title, name = (tr('Choose Image'), tr('Images')) if kind == IMAGE else (tr('Choose Video'), tr('Videos'))
        patterns = ' '.join('*' + suffix for suffix in suffixes_of(kind))
        path = QtWidgets.QFileDialog.getOpenFileName(self, title, '',
                                                     f'{name} ({patterns});;{UiStrings().AllFiles} (*)')[0]
        if path:
            self.choose(kind, path)

    def choose_stream(self, is_device):
        """
        Let the user choose a live stream in OpenLP's own window.
        """
        if not get_vlc():
            critical_error_message_box(message=tr('Live streams need VLC, which was not found.'), parent=self)
            return
        # These can only be imported with VLC
        if is_device:
            from openlp.plugins.media.forms.streamselectorform import StreamSelectorForm as Form
        else:
            from openlp.plugins.media.forms.networkstreamselectorform import NetworkStreamSelectorForm as Form
        form = Form(self, lambda stream: self.choose(STREAM, stream), True)
        stream = self.stream_edit.text()
        if stream.startswith('devicestream' if is_device else 'networkstream'):
            form.set_mrl(stream)
        form.exec()

    def load(self, design):
        """
        Show the settings of a design.
        """
        super().load(design)
        self.design = design
        kind = design['background_type']
        self.kind_buttons[kind].setChecked(True)
        for name, page in self.pages.items():
            page.setVisible(name == kind)
        for field in self.border_fields.values():
            field.set_value(design['background_border_color'])
        file = design['background_filename']
        if file and kind in (*FILE_KINDS, STREAM):
            self.chosen[kind] = file
        self.stream_edit.setText(str(file or '') if kind == STREAM else '')
        if kind in FILE_KINDS:
            self._select_file(kind, file)

    def _select_file(self, kind, file):
        """
        Mark the background in the list, after adding it when it is not there.
        """
        files = self.file_lists[kind]
        files.clearSelection()
        if not file:
            return
        for row in range(files.count()):
            if files.item(row).data(USER_ROLE) == str(file):
                files.setCurrentRow(row)
                return
        add_file(files, kind, Path(file))
        files.setCurrentRow(files.count() - 1)


class TransitionPanel(Fields, QtWidgets.QWidget):
    """
    The settings of the transition between slides.
    """
    edited = QtCore.pyqtSignal(dict)
    play_wanted = QtCore.pyqtSignal()

    def __init__(self):
        """
        With what OpenLP has for transitions.
        """
        super().__init__()
        layout = QtWidgets.QVBoxLayout(self)
        group = self.add(None, '', 'display_slide_transition', GroupField(tr('Transition Between Slides')))
        form = QtWidgets.QFormLayout(group)
        self.add(form, tr('Effect:'), 'display_slide_transition_type', ChoiceField([
            (TransitionType.Fade, tr('Fade')), (TransitionType.Slide, tr('Slide')),
            (TransitionType.Convex, tr('Convex')), (TransitionType.Concave, tr('Concave')),
            (TransitionType.Zoom, tr('Zoom'))]))
        self.add(form, tr('Speed:'), 'display_slide_transition_speed', ChoiceField([
            (TransitionSpeed.Fast, tr('Fast')), (TransitionSpeed.Normal, tr('Normal')),
            (TransitionSpeed.Slow, tr('Slow'))]))
        self.add(form, tr('Direction:'), 'display_slide_transition_direction', IconChoiceField([
            (TransitionDirection.Horizontal, 'right', tr('Horizontal')),
            (TransitionDirection.Vertical, 'down', tr('Vertical'))]))
        self.add(form, '', 'display_slide_transition_reverse', CheckField(tr('Reverse')))
        form.addRow(button('play', tr('Play'), self.play_wanted.emit))
        layout.addWidget(group)
        layout.addStretch()
