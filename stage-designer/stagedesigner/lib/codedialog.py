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
The window to edit the code of a stage, with the stage next to it.
"""
import json
import logging
import re
import shutil
import tempfile
import time
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtWidgets

from openlp.core.common.registry import Registry
from openlp.core.lib.ui import critical_error_message_box

from .control import tell_saved
from .common.design import clean_design
from .highlighter import CodeHighlighter
from .common.icons import icon
from .panel import tr
from .common.samples import LIVE, get_samples, get_state
from .store import CONTROL, CONVERTED_DESIGN, DESIGN, MADE_FILES, write_file, write_page
from .webview import PreviewView

log = logging.getLogger(__name__)

# How long after the last key the preview is made again
PREVIEW_DELAY = 600
INDENT = '    '
MAX_BACKUPS = 10


class LineNumbers(QtWidgets.QWidget):
    """
    The numbers next to the text.
    """
    def __init__(self, edit):
        """
        It is put next to the text by the text box itself.
        """
        super().__init__(edit)
        self.edit = edit

    def sizeHint(self):
        """
        As wide as the numbers need.
        """
        return QtCore.QSize(self.edit.numbers_width(), 0)

    def paintEvent(self, event):
        """
        The text box knows where its lines are, so it paints the numbers.
        """
        self.edit.paint_numbers(event)


class CodeEdit(QtWidgets.QPlainTextEdit):
    """
    A text box for code.
    """
    def __init__(self, text, suffix):
        """
        :param text: The code.
        :param suffix: That of the file, such as '.css'.
        """
        super().__init__()
        font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont)
        font.setPointSize(10)
        self.setFont(font)
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(' '))
        self.numbers = LineNumbers(self)
        self.setPlainText(text)
        # Code that has tabs gets tabs
        self.indent = '\t' if re.search(r'^\t', text, re.MULTILINE) else INDENT
        self.highlighter = CodeHighlighter(self.document(), suffix)
        self.document().setModified(False)
        self.blockCountChanged.connect(self._update_margin)
        self.updateRequest.connect(self._on_update)
        self.cursorPositionChanged.connect(self._mark_line)
        self._update_margin()
        self._mark_line()

    def numbers_width(self):
        """
        The width that the highest line number needs.
        """
        return self.fontMetrics().horizontalAdvance('9') * max(3, len(str(self.blockCount()))) + 14

    def _update_margin(self):
        """
        Keep room for the line numbers.
        """
        self.setViewportMargins(self.numbers_width(), 0, 0, 0)

    def _on_update(self, rect, dy):
        """
        Have the line numbers scroll with the text.
        """
        if dy:
            self.numbers.scroll(0, dy)
        else:
            self.numbers.update(0, rect.y(), self.numbers.width(), rect.height())

    def resizeEvent(self, event):
        """
        Keep the line numbers as high as the text box.
        """
        super().resizeEvent(event)
        rect = self.contentsRect()
        self.numbers.setGeometry(rect.left(), rect.top(), self.numbers_width(), rect.height())

    def paint_numbers(self, event):
        """
        Paint the numbers of the lines that can be seen.
        """
        painter = QtGui.QPainter(self.numbers)
        painter.fillRect(event.rect(), self.palette().alternateBase())
        painter.setPen(self.palette().color(QtGui.QPalette.ColorGroup.Disabled, QtGui.QPalette.ColorRole.Text))
        painter.setFont(self.font())
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top <= event.rect().bottom():
            height = self.blockBoundingRect(block).height()
            painter.drawText(0, round(top), self.numbers.width() - 7, round(height),
                             QtCore.Qt.AlignmentFlag.AlignRight, str(block.blockNumber() + 1))
            top += height
            block = block.next()

    def _mark_line(self):
        """
        Give the line with the cursor another background.
        """
        selection = QtWidgets.QTextEdit.ExtraSelection()
        color = self.palette().color(QtGui.QPalette.ColorRole.Text)
        color.setAlpha(18)
        selection.format.setBackground(color)
        selection.format.setProperty(QtGui.QTextFormat.Property.FullWidthSelection, True)
        selection.cursor = self.textCursor()
        selection.cursor.clearSelection()
        self.setExtraSelections([selection])

    def go_to_line(self, number):
        """
        Put the cursor on a line.

        :param number: The number of the line, from 1.
        """
        cursor = QtGui.QTextCursor(self.document().findBlockByNumber(max(0, number - 1)))
        self.setTextCursor(cursor)
        self.centerCursor()
        self.setFocus()

    def keyPressEvent(self, event):
        """
        Indent as editors for code do.
        """
        key = event.key()
        if key == QtCore.Qt.Key.Key_Tab and not event.modifiers():
            if self.textCursor().hasSelection():
                self._indent_lines(True)
            else:
                self.insertPlainText(self.indent)
        elif key == QtCore.Qt.Key.Key_Backtab:
            self._indent_lines(False)
        elif key in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter) and not event.modifiers():
            line = self.textCursor().block().text()[:self.textCursor().positionInBlock()]
            space = re.match(r'\s*', line).group()
            self.insertPlainText('\n' + space + (self.indent if line.rstrip().endswith(('{', '(', '[')) else ''))
            self.ensureCursorVisible()
        elif event.text() == '}' and not self.textCursor().block().text().strip():
            # The end of a block is as far as its start
            cursor = self.textCursor()
            text = cursor.block().text()
            if text.endswith(self.indent):
                cursor.movePosition(cursor.MoveOperation.Left, cursor.MoveMode.KeepAnchor, len(self.indent))
            cursor.insertText('}')
        else:
            super().keyPressEvent(event)

    def _indent_lines(self, more):
        """
        Indent the selected lines.

        :param more: False to indent them less.
        """
        cursor = self.textCursor()
        document = self.document()
        first = document.findBlock(cursor.selectionStart())
        last = document.findBlock(max(cursor.selectionStart(), cursor.selectionEnd() - 1))
        cursor.beginEditBlock()
        block = first
        while block.isValid():
            line = QtGui.QTextCursor(block)
            if more:
                line.insertText(self.indent)
            else:
                spaces = len(re.match(' *', block.text()).group())
                size = 1 if block.text().startswith('\t') else min(len(INDENT), spaces)
                line.movePosition(line.MoveOperation.Right, line.MoveMode.KeepAnchor, size)
                line.removeSelectedText()
            if block == last:
                break
            block = block.next()
        cursor.endEditBlock()


class CodeFile:
    """
    A file, as it was opened. It is saved with the same line endings.
    """
    def __init__(self, folder, name):
        """
        :param folder: The folder of the stage.
        :param name: The name of the file there.
        :raises UnicodeDecodeError: When it is not text.
        """
        self.path = folder / name
        self.name = name
        self.data = self.path.read_bytes()
        text = self.data.decode('utf-8')
        self.has_mark = text.startswith('\ufeff')
        self.has_crlf = '\r\n' in text
        self.text = text.lstrip('\ufeff').replace('\r\n', '\n')
        self.edit = None

    def encode(self, text):
        """
        The text as it is saved.
        """
        # (Qt gives lines that were split with Shift+Enter another end)
        text = text.replace('\u2028', '\n')
        if self.has_crlf:
            text = text.replace('\n', '\r\n')
        return (('\ufeff' if self.has_mark else '') + text).encode('utf-8')

    def is_changed_outside(self):
        """
        Whether another program changed the file since it was opened or saved.
        """
        try:
            return self.path.read_bytes() != self.data
        except OSError:
            return False


class DesignFile(CodeFile):
    """
    The design of a stage from the canvas, laid out to be read. A damaged one is shown as it is, to repair it.
    """
    def __init__(self, folder, name):
        """
        As :class:`CodeFile`.
        """
        super().__init__(folder, name)
        try:
            self.text = self.format(clean_design(json.loads(self.text)))
        except (ValueError, RecursionError):
            log.warning('The design in %s is damaged', folder)

    @staticmethod
    def format(design):
        """
        A design as text, laid out to be read.
        """
        return json.dumps(design, indent=2, ensure_ascii=False) + '\n'

    @staticmethod
    def read(text):
        """
        :return: The design, and whether some of it was left out or changed, as it is not known or not possible.
        :raises ValueError: With what is wrong, and where.
        """
        try:
            given = json.loads(text)
        except RecursionError as error:
            raise ValueError(str(error)) from error
        design = clean_design(given)
        return design, design != given


class CodeDialog(QtWidgets.QDialog):
    """
    Edits the files of a stage. The preview is of a copy, so the screens only change when the user saves.
    """
    def __init__(self, parent, store, stage):
        """
        :param parent: The window with all stages.
        :param store: The :class:`~.store.StageStore`.
        :param stage: The :class:`~.store.Stage` to edit.
        """
        super().__init__(parent, QtCore.Qt.WindowType.WindowTitleHint | QtCore.Qt.WindowType.WindowSystemMenuHint |
                         QtCore.Qt.WindowType.WindowMaximizeButtonHint | QtCore.Qt.WindowType.WindowCloseButtonHint)
        self.store = store
        self.stage = stage
        self.settings = Registry().get('settings')
        self.files = []
        self._has_backup = False
        self._temporary = tempfile.TemporaryDirectory(prefix='stage-code-', ignore_cleanup_errors=True)
        self.copy = Path(self._temporary.name) / stage.slug
        shutil.copytree(stage.folder, self.copy, ignore=shutil.ignore_patterns('.git', 'node_modules'))
        self._setup_ui()
        for name in stage.code_files():
            self._open(name)
        self._shown_design = self.design_file.text if self.design_file else None
        self.preview_timer = QtCore.QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(PREVIEW_DELAY)
        self.preview_timer.timeout.connect(self.update_preview)
        self.preview.set_state(get_state(self.sample_box.currentData()))
        self.preview.show_stage(self.copy / stage.page.name)
        self._update_title()

    def _setup_ui(self):
        """
        Create the tabs, the preview and the buttons.
        """
        self.setObjectName('stage_code_editor')
        self.setWindowIcon(icon('code'))
        layout = QtWidgets.QVBoxLayout(self)
        self.splitter = QtWidgets.QSplitter()
        self.splitter.setChildrenCollapsible(False)
        left = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(left)
        box.setContentsMargins(0, 0, 0, 0)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setDocumentMode(True)
        box.addWidget(self.tabs, 1)
        self.find_bar = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.find_bar)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QtWidgets.QLabel(tr('Find:')))
        self.find_edit = QtWidgets.QLineEdit()
        self.find_edit.returnPressed.connect(self.find_next)
        row.addWidget(self.find_edit, 1)
        self.find_label = QtWidgets.QLabel()
        row.addWidget(self.find_label)
        self.find_bar.hide()
        box.addWidget(self.find_bar)
        self.splitter.addWidget(left)
        right = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(right)
        box.setContentsMargins(0, 0, 0, 0)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(tr('Preview with:')))
        self.sample_box = QtWidgets.QComboBox()
        for key, name in get_samples():
            self.sample_box.addItem(name, key)
        self.sample_box.activated.connect(self._show_sample)
        row.addWidget(self.sample_box)
        row.addStretch()
        box.addLayout(row)
        self.preview = PreviewView(self)
        self.preview.page.reported.connect(self._on_reported)
        box.addWidget(self.preview, 3)
        box.addWidget(QtWidgets.QLabel(tr('Messages of the code:')))
        self.messages = QtWidgets.QListWidget()
        self.messages.setToolTip(tr('Double-click an error to go to its line.'))
        self.messages.itemDoubleClicked.connect(self._on_message_opened)
        box.addWidget(self.messages, 1)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        layout.addWidget(self.splitter, 1)
        row = QtWidgets.QHBoxLayout()
        note = QtWidgets.QLabel(
            tr('Your own code goes in custom.css and custom.js, which the canvas never changes. In custom.css, add '
               '!important to replace what is set on the canvas. design.json is what the canvas edits. The files with '
               'a lock are made from it.') if self.stage.is_designed else
            tr('Screens show changes of this stage when you save them.')
            if (self.stage.folder / CONVERTED_DESIGN).is_file() else
            tr('Screens show changes of this stage after they are loaded again.'))
        note.setWordWrap(True)
        row.addWidget(note, 1)
        self.button_box = QtWidgets.QDialogButtonBox()
        self.button_box.addButton(QtWidgets.QDialogButtonBox.StandardButton.Save)
        self.apply_button = self.button_box.addButton(QtWidgets.QDialogButtonBox.StandardButton.Apply)
        self.apply_button.setToolTip(tr('Save and go on (Ctrl+S).'))
        self.button_box.addButton(QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(lambda: self.save() and self.accept())
        self.button_box.rejected.connect(self.reject)
        self.apply_button.clicked.connect(self.save)
        for button in self.button_box.buttons():
            button.setAutoDefault(False)
        row.addWidget(self.button_box)
        layout.addLayout(row)
        for keys, slot in (('Ctrl+S', self.save), ('Ctrl+F', self.show_find), ('F3', self.find_next)):
            QtWidgets.QShortcut(QtGui.QKeySequence(keys), self, slot)
        available = self.screen().availableGeometry() if self.screen() else QtCore.QRect(0, 0, 1280, 800)
        self.resize(min(1400, int(available.width() * .92)), min(820, int(available.height() * .88)))
        self.splitter.setSizes([700, 640])
        geometry = self.settings.value('stage_designer/code geometry')
        if geometry:
            self.restoreGeometry(geometry)

    def _open(self, name):
        """
        Open a file of the stage in a tab, if it is text.
        """
        is_design = self.stage.is_designed and name == DESIGN
        try:
            file = (DesignFile if is_design else CodeFile)(self.stage.folder, name)
        except (OSError, UnicodeDecodeError):
            log.warning('The file %s of a stage is not text', name)
            return
        file.edit = CodeEdit(file.text, file.path.suffix.lower())
        file.edit.textChanged.connect(self._on_text)
        file.edit.modificationChanged.connect(self._update_title)
        file.edit.setReadOnly(self.stage.is_designed and name in MADE_FILES)
        self.files.append(file)
        index = self.tabs.addTab(file.edit, name)
        if file.edit.isReadOnly():
            self.tabs.setTabIcon(index, icon('locked'))
            self.tabs.setTabToolTip(index, tr('Made from design.json, again with each save. To change it, choose '
                                              'Convert to Code in the list of stages.'))

    @property
    def design_file(self):
        """The file with the design, of a stage from the canvas."""
        return next((file for file in self.files if isinstance(file, DesignFile)), None)

    # ---- The preview -------------------------------------------------------------------------------------------------

    def _on_text(self):
        """
        Update the preview once the user stops typing.
        """
        self.preview_timer.start()

    def update_preview(self):
        """
        Show the code as it is now.
        """
        self.preview_timer.stop()
        self.messages.clear()
        for file in self.files:
            if not file.edit.isReadOnly() and file is not self.design_file:
                write_file(self.copy / file.name, file.encode(file.edit.toPlainText()))
        text = self.design_file.edit.toPlainText() if self.design_file else None
        if text != self._shown_design:
            try:
                design, is_different = DesignFile.read(text)
            except ValueError as error:
                # The preview stays as it was
                self._on_reported(str(error), getattr(error, 'lineno', 1), DESIGN, True)
                return
            write_page(self.copy, design)
            self._shown_design = text
            if is_different:
                self._on_reported(tr('Something in this is not known or not possible, and will be left out or '
                                     'changed when you save.'), 1, DESIGN, False)
        self.preview.reload()

    def _show_sample(self):
        """
        Show the chosen sample in the preview.
        """
        self.preview.set_state(get_state(self.sample_box.currentData()))

    def on_live_changed(self):
        """
        Something else is live in OpenLP.
        """
        if self.sample_box.currentData() == LIVE:
            self._show_sample()

    def _on_reported(self, message, line, source, is_error):
        """
        List what the code of the stage reports.
        """
        if self.messages.count() >= 200:
            return
        item = QtWidgets.QListWidgetItem(f'{source}:{line}  {message}')
        if is_error:
            item.setIcon(icon('error'))
        item.setData(QtCore.Qt.ItemDataRole.UserRole, (source, line))
        self.messages.addItem(item)

    def _on_message_opened(self, item):
        """
        Go to the line that a message is about.
        """
        source, line = item.data(QtCore.Qt.ItemDataRole.UserRole)
        for index, file in enumerate(self.files):
            if file.path.name == source:
                self.tabs.setCurrentIndex(index)
                file.edit.go_to_line(line)
                return

    # ---- Searching ---------------------------------------------------------------------------------------------------

    def show_find(self):
        """
        Show the search box, with the selected text in it.
        """
        edit = self.tabs.currentWidget()
        if edit and edit.textCursor().hasSelection() and '\u2029' not in edit.textCursor().selectedText():
            self.find_edit.setText(edit.textCursor().selectedText())
        self.find_bar.show()
        self.find_edit.setFocus()
        self.find_edit.selectAll()

    def find_next(self):
        """
        Go to the next place with the text that is searched, and after the last one to the first.
        """
        edit, text = self.tabs.currentWidget(), self.find_edit.text()
        if not edit or not text:
            return
        found = edit.find(text)
        if not found:
            # Again from the start
            before = edit.textCursor()
            edit.moveCursor(QtGui.QTextCursor.MoveOperation.Start)
            found = edit.find(text)
            if not found:
                edit.setTextCursor(before)
        self.find_label.setText('' if found else tr('Not found'))

    # ---- Saving ------------------------------------------------------------------------------------------------------

    def is_changed(self):
        """
        Whether a file has changes that are not saved.
        """
        return any(file.edit.document().isModified() for file in self.files)

    def _update_title(self):
        """
        Mark what has changes.
        """
        for index, file in enumerate(self.files):
            self.tabs.setTabText(index, file.name + (' *' if file.edit.document().isModified() else ''))
        self.setWindowTitle(f'{tr("Edit Code")} - {self.stage.name}[*]')
        self.setWindowModified(self.is_changed())

    def _back_up(self):
        """
        Keep the files of a stage made by hand as they were, the first time this window saves.
        """
        if self._has_backup or self.stage.is_designed:
            return
        folder = self.store.folder / CONTROL / 'backups' / self.stage.slug
        target = folder / time.strftime('%Y%m%d-%H%M%S')
        for file in self.files:
            (target / file.name).parent.mkdir(parents=True, exist_ok=True)
            (target / file.name).write_bytes(file.data)
        for old in sorted(path for path in folder.iterdir() if path.is_dir())[:-MAX_BACKUPS]:
            shutil.rmtree(old, ignore_errors=True)
        self._has_backup = True

    def save(self):
        """
        :return: Whether that worked.
        """
        changed = [file for file in self.files if file.edit.document().isModified()]
        outside = [file.name for file in changed if file.is_changed_outside()]
        if outside:
            answer = QtWidgets.QMessageBox.question(
                self, tr('Edit Code'), tr('Another program changed these files since you opened them. Replace them?') +
                '\n\n' + '\n'.join(outside))
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return False
        design_file = self.design_file if self.design_file in changed else None
        design = None
        if design_file:
            try:
                design = DesignFile.read(design_file.edit.toPlainText())[0]
                if not design['name'].strip():
                    raise ValueError(tr('Give the stage a name.'))
            except ValueError as error:
                self.tabs.setCurrentWidget(design_file.edit)
                if hasattr(error, 'lineno'):
                    design_file.edit.go_to_line(error.lineno)
                critical_error_message_box(message=tr('The design cannot be used, so nothing was saved.') + '\n\n' +
                                           str(error), parent=self)
                return False
        try:
            if changed:
                self._back_up()
            if design:
                self.stage = self.store.save(self.stage.slug, design)
                self._show_saved_design(design)
                changed.remove(design_file)
                tell_saved(self.stage.slug)
            for file in changed:
                data = file.encode(file.edit.toPlainText())
                write_file(file.path, data)
                file.data = data
                file.edit.document().setModified(False)
        except OSError as error:
            log.exception('Could not save the code of a stage')
            critical_error_message_box(message=tr('The code could not be saved.') + '\n\n' + str(error), parent=self)
            return False
        self._update_title()
        if changed:
            tell_saved(self.stage.slug)
        return True

    def _show_saved_design(self, design):
        """
        Show the design as it was saved, and what was made from it.
        """
        for file in self.files:
            if file is self.design_file:
                text = file.format(design)
            elif file.edit.isReadOnly():
                text = file.path.read_text(encoding='utf-8')
            else:
                continue
            file.data = file.path.read_bytes()
            if file.edit.toPlainText() != text:
                line = file.edit.textCursor().blockNumber() + 1
                file.edit.setPlainText(text)
                file.edit.setTextCursor(QtGui.QTextCursor(file.edit.document().findBlockByNumber(
                    min(line, file.edit.blockCount()) - 1)))
                file.edit.centerCursor()
            file.edit.document().setModified(False)

    def reject(self):
        """
        Ask what to do with changes before closing.
        """
        if self.is_changed():
            buttons = QtWidgets.QMessageBox.StandardButton
            answer = QtWidgets.QMessageBox.question(self, tr('Edit Code'), tr('Save the changes?'),
                                                    buttons.Save | buttons.Discard | buttons.Cancel)
            if answer == buttons.Cancel or (answer == buttons.Save and not self.save()):
                return
        super().reject()

    def closeEvent(self, event):
        """
        Close as with the Cancel button, unless the user wants to stay.
        """
        self.reject()
        event.setAccepted(not self.isVisible())

    def done(self, result):
        """
        Remember the size of the window, and remove the copy of the stage.
        """
        self.settings.setValue('stage_designer/code geometry', self.saveGeometry())
        self.preview_timer.stop()
        super().done(result)
        self._temporary.cleanup()
