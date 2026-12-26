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
The window with all stages.
"""
import logging
import tempfile
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.lib.ui import critical_error_message_box
from openlp.core.widgets.toolbar import OpenLPToolbar

from .address import get_addresses, get_url, make_qr_code
from .codedialog import CodeDialog
from .editordialog import EditorDialog
from .icons import icon
from .layouts import get_layouts
from .panel import tr
from .samples import LIVE, SONG, get_samples, get_state
from .store import StageError, write_page
from .webview import Photographer, PreviewView

log = logging.getLogger(__name__)

SLUG_ROLE = QtCore.Qt.ItemDataRole.UserRole
FILE_SUFFIX = '.olpstage'
RELOAD_DELAY = 500


class NewStageDialog(QtWidgets.QDialog):
    """
    Asks for the name of a new stage, and the layout to start from.
    """
    def __init__(self, parent):
        """
        The pictures of the layouts are taken while the window is open.

        :param parent: The window with all stages.
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle(tr('New Stage View'))
        self.setWindowIcon(icon('new'))
        self.resize(790, 500)
        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.setMaxLength(100)
        self.name_edit.setPlaceholderText(tr('Such as Band monitor'))
        self.name_edit.textChanged.connect(self._update)
        form.addRow(tr('Name:'), self.name_edit)
        layout.addLayout(form)
        layout.addWidget(QtWidgets.QLabel(tr('Start from:')))
        self.list = QtWidgets.QListWidget()
        self.list.setViewMode(QtWidgets.QListView.ViewMode.IconMode)
        self.list.setMovement(QtWidgets.QListView.Movement.Static)
        self.list.setResizeMode(QtWidgets.QListView.ResizeMode.Adjust)
        self.list.setIconSize(QtCore.QSize(224, 126))
        self.list.setSpacing(8)
        self.list.itemDoubleClicked.connect(lambda: self.name_edit.text().strip() and self.accept())
        layout.addWidget(self.list, 1)
        self.button_box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                                     QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        layout.addWidget(self.button_box)
        self._temporary = tempfile.TemporaryDirectory(prefix='stage-layouts-', ignore_cleanup_errors=True)
        self.designs = []
        self.photographer = Photographer(self)
        self.photographer.taken.connect(self._on_taken)
        empty = QtGui.QPixmap(224, 126)
        empty.fill(QtGui.QColor('black'))
        for index, (name, make) in enumerate(get_layouts()):
            self.designs.append(make())
            self.list.addItem(QtWidgets.QListWidgetItem(QtGui.QIcon(empty), name))
            folder = Path(self._temporary.name) / str(index)
            write_page(folder, self.designs[-1])
            self.photographer.add(index, folder / 'stage.html')
        self.list.setCurrentRow(0)
        self._update()

    def _on_taken(self, index, pixmap, sample):
        """
        Show the picture of a layout.
        """
        self.list.item(index).setIcon(QtGui.QIcon(pixmap))

    def _update(self):
        """
        A stage needs a name.
        """
        self.button_box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setEnabled(
            bool(self.name_edit.text().strip()))

    @property
    def name(self):
        """
        The name that was entered.
        """
        return self.name_edit.text().strip()

    @property
    def design(self):
        """
        The design of the chosen layout.
        """
        return self.designs[self.list.currentRow()]

    def done(self, result):
        """
        Remove the pages that the pictures were taken of.
        """
        self.photographer.stop()
        super().done(result)
        self._temporary.cleanup()


class ManagerDialog(QtWidgets.QDialog):
    """
    Stays open next to OpenLP's own window, as do the editors it opens.
    """
    control_wanted = QtCore.pyqtSignal()

    def __init__(self, parent, store):
        """
        The stages are read when the window is shown.

        :param parent: OpenLP's main window.
        :param store: The :class:`~.store.StageStore`.
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowMaximizeButtonHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.store = store
        self.stages = {}
        self.editors = {}
        # The picture of each stage with the sample that is on it, and when its files were changed
        self.pictures = {}
        self.photographer = Photographer(self)
        self.photographer.taken.connect(self._on_taken)
        self.watcher = QtCore.QFileSystemWatcher(self)
        self.reload_timer = QtCore.QTimer(self)
        self.reload_timer.setSingleShot(True)
        self.reload_timer.setInterval(RELOAD_DELAY)
        self.reload_timer.timeout.connect(self._on_files_changed)
        self.watcher.fileChanged.connect(lambda: self.reload_timer.start())
        self.watcher.directoryChanged.connect(lambda: self.reload_timer.start())
        self._setup_ui()

    def _setup_ui(self):
        """
        Create the toolbar, the list and the preview.
        """
        self.setObjectName('stage_manager')
        self.setWindowTitle(tr('Stage Designer'))
        self.setWindowIcon(icon('stage'))
        self.resize(1040, 640)
        layout = QtWidgets.QVBoxLayout(self)
        bar = self.toolbar = OpenLPToolbar(self)
        bar.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for tool in (
                ('new', tr('New'), 'new', self.on_new), ('edit', tr('Edit'), 'edit', self.on_edit),
                ('code', tr('Code'), 'code', self.on_code),
                ('duplicate', tr('Duplicate'), 'duplicate', self.on_duplicate),
                ('convert', tr('Convert to Code'), 'convert', self.on_convert),
                ('delete', tr('Delete'), 'delete', self.on_delete), None,
                ('import', tr('Import'), 'import', self.on_import), ('export', tr('Export'), 'export', self.on_export),
                None, ('control', tr('Stage Control'), 'control', self.control_wanted.emit)):
            if tool:
                name, text, icon_name, slot = tool
                action = bar.add_toolbar_action(name, text=text, icon=icon(icon_name))
                action.triggered.connect(lambda _, slot=slot: slot())
            else:
                bar.addSeparator()
        bar.actions['code'].setToolTip(tr('Edit the HTML, CSS and JavaScript.'))
        bar.actions['convert'].setToolTip(
            tr('Make a copy with all files yours to change, which the canvas cannot open.'))
        layout.addWidget(bar)
        columns = QtWidgets.QHBoxLayout()
        self.list = QtWidgets.QListWidget()
        self.list.setAlternatingRowColors(True)
        self.list.setIconSize(QtCore.QSize(96, 54))
        self.list.setFixedWidth(290)
        self.list.currentItemChanged.connect(self._on_selected)
        self.list.itemDoubleClicked.connect(self._on_opened)
        columns.addWidget(self.list)
        self.details = QtWidgets.QWidget()
        right = QtWidgets.QVBoxLayout(self.details)
        right.setContentsMargins(0, 0, 0, 0)
        row = QtWidgets.QHBoxLayout()
        self.kind_label = QtWidgets.QLabel()
        row.addWidget(self.kind_label, 1)
        row.addWidget(QtWidgets.QLabel(tr('Preview with:')))
        self.sample_box = QtWidgets.QComboBox()
        for key, name in get_samples():
            self.sample_box.addItem(name, key)
        self.sample_box.activated.connect(self._show_sample)
        row.addWidget(self.sample_box)
        right.addLayout(row)
        self.preview = PreviewView(self)
        right.addWidget(self.preview, 1)
        group = QtWidgets.QGroupBox(tr('Show on a Device'))
        row = QtWidgets.QHBoxLayout(group)
        self.qr_label = QtWidgets.QLabel()
        row.addWidget(self.qr_label)
        box = QtWidgets.QVBoxLayout()
        note = QtWidgets.QLabel(tr('Open this address in the browser of a device on the same network, or as a browser '
                                   'source in OBS:'))
        note.setWordWrap(True)
        box.addWidget(note)
        self.address_box = QtWidgets.QComboBox()
        self.address_box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.address_box.currentIndexChanged.connect(self._show_qr_code)
        box.addWidget(self.address_box)
        buttons = QtWidgets.QHBoxLayout()
        for text, icon_name, slot in ((tr('Copy Address'), 'copy', self.on_copy),
                                      (tr('Open in Browser'), 'browser', self.on_browse)):
            button = QtWidgets.QPushButton(icon(icon_name), text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _, slot=slot: slot())
            buttons.addWidget(button)
        buttons.addStretch()
        box.addLayout(buttons)
        row.addLayout(box, 1)
        right.addWidget(group)
        columns.addWidget(self.details, 1)
        self.empty_label = QtWidgets.QLabel(tr('There are no stage views yet. Choose New to make one.'))
        self.empty_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        columns.addWidget(self.empty_label, 1)
        layout.addLayout(columns, 1)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    # ---- The list ----------------------------------------------------------------------------------------------------

    @property
    def stage(self):
        """The selected stage, or None."""
        item = self.list.currentItem()
        return self.stages.get(item.data(SLUG_ROLE)) if item else None

    def load(self, select=None):
        """
        Show the stages that there are now.

        :param str select: The folder of the one to select, instead of the one that is.
        """
        select = select or (self.stage.slug if self.stage else None)
        self.stages = {stage.slug: stage for stage in self.store.get_stages()}
        self.list.blockSignals(True)
        self.list.clear()
        for stage in self.stages.values():
            item = QtWidgets.QListWidgetItem(stage.name + ('' if stage.is_designed else '\n' + tr('Made by hand')))
            item.setData(SLUG_ROLE, stage.slug)
            changed = self._change_times(stage)
            picture = self.pictures.get(stage.slug)
            pixmap = picture[0] if picture else QtGui.QPixmap(96, 54)
            if not picture:
                pixmap.fill(QtGui.QColor('black'))
            if not picture or picture[2] != changed:
                self.pictures[stage.slug] = pixmap, picture[1] if picture else SONG, changed
                if stage.page.is_file():
                    self.photographer.add(stage.slug, stage.page)
            item.setIcon(QtGui.QIcon(pixmap))
            self.list.addItem(item)
            if stage.slug == select:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.list.blockSignals(False)
        self._on_selected()

    @staticmethod
    def _files(stage):
        """
        The files of a stage that change how it looks.
        """
        return [stage.page] + [stage.folder / name for name in stage.code_files()]

    def _change_times(self, stage):
        """
        When those files were changed.
        """
        return [path.stat().st_mtime_ns if path.is_file() else 0 for path in self._files(stage)]

    def _on_taken(self, slug, pixmap, sample):
        """
        Show the picture of a stage, and the sample that it shows something for.
        """
        if slug not in self.pictures or slug not in self.stages:
            return
        self.pictures[slug] = pixmap, sample, self.pictures[slug][2]
        for row in range(self.list.count()):
            if self.list.item(row).data(SLUG_ROLE) == slug:
                self.list.item(row).setIcon(QtGui.QIcon(pixmap))
        # Now it is known what the stage is for
        if self.stage and self.stage.slug == slug and self.sample_box.currentData() == SONG != sample:
            self._select_sample(sample)
            self._show_sample()

    def _select_sample(self, sample):
        """
        Choose a sample.
        """
        self.sample_box.setCurrentIndex(self.sample_box.findData(sample))

    def _on_selected(self, *_):
        """
        Show the stage that was selected.
        """
        stage = self.stage
        self.details.setVisible(bool(stage))
        self.empty_label.setVisible(not stage)
        for name in ('edit', 'delete', 'export', 'convert'):
            self.toolbar.actions[name].setEnabled(bool(stage and stage.is_designed))
        for name in ('code', 'duplicate'):
            self.toolbar.actions[name].setEnabled(bool(stage))
        watched = self.watcher.files() + self.watcher.directories()
        if watched:
            self.watcher.removePaths(watched)
        if not stage:
            self.preview.clear()
            return
        self.watcher.addPaths([str(path) for path in [stage.folder, *self._files(stage)] if path.exists()])
        self.kind_label.setText('' if stage.is_designed else tr('Made by hand: change it with Code'))
        if self.sample_box.currentData() != LIVE:
            self._select_sample(self.pictures[stage.slug][1])
        self._show_sample()
        self.preview.show_stage(stage.page)
        current = self.address_box.currentIndex()
        self.address_box.blockSignals(True)
        self.address_box.clear()
        self.address_box.addItems([get_url(address, stage.slug) for address in get_addresses()])
        self.address_box.setCurrentIndex(max(0, current) if current < self.address_box.count() else 0)
        self.address_box.blockSignals(False)
        self._show_qr_code()

    def _show_qr_code(self):
        """
        Show the code of the chosen address.
        """
        if self.address_box.currentText():
            self.qr_label.setPixmap(make_qr_code(self.address_box.currentText(), 124))

    def _show_sample(self, *_):
        """
        Show the chosen sample in the preview.
        """
        self.preview.set_state(get_state(self.sample_box.currentData()))

    def _on_files_changed(self):
        """
        A stage was changed, by this plugin or by another program.
        """
        self.load()

    def on_live_changed(self):
        """
        Something else is live in OpenLP.
        """
        if self.isVisible() and self.sample_box.currentData() == LIVE:
            self._show_sample()
        for editor in list(self.editors.values()):
            editor.on_live_changed()

    # ---- Actions -----------------------------------------------------------------------------------------------------

    def _on_opened(self):
        """
        A stage was double-clicked.
        """
        if self.stage and self.stage.is_designed:
            self.on_edit()
        elif self.stage:
            self.on_code()

    def _open_editor(self, dialog_class):
        """
        Open an editor for the selected stage, or go to the one that is open. There is one for each stage, as two would
        undo each other's changes.
        """
        stage = self.stage
        if not stage:
            return None
        editor = self.editors.get(stage.slug)
        if editor is None:
            try:
                editor = dialog_class(self, self.store, stage)
            except (OSError, StageError) as error:
                log.exception('Could not open the stage %s', stage.slug)
                critical_error_message_box(message=tr('This stage cannot be opened.') + '\n\n' + str(error),
                                           parent=self)
                return None
            editor.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
            editor.finished.connect(lambda _, slug=stage.slug: self._on_editor_closed(slug))
            self.editors[stage.slug] = editor
            editor.show()
        editor.raise_()
        editor.activateWindow()
        return editor

    def _on_editor_closed(self, slug):
        """
        Show the stage as it is now.
        """
        self.editors.pop(slug, None)
        self.load()

    def close_editors(self):
        """
        Close all editors, which ask what to do with changes.

        :return: Whether the user let them close.
        """
        for editor in list(self.editors.values()):
            editor.reject()
        return not self.editors

    def on_edit(self):
        """
        Open the selected stage on the canvas.
        """
        if self.stage and self.stage.is_designed:
            self._open_editor(EditorDialog)

    def on_code(self):
        """
        Open the code of the selected stage.
        """
        self._open_editor(CodeDialog)

    def _try(self, action, message):
        """
        Do something with files, and tell the user when it fails.
        """
        try:
            return action()
        except (OSError, StageError) as error:
            log.exception('Stage Designer: %s', message)
            critical_error_message_box(message=message + '\n\n' + str(error), parent=self)
            return None

    def on_new(self):
        """
        Let the user make a stage, and open it.
        """
        dialog = NewStageDialog(self)
        if dialog.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            stage = self._try(lambda: self.store.create(dialog.name, dialog.design), tr('The stage could not be made.'))
            if stage:
                self.load(stage.slug)
                self.on_edit()

    def on_duplicate(self):
        """
        Copy the selected stage.
        """
        stage = self.stage
        if not stage:
            return
        name = f'{stage.name} ({tr("copy")})'
        copy = self._try(lambda: self.store.duplicate(stage, name), tr('The stage could not be copied.'))
        if copy:
            self.load(copy.slug)

    def on_convert(self):
        """
        Copy the selected stage as one made by hand, and open its code.
        """
        stage = self.stage
        if not stage or not stage.is_designed:
            return
        name = f'{stage.name} ({tr("code")})'
        copy = self._try(lambda: self.store.convert(stage, name), tr('The stage could not be converted.'))
        if copy:
            self.load(copy.slug)
            self.on_code()

    def on_delete(self):
        """
        Delete the selected stage, after asking.
        """
        stage = self.stage
        if not stage or not stage.is_designed:
            return
        if stage.slug in self.editors:
            self._open_editor(EditorDialog)
            return
        answer = QtWidgets.QMessageBox.question(
            self, tr('Delete Stage View'),
            tr('Delete this stage view? Screens that show it will not find it anymore.') + f'\n\n{stage.name}',
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
            QtWidgets.QMessageBox.StandardButton.No)
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            self.preview.clear()
            self._try(lambda: self.store.delete(stage), tr('The stage could not be deleted.'))
            self.load()

    def on_import(self):
        """
        Let the user choose a file to import.
        """
        path = QtWidgets.QFileDialog.getOpenFileName(self, tr('Import Stage View'), '',
                                                     f'{tr("Stage views")} (*{FILE_SUFFIX})')[0]
        if path:
            self.import_file(path)

    def import_file(self, path):
        """
        Import a stage, after asking about the code in it.

        :param path: The file.
        """
        message = tr('This file could not be imported.')
        has_code = self._try(lambda: self.store.has_code(path), message)
        if has_code is None:
            return
        if has_code:
            answer = QtWidgets.QMessageBox.question(
                self, tr('Import Stage View'),
                tr('This stage has code of the one who made it, which can also control OpenLP. Import that too? '
                   'Only do so if you trust where it comes from.'),
                QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
                QtWidgets.QMessageBox.StandardButton.No)
            has_code = answer == QtWidgets.QMessageBox.StandardButton.Yes
        stage = self._try(lambda: self.store.import_file(path, with_code=has_code), message)
        if stage:
            self.load(stage.slug)

    def on_export(self):
        """
        Let the user choose where to export the selected stage to.
        """
        stage = self.stage
        if not stage or not stage.is_designed:
            return
        path = QtWidgets.QFileDialog.getSaveFileName(self, tr('Export Stage View'), stage.slug + FILE_SUFFIX,
                                                     f'{tr("Stage views")} (*{FILE_SUFFIX})')[0]
        if path:
            self._try(lambda: self.store.export(stage, path), tr('The stage could not be exported.'))

    def on_copy(self):
        """
        Copy the chosen address.
        """
        QtWidgets.QApplication.clipboard().setText(self.address_box.currentText())

    def on_browse(self):
        """
        Open the chosen address in the user's browser.
        """
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(self.address_box.currentText()))

    def showEvent(self, event):
        """
        Read the stages again each time the window is opened.
        """
        super().showEvent(event)
        if not event.spontaneous():
            self.load()

    def done(self, result):
        """
        Take no pictures while the window is closed.
        """
        self.photographer.stop()
        # Those that were not taken yet are taken the next time
        self.pictures = {}
        super().done(result)
