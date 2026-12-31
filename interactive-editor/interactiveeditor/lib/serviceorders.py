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
Verse order templates in the service: choosing one for a song, and showing the song in that order.

OpenLP only knows the order in the database, so a song is made again as if that had the order of the template. What was
chosen is an attribute of the service item, which this keeps in service files and when OpenLP replaces the item.
"""
import copy
import functools
import logging

from PyQt5 import QtCore, QtWidgets
from sqlalchemy.orm.attributes import set_committed_value

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry
from openlp.core.lib import ServiceItemContext
from openlp.core.lib.serviceitem import ServiceItem
from openlp.core.ui.servicemanager import ServiceManager
from openlp.plugins.songs.lib import VerseType
from openlp.plugins.songs.lib.db import Song
from openlp.plugins.songs.lib.mediaitem import SongMediaItem

from .common.verseorders import VerseOrderStore, make_verse_order
from .icons import editor_icon

log = logging.getLogger(__name__)

# The attribute of a ServiceItem, and the key in the service file. Do not change it once released.
KEY = 'verse_order_template'


def own_order_name():
    """
    What the order in the database is called, next to the templates.
    """
    return translate('InteractiveEditorPlugin', 'Song\'s Own Order')


def display_order(order):
    """
    An order as OpenLP shows it, in the user's language.

    :param order: The order as it is saved, such as 'v1 c1'
    """
    return ' '.join(VerseType.translated_tag(part[0]).upper() + part[1:].upper() for part in order.split())


# ---- One item --------------------------------------------------------------------------------------------------------

def get_choice(item):
    """
    The template that was chosen for a service item, as a VerseOrder, or None for the song's own order.
    """
    return getattr(item, KEY, None)


def get_song(item):
    """
    The song of a service item, or None when it is not one from the database.
    """
    plugin = Registry().get('songs_plugin')
    if item is None or item.name != 'songs' or not item.edit_id or not plugin:
        return None
    return plugin.manager.get_object(Song, item.edit_id)


def _make_slides(song, choice):
    """
    The slides of a song, as OpenLP and other plugins make them.

    :param song: The Song
    :param choice: The template with the order to use, or None for the song's own
    """
    own_order = song.verse_order
    if choice:
        # Not an edit of the song: SQLAlchemy takes it for what is in the database, so it is never written there
        set_committed_value(song, 'verse_order', choice.order)
    try:
        list_item = QtWidgets.QListWidgetItem()
        list_item.setData(QtCore.Qt.ItemDataRole.UserRole, song.id)
        item = Registry().get('songs').build_service_item(list_item, context=ServiceItemContext.Service)
    finally:
        if choice:
            set_committed_value(song, 'verse_order', own_order)
    return item.slides if item else []


def set_choice(item, choice):
    """
    Give a service item the slides of its song in the order of a template.

    :param item: The ServiceItem
    :param choice: The VerseOrder, or None for the song's own order
    :return: Whether that could be done. If not, the item is as it was
    """
    song = get_song(item)
    slides = _make_slides(song, choice) if song else None
    # Without slides, none of the verses in the order are in the song any more
    if not slides:
        return False
    setattr(item, KEY, choice)
    item.slides = slides
    item._clear_slides_cache()
    item._print_slides = None
    return True


def _latest(item, choice):
    """
    A template as it is now. One that this computer does not have, from a service made elsewhere, stays as it was.
    """
    song = get_song(item)
    orders = VerseOrderStore().load(song) if song else None
    return next((order for order in orders or [] if order.id == choice.id), choice)


# ---- Preview and Live ------------------------------------------------------------------------------------------------

def _same_slide(old_slides, row, new_slides):
    """
    The slide with the same words as one before the order changed: the same time they come up, if they still do.

    :param old_slides: The ``display_slides`` before
    :param row: The number of the slide that is shown
    :param new_slides: The ``display_slides`` now
    :return: Its number, or 0 when the words are gone
    """
    if not 0 <= row < len(old_slides):
        return 0

    def content(slide):
        return slide['verse'], slide['text']
    wanted = content(old_slides[row])
    time = sum(content(slide) == wanted for slide in old_slides[:row])
    rows = [number for number, slide in enumerate(new_slides) if content(slide) == wanted]
    return rows[min(time, len(rows) - 1)] if rows else 0


def _show_again(controller, item):
    """
    Show an item in Preview or Live in its new order, when it is there. A hidden screen stays hidden, and slides that
    play go on.

    :param controller: The slide controller
    :param item: The item, as it is in the service
    """
    if controller is None or controller.service_item is None or controller.service_item != item:
        return
    row = _same_slide(controller.service_item.display_slides, controller.preview_widget.current_slide_number(),
                      item.display_slides)
    play = None
    if controller.is_live and controller.play_slides_loop.isChecked():
        play = controller.on_play_slides_loop
    elif controller.is_live and controller.play_slides_once.isChecked():
        play = controller.on_play_slides_once
    # With this, OpenLP keeps the screen hidden
    Registry().set_flag('replace service manager item', True)
    try:
        controller._process_item(item, row, is_reloading=True)
        if play is not None:
            play(True)
    finally:
        Registry().set_flag('replace service manager item', False)


def choose(positions, choices):
    """
    Give items of the service another order, also where they are shown.

    :param positions: Their positions in the service
    :param choices: The VerseOrder for each, or None for the song's own order
    """
    manager = Registry().get('service_manager')
    selected, _slide = manager.find_service_item()
    changed = [manager.service_items[position]['service_item'] for position, choice in zip(positions, choices)
               if set_choice(manager.service_items[position]['service_item'], choice)]
    if not changed:
        return
    # The slide that was selected can be gone
    manager.repaint_service_list(selected, -1)
    manager.set_modified()
    for item in changed:
        for name in ('preview_controller', 'live_controller'):
            _show_again(Registry().get(name), item)


def update_service(song_id, orders):
    """
    Bring the service up to date after the templates of a song were edited. Items with one that was deleted go back to
    the song's own order.

    :param song_id: The number of the song
    :param orders: All its templates, as VerseOrder
    """
    manager = Registry().get('service_manager')
    by_id = {order.id: order for order in orders}
    changed = {}
    for position, entry in enumerate(manager.service_items if manager else ()):
        item = entry['service_item']
        choice = get_choice(item)
        if choice and item.name == 'songs' and item.edit_id == song_id and by_id.get(choice.id) != choice:
            changed[position] = by_id.get(choice.id)
    if changed:
        choose(list(changed), list(changed.values()))


# ---- The menu --------------------------------------------------------------------------------------------------------

class VerseOrderMenu(RegistryProperties):
    """
    "Verse Order" in the menu of a song in the service.
    """
    def __init__(self):
        """
        Add it to the menu of OpenLP's service manager.
        """
        service_menu = self.service_manager.menu
        self.menu = QtWidgets.QMenu(translate('InteractiveEditorPlugin', '&Verse Order'), service_menu)
        self.menu.setIcon(editor_icon('verse_order'))
        service_menu.insertMenu(self.service_manager.auto_play_slides_menu.menuAction(), self.menu)
        service_menu.aboutToShow.connect(self.fill)

    def remove(self):
        """
        Take it away again.
        """
        self.service_manager.menu.aboutToShow.disconnect(self.fill)
        self.service_manager.menu.removeAction(self.menu.menuAction())
        self.menu.deleteLater()

    def fill(self):
        """
        Offer the templates of the song that was clicked. The menu is only there for songs.
        """
        self.menu.clear()
        position = self.service_manager.find_service_item()[0]
        item = self.service_manager.service_items[position]['service_item'] if position >= 0 else None
        song = get_song(item)
        self.menu.menuAction().setVisible(song is not None)
        if song is None:
            return
        choice, orders = get_choice(item), VerseOrderStore().load(song) or []
        if choice and choice.id not in [order.id for order in orders]:
            # From a service that was made on another computer
            orders.append(choice)
        self.menu.setEnabled(bool(orders))
        group = QtWidgets.QActionGroup(self.menu)
        for order in (None, *orders):
            name = order.name if order else own_order_name()
            shown = display_order(order.order if order else song.verse_order or '')
            # The part after the tab is at the right, where menus have their shortcuts
            action = self.menu.addAction(f'{name}\t{shown}'.replace('&', '&&'))
            action.setCheckable(True)
            action.setChecked(order.id == choice.id if order and choice else order is choice)
            group.addAction(action)
            action.triggered.connect(functools.partial(self.on_chosen, position, order))

    @staticmethod
    def on_chosen(position, order, _checked=False):
        """
        Use a template for the item that was clicked.
        """
        choose([position], [order])


# ---- OpenLP ----------------------------------------------------------------------------------------------------------

def _keep_in_service_files():
    """
    Have service items save, load and pass on what was chosen.
    """
    original_save, original_load = ServiceItem.get_service_repr, ServiceItem.set_from_service
    original_merge = ServiceItem.merge

    @functools.wraps(original_save)
    def get_service_repr(self, lite_save):
        data = original_save(self, lite_save)
        if get_choice(self):
            data['header'][KEY] = dict(get_choice(self)._asdict())
        return data

    @functools.wraps(original_load)
    def set_from_service(self, service_item, *args, **kwargs):
        original_load(self, service_item, *args, **kwargs)
        saved = service_item['serviceitem']['header'].get(KEY)
        setattr(self, KEY, make_verse_order(saved.get('id'), saved.get('name'), saved.get('order'))
                if isinstance(saved, dict) else None)

    @functools.wraps(original_merge)
    def merge(self, other):
        # The song was edited, and OpenLP made it again in its own order
        original_merge(self, other)
        try:
            choice = get_choice(other)
            if choice:
                set_choice(self, _latest(self, choice))
        except Exception:
            log.exception('Could not keep the verse order of a song in the service')

    ServiceItem.get_service_repr = get_service_repr
    ServiceItem.set_from_service = set_from_service
    ServiceItem.merge = merge


def _keep_each_order():
    """
    When a song is edited, OpenLP puts one and the same item in all its places in the service. Give each its own when
    they are not all in the same order.
    """
    original = ServiceManager.replace_service_item

    @functools.wraps(original)
    def replace_service_item(self, new_item):
        old = [(entry, entry['service_item']) for entry in self.service_items
               if entry['service_item'].edit_id == new_item.edit_id and entry['service_item'].name == new_item.name]
        if len(old) < 2 or not any(get_choice(item) for _entry, item in old):
            return original(self, new_item)
        selected, _slide = self.find_service_item()
        for entry, old_item in old:
            item = copy.copy(new_item)
            item.capabilities = list(new_item.capabilities)
            item.merge(old_item)
            # merge() gives it a new one when there is a theme, and then it is not the one that is live any more
            item.unique_identifier = old_item.unique_identifier
            item.render_text_items()
            entry['service_item'] = item
        self.repaint_service_list(selected, -1)
        self.set_modified()
        for entry, _old_item in old:
            self.live_controller.replace_service_manager_item(entry['service_item'])
    ServiceManager.replace_service_item = replace_service_item


def _edit_the_order_in_use():
    """
    When a song is edited from the service, have the editor open with the order it has there. An edit of another one
    does not show in the service, which looks as if it was not saved.
    """
    original = SongMediaItem.on_remote_edit

    @functools.wraps(original)
    def on_remote_edit(self, song_id, preview=False):
        # (OpenLP says "preview" when it is not from the service)
        if not preview:
            manager = Registry().get('service_manager')
            position = manager.find_service_item()[0]
            if 0 <= position < len(manager.service_items):
                self.edit_song_form.order_in_use = get_choice(manager.service_items[position]['service_item'])
        try:
            return original(self, song_id, preview)
        finally:
            self.edit_song_form.order_in_use = None
    SongMediaItem.on_remote_edit = on_remote_edit


def _show_in_list():
    """
    Have the service show the name of the template behind the title of a song.
    """
    original = ServiceManager._repaint_service_list

    @functools.wraps(original)
    def _repaint_service_list(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        tree = self.service_manager_list
        for position, entry in enumerate(self.service_items[:tree.topLevelItemCount()]):
            choice = get_choice(entry['service_item'])
            if choice:
                row = tree.topLevelItem(position)
                row.setText(0, f'{row.text(0)}  \u2022 {choice.name}')
        return result
    ServiceManager._repaint_service_list = _repaint_service_list


def install_service_orders():
    """
    Add the templates to OpenLP's service. This is done once, for as long as it runs, also when the plugin is set to
    inactive: saving a service would otherwise lose what was chosen.
    """
    _keep_in_service_files()
    _keep_each_order()
    _edit_the_order_in_use()
    _show_in_list()
