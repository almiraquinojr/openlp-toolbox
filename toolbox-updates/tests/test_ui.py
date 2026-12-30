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
Tests for the plugin and its window.
"""
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from PyQt5 import QtCore, QtWidgets

from toolboxupdates import toolboxupdatesplugin
from toolboxupdates.lib import updatesdialog
from toolboxupdates.lib.updates import PluginInfo, UpdateError
from toolboxupdates.lib.updatesdialog import UpdatesDialog
from toolboxupdates.toolboxupdatesplugin import ToolboxUpdatesPlugin, UpdateChecker


def info(latest='0.4.1', **changes):
    return PluginInfo(name='songsync', title='SongSync', installed='0.4.0', latest=latest, release='1', sha256='',
                      **changes)


def new_info(name='tweaks', **changes):
    return PluginInfo(name=name, title=name.title(), installed='', latest='0.1.0', release='1', sha256='',
                      description='What it does', **changes)


def tick(dialog, row, is_ticked=True):
    dialog.more_list.topLevelItem(row).setCheckState(0, QtCore.Qt.Checked if is_ticked else QtCore.Qt.Unchecked)


def shown(dialog):
    item = dialog.plugin_list.topLevelItem(0)
    return [item.text(column) for column in range(3)]


@pytest.fixture
def make_dialog(settings, qtbot):
    def make(*plugins, updater=None):
        dialog = UpdatesDialog(None, updater or MagicMock(), list(plugins), True)
        qtbot.addWidget(dialog)
        dialog.show()
        return dialog
    settings._main_window = None
    return make


@pytest.fixture
def checker(settings):
    plugin = MagicMock(settings=settings, main_window=None)
    with patch.object(toolboxupdatesplugin.AppLocation, 'get_data_path'):
        checker = UpdateChecker(plugin)
    checker.updater = MagicMock()
    checker.show_dialog = MagicMock()
    return checker


def test_up_to_date(make_dialog):
    # GIVEN: A plugin without an update
    # WHEN: The window opens
    dialog = make_dialog(info('0.4.0'))

    # THEN: It says so, and there is nothing to update
    assert shown(dialog) == ['SongSync', '0.4.0', 'Up to date']
    assert not dialog.update_button.isVisible()
    assert not dialog.more_list.isVisible()


def test_needs_another_openlp(make_dialog):
    # GIVEN: An update that is not for this OpenLP
    # WHEN: The window opens
    dialog = make_dialog(info(is_supported=False))

    # THEN: It says why the plugin is not updated, and there is nothing to update
    assert shown(dialog)[2] == '0.4.1 needs another OpenLP'
    assert not dialog.update_button.isVisible()


def test_update(make_dialog, qtbot):
    # GIVEN: The window with a plugin that has an update
    updater = MagicMock()
    plugin = info()
    dialog = make_dialog(plugin, updater=updater)
    assert shown(dialog)[2] == '0.4.1'

    # WHEN: The update is started, and the window is closed before it is done
    dialog.update_button.click()
    dialog.reject()

    # THEN: The window stays open until the update is downloaded
    assert dialog.isVisible(), 'it stays open while downloading'
    qtbot.waitUntil(lambda: not dialog.is_downloading)
    updater.download.assert_called_once_with(plugin)
    assert shown(dialog)[2] == '0.4.1, when OpenLP closes'
    assert not dialog.update_button.isVisible()

    # WHEN: It is closed after that
    dialog.close_button.click()

    # THEN: It closes
    assert not dialog.isVisible()


@pytest.mark.parametrize('error, text', [
    (UpdateError('No internet'), 'No internet'), (RuntimeError('bug'), 'Something went wrong')])
def test_update_fails(make_dialog, qtbot, error, text):
    # GIVEN: An update that cannot be downloaded
    dialog = make_dialog(info(), updater=MagicMock(download=MagicMock(side_effect=error)))

    # WHEN: The update is started
    dialog.update_button.click()
    qtbot.waitUntil(lambda: not dialog.is_downloading)

    # THEN: The window says what went wrong
    assert dialog.message_label.text().startswith(text)
    assert dialog.update_button.isVisible(), 'it can be tried again'


def test_add_plugins(make_dialog, qtbot):
    # GIVEN: The window with two plugins that are not installed
    updater = MagicMock()
    plugins = [info('0.4.0'), new_info('tweaks'), new_info('wpsoffice')]
    dialog = make_dialog(*plugins, updater=updater)
    assert dialog.plugin_list.topLevelItemCount() == 1
    assert [dialog.more_list.topLevelItem(0).text(column) for column in (0, 1)] == ['Tweaks 0.1.0', 'What it does']

    # THEN: None is chosen for the user
    assert dialog.update_button.isVisible() and not dialog.update_button.isEnabled()

    # WHEN: One is ticked, and installed
    tick(dialog, 1)
    assert dialog.update_button.isEnabled() and dialog.update_button.text() == '&Install'
    dialog.update_button.click()
    qtbot.waitUntil(lambda: not dialog.is_downloading)

    # THEN: Only that one is downloaded, and the other one can still be added
    updater.download.assert_called_once_with(plugins[2])
    item = dialog.plugin_list.topLevelItem(1)
    assert [item.text(column) for column in range(3)] == ['Wpsoffice', 'Not yet', '0.1.0, when OpenLP closes']
    assert dialog.more_list.topLevelItemCount() == 1 and not dialog.update_button.isEnabled()


def test_update_and_add(make_dialog, qtbot):
    # GIVEN: The window with an update and a plugin that is not installed
    updater = MagicMock()
    plugins = [info(), new_info()]
    dialog = make_dialog(*plugins, updater=updater)

    # WHEN: The plugin is ticked, unticked and ticked
    texts = [dialog.update_button.text()]
    for is_ticked in (True, False, True):
        tick(dialog, 0, is_ticked)
        texts.append(dialog.update_button.text())

    # THEN: The button says what it does
    assert texts == ['&Update', '&Update and Install', '&Update', '&Update and Install']

    # WHEN: The button is clicked
    dialog.update_button.click()
    qtbot.waitUntil(lambda: not dialog.is_downloading)

    # THEN: Both are downloaded
    assert [call.args[0] for call in updater.download.call_args_list] == plugins


def test_add_fails(make_dialog, qtbot):
    # GIVEN: A plugin that cannot be downloaded
    dialog = make_dialog(new_info(), updater=MagicMock(download=MagicMock(side_effect=UpdateError('No internet'))))

    # WHEN: It is ticked and installed
    tick(dialog, 0)
    dialog.update_button.click()
    qtbot.waitUntil(lambda: not dialog.is_downloading)

    # THEN: The window says what went wrong, and the plugin is still ticked
    assert dialog.message_label.text() == 'No internet'
    assert dialog.ticked_plugins() == dialog.plugins and dialog.update_button.isEnabled()


def test_new_plugin_is_offered_once(checker, settings, qtbot):
    # GIVEN: A plugin that is not installed, and a window that is closed at once
    del checker.show_dialog
    checker.updater.check.return_value = [info('0.4.0'), new_info()]
    with patch.object(toolboxupdatesplugin, 'UpdatesDialog') as dialog:
        dialog.return_value.check_on_start_box.isChecked.return_value = True

        # WHEN: The updates are checked
        checker.check(is_asked=False)
        qtbot.waitUntil(lambda: dialog.return_value.deleteLater.called)

        # THEN: The plugins are remembered
        assert settings.value('toolbox_updates/known plugins') == 'songsync tweaks'

        # WHEN: The updates are checked again, also after an installed plugin was removed
        checker.updater.check.return_value = [new_info('songsync'), new_info()]
        checker.on_checked(checker.updater.check())

        # THEN: The window does not open again
        assert dialog.call_count == 1

        # WHEN: There is another new plugin
        checker.on_checked([new_info(), new_info('stagedesigner')])

        # THEN: It does
        assert dialog.call_count == 2


def test_check_once_a_day(checker, settings, qtbot):
    # GIVEN: An update to be found
    checker.updater.check.return_value = [info()]

    # WHEN: OpenLP starts
    checker.check_on_start()

    # THEN: The window opens, and the day is remembered
    qtbot.waitUntil(lambda: checker.show_dialog.called)
    assert settings.value('toolbox_updates/last check') == date.today().isoformat()
    qtbot.waitUntil(lambda: not updatesdialog.is_busy())

    # WHEN: OpenLP starts again on that day
    checker.check_on_start()

    # THEN: Nothing is checked
    assert not updatesdialog.is_busy()


def test_check_turned_off(checker, settings):
    # GIVEN: The check at the start is turned off
    settings.setValue('toolbox_updates/check on start', False)

    # WHEN: OpenLP starts
    checker.check_on_start()

    # THEN: Nothing is checked
    assert not updatesdialog.is_busy()


@pytest.mark.parametrize('is_asked', [True, False])
def test_nothing_new(checker, qtbot, is_asked):
    # GIVEN: A plugin without an update
    checker.updater.check.return_value = [info('0.4.0')]

    # WHEN: The updates are checked
    checker.check(is_asked)
    qtbot.waitUntil(lambda: not updatesdialog.is_busy())

    # THEN: The window only opens when the user asked for the check
    assert checker.show_dialog.called is is_asked


def test_update_after_check(checker, qtbot):
    """The window opens when the thread of the check is gone, as the download needs one too"""
    # GIVEN: An update to be found, and a window that is clicked through by itself
    del checker.show_dialog
    checker.updater.check.return_value = [info()]
    seen = []

    class WatchedDialog(UpdatesDialog):
        def __init__(self, *args):
            seen.append(updatesdialog.is_busy())
            super().__init__(*args)

    def click():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is None:
            return
        if dialog.update_button.isVisible():
            dialog.update_button.click()
        elif not dialog.is_downloading:
            seen.append(shown(dialog)[2])
            dialog.reject()
    timer = QtCore.QTimer()
    timer.timeout.connect(click)
    timer.start(50)

    # WHEN: The updates are checked
    with patch.object(toolboxupdatesplugin, 'UpdatesDialog', WatchedDialog):
        checker.check(is_asked=False)
        qtbot.waitUntil(lambda: len(seen) == 2)
    timer.stop()

    # THEN: The thread was free when the window opened, and the update was downloaded
    assert seen == [False, '0.4.1, when OpenLP closes']


@pytest.mark.parametrize('is_asked', [True, False])
def test_offline(checker, settings, qtbot, is_asked):
    """Only told when asked, and tried again at the next start"""
    # GIVEN: No internet
    checker.updater.check.side_effect = UpdateError('No internet')

    # WHEN: The updates are checked
    with patch.object(QtWidgets.QMessageBox, 'warning') as warning:
        checker.check(is_asked)
        qtbot.waitUntil(lambda: not updatesdialog.is_busy())

    # THEN: Only a user who asked is told, and the check does not count for today
    assert warning.called is is_asked
    assert settings.value('toolbox_updates/last check') == ''


def test_plugin(settings, state, registry, qtbot):
    # GIVEN: The plugin with its action in the Tools menu
    registry.register('main_window', None)
    menu = QtWidgets.QMenu()
    qtbot.addWidget(menu)
    plugin = ToolboxUpdatesPlugin()
    plugin.add_tools_menu_item(menu)

    # THEN: The action is hidden while the plugin is not active
    assert plugin.name == 'toolbox_updates' and not plugin.check_action.isVisible()

    # WHEN: The plugin is switched on, off and on again
    with patch.object(toolboxupdatesplugin.atexit, 'register') as register:
        plugin.initialise()
        plugin.finalise()
        plugin.initialise()

    # THEN: Updates are installed at the exit once, and the action is shown
    register.assert_called_once_with(plugin.checker.updater.install_ready)
    assert plugin.check_action.isVisible()
