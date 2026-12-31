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
The entries in the menu of the service items, and showing what was chosen in the list.
"""
import html

import qtawesome as qta
from PyQt5 import QtWidgets

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.lib.ui import create_widget_action

from .actions import count_text, describe, get_actions, set_actions
from .actionsitem import ICON, is_actions_item, make_actions_item
from .automationdialog import AutomationDialog, end_text, find_target, menu_text
from .clock import show_time
from .countdown import fill_item, get_countdown, make_item
from .countdowndialog import CountdownDialog
from .ending import actions_for, get_ending, get_start
from .sectionlist import SectionList
from .templates import load_templates

# Of the button in the toolbar
LIST_NAME = 'automationList'


class ServiceList(RegistryProperties):
    """
    Adds to OpenLP's service manager.
    """
    def __init__(self, icon, countdown_icon, on_changed, action_runner):
        """
        :param icon: The menu's icon for the automation of an item.
        :param countdown_icon: The icon for countdowns.
        :param on_changed: Called when the user chose for an item.
        :param action_runner: The ``ActionRunner``.
        """
        self.icon = icon
        self.countdown_icon = countdown_icon
        self.on_changed = on_changed
        self.action_runner = action_runner
        self.action = None
        self.open_action = None
        self.edit_action = None
        self.add_action = None
        self.add_actions_action = None
        self.list_action = None
        self.list = None
        self.templates_menu = None
        self.sections = None

    def add(self):
        """
        Add to the menu and the toolbar, and show what was chosen in the service.
        """
        manager = self.service_manager
        self.action = create_widget_action(manager.menu, text=translate('ServiceAutomationPlugin', 'Au&tomation...'),
                                           icon=self.icon, triggers=self.on_choose)
        self.edit_action = create_widget_action(
            manager.menu, text=translate('ServiceAutomationPlugin', 'Edit &Countdown...'), icon=self.countdown_icon,
            triggers=self.on_edit_countdown)
        for action in (self.edit_action, self.action):
            # create_widget_action() puts it at the end
            manager.menu.removeAction(action)
            manager.menu.insertAction(manager.auto_play_slides_menu.menuAction(), action)
        manager.menu.aboutToShow.connect(self.on_menu)
        # The button of the toolbar has the same action as the menu
        manager.menu.aboutToHide.connect(self.restore_menu)
        # One button with a list, as there is little room in the toolbar
        self.list = QtWidgets.QMenu(self.main_window)
        self.add_action = create_widget_action(
            self.list, text=translate('ServiceAutomationPlugin', 'Add &Countdown...'), icon=self.countdown_icon,
            triggers=self.on_add_countdown)
        self.add_actions_action = create_widget_action(
            self.list, text=translate('ServiceAutomationPlugin', 'Add &Actions...'), icon=qta.icon(ICON),
            triggers=self.on_add_actions)
        self.templates_menu = self.list.addMenu(translate('ServiceAutomationPlugin', 'Add From &Template'))
        self.list.aboutToShow.connect(self.show_templates)
        self.list.addSeparator()
        self.open_action = create_widget_action(
            self.list, text=translate('ServiceAutomationPlugin', 'A&utomation of the Service...'), icon=self.icon,
            triggers=self.on_choose)
        self.list_action = manager.toolbar.add_toolbar_action(
            LIST_NAME, text=translate('ServiceAutomationPlugin', 'Automation'), icon=self.icon,
            tooltip=translate('ServiceAutomationPlugin', 'Have the service do something by itself.'))
        # It was put at the end, where it would be hidden first when there is little room
        manager.toolbar.removeAction(self.list_action)
        manager.toolbar.insertAction(manager.toolbar.actions['theme_label'], self.list_action)
        self.list_action.setMenu(self.list)
        manager.toolbar.widgetForAction(self.list_action).setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.live_text, self.live_icon = manager.make_live_action.text(), manager.make_live_action.icon()
        self.action_runner.runs_changed.connect(self.show_running)
        self.sections = SectionList()
        self.sections.add()
        original_repaint = manager._repaint_service_list

        def repaint():
            self.sections.before_repaint()
            result = original_repaint()
            self.show_choices()
            return result
        manager._repaint_service_list = repaint
        self.show_choices()

    def remove(self):
        """
        Take all of that away again.
        """
        manager = self.service_manager
        manager.menu.aboutToShow.disconnect(self.on_menu)
        manager.menu.aboutToHide.disconnect(self.restore_menu)
        for action in (self.edit_action, self.action):
            manager.menu.removeAction(action)
            action.deleteLater()
        manager.toolbar.removeAction(self.list_action)
        del manager.toolbar.actions[LIST_NAME]
        self.list_action.deleteLater()
        # With the actions in it
        self.list.deleteLater()
        self.action = self.edit_action = self.add_action = self.add_actions_action = self.open_action = None
        self.list_action = self.list = self.templates_menu = None
        self.restore_menu()
        self.action_runner.runs_changed.disconnect(self.show_running)
        self.sections.remove()
        self.sections = None
        # Uncovers the class's own method
        del manager._repaint_service_list
        manager.repaint_service_list(manager.find_service_item()[0], -1)

    def on_menu(self):
        """
        Only offer what is possible with the item that was clicked.
        """
        item = self.service_manager.get_service_item()
        self.action.setVisible(bool(item))
        self.edit_action.setVisible(bool(item) and get_countdown(item) is not None)
        self.restore_menu()
        if item and is_actions_item(item):
            manager = self.service_manager
            # OpenLP decides about these two each time. The rest is up to restore_menu().
            for action in (manager.create_custom_action, manager.theme_menu.menuAction()):
                action.setVisible(False)
            manager.preview_action.setVisible(False)
            manager.make_live_action.setText(translate('ServiceAutomationPlugin', '&Run Actions'))
            manager.make_live_action.setIcon(qta.icon(ICON))

    def restore_menu(self):
        """
        Have the menu as OpenLP made it.
        """
        manager = self.service_manager
        manager.preview_action.setVisible(True)
        manager.make_live_action.setText(self.live_text)
        manager.make_live_action.setIcon(self.live_icon)

    def on_choose(self, checked=False):
        """
        Let the user choose what the items do by themselves, beginning with the selected one.
        """
        manager = self.service_manager
        items = [entry['service_item'] for entry in manager.service_items]
        if not items:
            return
        # Without a selection, with the first one
        dialog = AutomationDialog(self.main_window, items, max(manager.find_service_item()[0], 0),
                                  manager.settings.value('core/loop delay'), self.action_runner)
        if dialog.exec() and dialog.has_changed():
            manager.repaint_service_list(dialog.position, -1)
            manager.set_modified()
            self.on_changed()
        dialog.deleteLater()

    def on_add_actions(self, checked=False):
        """
        Let the user make an item that only does actions, and add it to the service.
        """
        manager = self.service_manager
        item = make_actions_item(translate('ServiceAutomationPlugin', 'Actions'))
        items = [*(entry['service_item'] for entry in manager.service_items), item]
        dialog = AutomationDialog(self.main_window, items, len(items) - 1, manager.settings.value('core/loop delay'),
                                  self.action_runner)
        dialog.name_edit.selectAll()
        dialog.name_edit.setFocus()
        if dialog.exec():
            manager.add_service_item(item, expand=False)
            self.on_changed()
        dialog.deleteLater()

    def show_templates(self):
        """
        Offer the templates that there are now.
        """
        templates = load_templates(self.settings)
        self.templates_menu.clear()
        self.templates_menu.setEnabled(bool(templates))
        for name, actions in templates.items():
            self.templates_menu.addAction(menu_text(name), lambda name=name, actions=actions: self.on_add_template(
                name, actions))

    def on_add_template(self, name, actions):
        """
        Add an item that does the actions of a template.
        """
        item = make_actions_item(name)
        set_actions(item, actions)
        self.service_manager.add_service_item(item, expand=False)

    def on_add_countdown(self, checked=False):
        """
        Let the user make a countdown, and add it to the service.
        """
        dialog = CountdownDialog(self.main_window, self.theme_manager.get_theme_names())
        if dialog.exec():
            self.service_manager.add_service_item(make_item(dialog.countdown(), dialog.theme()))
        dialog.deleteLater()

    def on_edit_countdown(self, checked=False):
        """
        Let the user change the selected countdown, also while it is live.
        """
        manager = self.service_manager
        position = manager.find_service_item()[0]
        if position == -1:
            return
        item = manager.service_items[position]['service_item']
        dialog = CountdownDialog(self.main_window, self.theme_manager.get_theme_names(), get_countdown(item),
                                 item.theme)
        if dialog.exec():
            fill_item(item, dialog.countdown(), dialog.theme())
            manager.repaint_service_list(position, -1)
            manager.set_modified()
            # Only does something when it is live: it starts again with the new time
            manager.live_controller.replace_service_manager_item(item)
        dialog.deleteLater()

    def describe(self, item, items):
        """
        :return: A few words on what happens when an item ends, or None.
        """
        ending = get_ending(item)
        if ending is None or ending.action not in actions_for(item):
            return None
        return end_text(ending.action, find_target(ending, items), items)

    def show_choices(self):
        """
        Show when an item starts before its title, and what it does behind it.
        """
        manager = self.service_manager
        items = [entry['service_item'] for entry in manager.service_items]
        self.open_action.setEnabled(bool(items))
        self.action_runner.stop_removed_items(items)
        tree = manager.service_manager_list
        for position, item in enumerate(items[:tree.topLevelItemCount()]):
            row = tree.topLevelItem(position)
            # With what other plugins show there, such as the verse order of a song
            title = row.text(0)
            tips = [row.toolTip(0)] if row.toolTip(0) else []
            start, end = get_start(item), self.describe(item, items)
            if start is not None:
                tips.append('<strong>{label}</strong> {time}'.format(
                    label=translate('ServiceAutomationPlugin', 'Starts at:'), time=html.escape(show_time(start))))
            actions = get_actions(item)
            if actions:
                tips.append('<strong>{label}</strong><br>{text}'.format(
                    label=translate('ServiceAutomationPlugin', 'What it does:') if is_actions_item(item) else
                    translate('ServiceAutomationPlugin', 'When it goes live:'),
                    text='<br>'.join(html.escape(describe(action)) for action in actions)))
            if end is not None:
                tips.append('<strong>{label}</strong> {text}'.format(
                    label=translate('ServiceAutomationPlugin', 'When everything is done:') if is_actions_item(item) else
                    translate('ServiceAutomationPlugin', 'When it ends:'), text=html.escape(end)))
            if start is not None or end is not None or actions:
                row.setText(0, self.row_text(item, items, title))
                row.setToolTip(0, '<br>'.join(tips))
            if is_actions_item(item):
                # It has no slides to choose from
                row.takeChildren()
                if self.action_runner.is_running(item):
                    row.setText(0, self.row_text(item, items, title))

    def row_text(self, item, items, title=None):
        """
        :param item: The item.
        :param items: All items of the service.
        :param title: What it is called without automation, when that is not just its title.
        :return: What an item is called in the service.
        """
        text = title or item.get_display_title()
        if get_start(item) is not None:
            text = f'{show_time(get_start(item))}  {text}'
        if self.action_runner.is_running(item):
            running = translate('ServiceAutomationPlugin', 'running...')
            return f'{text}  \u2022 {running}'
        if get_actions(item):
            text = f'{text}  \u2022 {count_text(get_actions(item))}'
        end = self.describe(item, items)
        return text if end is None else f'{text}  \u2192 {end}'

    def show_running(self):
        """
        Show which items are doing their actions. Drawing the whole list again would change the selection.
        """
        items = [entry['service_item'] for entry in self.service_manager.service_items]
        tree = self.service_manager.service_manager_list
        for position, item in enumerate(items[:tree.topLevelItemCount()]):
            if is_actions_item(item):
                tree.topLevelItem(position).setText(0, self.row_text(item, items))
