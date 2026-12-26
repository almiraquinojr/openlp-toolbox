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
What is edited from opening a theme until all windows are closed, on the canvas and in OpenLP's own wizard, and the
switch between those.
"""
import copy
import logging
from pathlib import Path

from PyQt5 import QtCore

from openlp.core.common.registry import Registry
from openlp.core.lib.ui import critical_error_message_box

from .common.switch import ModeSwitch
from .themes import FILE_KINDS, RESERVED_NAMES, STREAM, ThemeError, clean_name, finish_rename, save, to_design, \
    to_theme, tr

log = logging.getLogger(__name__)

WIZARD, CANVAS = 0, 1
MODE_SETTING = 'theme_designer/canvas mode'
# The space around the switch in the wizard
SWITCH_MARGIN = 10


def make_switch(parent, mode):
    """
    The switch between the wizard and the canvas, which both have.

    :param mode: The one that it is in.
    """
    switch = ModeSwitch(parent, ((WIZARD, tr('Wizard'), tr("OpenLP's own steps to make a theme.")),
                                 (CANVAS, tr('Canvas'), tr('Move, resize and change everything on a canvas.'))))
    switch.set_mode(mode)
    return switch


class Session:
    """
    A theme that is edited.
    """
    def __init__(self, design, saved_name):
        """
        :param dict design: The design to edit.
        :param saved_name: The name it has on disk, or None when it is a new theme.
        """
        self.design = design
        self.saved_name = saved_name
        self.saved = copy.deepcopy(design) if saved_name else None
        # The files that were the background of the saved theme. They are removed at the end, as undo can need them
        self.background = self._own_background()
        self.old_files = {self.background} - {None}

    def _own_background(self):
        """
        The background when it is in the folder of the saved theme, otherwise None.
        """
        file = self.design['background_filename']
        if self.saved_name and file and self.design['background_type'] in FILE_KINDS:
            folder = Registry().get('theme_manager').theme_path / self.saved_name
            if Path(file).parent == folder:
                return Path(file)
        return None

    @staticmethod
    def is_free(name, parent):
        """
        Whether a theme can get a name. If not, the user is told why.
        """
        if not name or name in RESERVED_NAMES:
            critical_error_message_box(message=tr('Give the theme another name.'), parent=parent)
            return False
        return Registry().get('theme_manager').check_if_theme_exists(name)

    def save(self, parent, history=None):
        """
        Save the theme in OpenLP. If that is not possible, the user is told why.

        :param parent: The window for messages.
        :param history: The versions of the design to go back to, if there are any.
        :return: Whether it was saved.
        """
        name = clean_name(self.design['theme_name'])
        if name != self.saved_name and not self.is_free(name, parent):
            return False
        self.design['theme_name'] = name
        try:
            background = save(self.design)
            if self.saved_name and name != self.saved_name:
                self._finish_rename(name, history)
        except (OSError, ThemeError) as error:
            log.exception('Could not save the theme')
            critical_error_message_box(message=tr('The theme could not be saved.') + '\n\n' + str(error),
                                       parent=parent)
            return False
        self.saved_name = name
        self.background = background
        self.old_files |= {background} - {None}
        self.saved = copy.deepcopy(self.design)
        # This also has OpenLP use the theme as it is now
        Registry().get('theme_manager').update_preview_images([name])
        return True

    def _finish_rename(self, name, history):
        """
        Remove the theme with the old name. What refers to its files gets those in the new folder.
        """
        finish_rename(self.saved_name, name, self.old_files)
        folder = Registry().get('theme_manager').theme_path / name
        moved = {path: folder / path.name for path in self.old_files}

        def update(design):
            """
            Refer to the new folder.
            """
            file = design['background_filename']
            if isinstance(file, Path):
                design['background_filename'] = moved.get(file, file)
        if history:
            history.update(update)
        update(self.design)
        self.old_files = set(moved.values())

    def close(self):
        """
        Remove the backgrounds that the saved theme does not have any more.
        """
        for path in self.old_files - {self.background}:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                log.warning('Could not remove %s', path)


class WizardGuest(QtCore.QObject):
    """
    Has OpenLP's buttons to make and edit a theme open the wizard or the canvas, whichever was used last, and puts the
    switch in the wizard.
    """
    def __init__(self, make_editor, make_new_dialog):
        """
        :param make_editor: Makes the window with the canvas, from its parent and a session.
        :param make_new_dialog: Makes the window that starts a new theme, from the same.
        """
        super().__init__()
        self.make_editor = make_editor
        self.make_new_dialog = make_new_dialog
        self.form = None
        self.switch = None
        self._wants_canvas = False

    def install(self):
        """
        Take the place of the wizard. OpenLP gives the wizard a theme, and then runs it.
        """
        form = getattr(Registry().get('theme_manager'), 'theme_form', None)
        if self.form or not form:
            return
        self.form = form
        self.open_wizard = form.exec
        form.exec = self.run
        if self.switch is None:
            self.switch = make_switch(form, WIZARD)
            self.switch.chosen.connect(self._on_mode)
            form.installEventFilter(self)
        self.switch.show()
        self._place_switch()

    def remove(self):
        """
        Give OpenLP its wizard back.
        """
        if self.form:
            del self.form.exec
            self.form = None
            self.switch.hide()

    def eventFilter(self, watched, event):
        """
        Keep the switch at the top right of the wizard.
        """
        if event.type() in (QtCore.QEvent.Type.Resize, QtCore.QEvent.Type.Show):
            self._place_switch()
        return False

    def _place_switch(self):
        """
        Put the switch in the corner, over the title of the wizard's pages.
        """
        self.switch.adjustSize()
        self.switch.move(self.switch.parent().width() - self.switch.width() - SWITCH_MARGIN, SWITCH_MARGIN)
        self.switch.raise_()

    def _on_mode(self, mode):
        """
        Go on on the canvas.
        """
        if mode == CANVAS:
            self._wants_canvas = True
            self.form.reject()

    def run(self, edit=False):
        """
        Edit the theme that OpenLP gave the wizard, until the user closes the wizard or the canvas.

        :param edit: Whether it is a theme that is saved already.
        """
        settings = Registry().get('settings')
        design = to_design(self.form.theme)
        session = Session(design, design['theme_name'] if edit else None)
        # A new theme first gets a look, unless something of it was made in the wizard
        untouched = None if edit else copy.deepcopy(design)
        try:
            while True:
                if settings.value(MODE_SETTING):
                    result, goes_on = self._run_canvas(session, session.design == untouched)
                else:
                    result, goes_on = self._run_wizard(session)
                if not goes_on:
                    return result
                settings.setValue(MODE_SETTING, not settings.value(MODE_SETTING))
                if untouched:
                    # A name alone is no reason to skip the looks
                    untouched['theme_name'] = session.design['theme_name']
        finally:
            session.close()

    def _run_canvas(self, session, is_untouched):
        """
        Edit on the canvas.

        :return: What the window returned, and whether the user goes on in the wizard.
        """
        for make in (self.make_new_dialog, self.make_editor) if is_untouched else (self.make_editor,):
            window = make(self.form.parent(), session)
            result, wants_wizard = window.exec(), window.wants_wizard
            window.deleteLater()
            if wants_wizard or not result:
                break
        return result, wants_wizard

    def _run_wizard(self, session):
        """
        Edit in OpenLP's own wizard.

        :return: What the wizard returned, and whether the user goes on on the canvas.
        """
        form, manager = self.form, Registry().get('theme_manager')
        new_name = session.design['theme_name']
        design = dict(session.design)
        if design['background_type'] in (*FILE_KINDS, STREAM):
            # The wizard shows the source, which can be an older one
            design['background_source'] = design['background_filename']
        if session.saved_name:
            # It saves the theme with the name it has on disk. Another name is given after that
            design['theme_name'] = session.saved_name
        before = self._load_wizard(design)
        # OpenLP removes this one itself when the wizard saves another
        manager.old_background_image_path = session.background
        self._wants_canvas = False
        self.switch.set_mode(WIZARD)
        result = self.open_wizard(bool(session.saved_name))
        if self._wants_canvas:
            form.update_theme()
            after = dict(to_design(form.theme), theme_name=form.theme_name_edit.text())
            # Only what the user changed, as the wizard cannot show every value
            changes = {name: value for name, value in after.items() if value != before.get(name)}
            if session.saved_name:
                changes.pop('theme_name', None)
            session.design = dict(session.design, **changes)
            return result, True
        if result:
            self._finish_wizard(session, new_name)
        return result, False

    def _load_wizard(self, design):
        """
        Show a design in the wizard.

        :return: The design as the wizard has it when nothing is changed.
        """
        form = self.form
        form.theme = to_theme(design)
        form.can_update_theme = False
        form.set_defaults()
        form.can_update_theme = True
        form.update_theme()
        before = to_design(form.theme)
        form.theme = to_theme(design)
        return dict(before, theme_name=form.theme_name_edit.text())

    def _finish_wizard(self, session, new_name):
        """
        The wizard has saved the theme.

        :param new_name: The name that the user gave the theme on the canvas.
        """
        saved = to_design(self.form.theme)
        is_renamed = session.saved_name and new_name != session.saved_name
        session.design, session.saved_name = saved, saved['theme_name']
        session.background = session._own_background()
        session.old_files |= {session.background} - {None}
        if is_renamed:
            manager = Registry().get('theme_manager')
            manager.load_themes()
            session.design['theme_name'] = new_name
            session.save(self.form.parent())
