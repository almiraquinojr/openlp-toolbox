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
The images and videos the user already has in OpenLP's own Images and Media libraries, to choose from as backgrounds.
"""
from collections import namedtuple
from pathlib import Path

from openlp.core.common.registry import Registry

IMAGE, VIDEO = 'image', 'video'
# The plugin that has the library of each kind, by its name in the Registry
PLUGINS = {IMAGE: 'image_plugin', VIDEO: 'media_plugin'}

# A file in a library, and a small picture of it or None
LibraryFile = namedtuple('LibraryFile', ['path', 'picture'])


def _library_plugin(kind):
    """
    OpenLP's plugin with the images or videos, or None when it is switched off.
    """
    plugin = Registry().get(PLUGINS[kind])
    return plugin if plugin and plugin.is_active() and plugin.media_item else None


def has_library(kind):
    """
    Whether OpenLP has the library: its plugin can be inactive.

    :param kind: IMAGE or VIDEO
    """
    return _library_plugin(kind) is not None


def _image_picture(media_item, item, path):
    """
    The file to show an image with: the small picture OpenLP has made, or else the image.
    """
    # OpenLP made this small one for its own list
    thumbnail = media_item.generate_thumbnail_path(item)
    return thumbnail if thumbnail.is_file() else path


def list_library(kind, suffixes):
    """
    The files in one of OpenLP's libraries that are on this computer, by name. Videos have no picture.

    :param kind: IMAGE or VIDEO
    :param suffixes: The files that can be used, such as '.mp4': the Media library has sound and streams too
    :return: A list of LibraryFile
    """
    plugin = _library_plugin(kind)
    if not plugin:
        return []
    media_item = plugin.media_item
    files = []
    for item in plugin.manager.get_all_objects(media_item.item_class):
        path = Path(item.file_path)
        if path.suffix.lower() in suffixes and path.is_file():
            files.append(LibraryFile(path, _image_picture(media_item, item, path) if kind == IMAGE else None))
    return sorted(files, key=lambda file: file.path.name.lower())
