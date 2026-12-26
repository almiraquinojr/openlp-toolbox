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

One is only copied to the plugin's folder once it is used. Until then it is ``file:<path>``, which is never saved.
"""
from collections import namedtuple
from pathlib import Path

from .backgrounds import IMAGE, IMAGE_SUFFIXES, VIDEO, VIDEO_SUFFIXES, media_folder, still_paths
from .common import library

FILE = 'file:'
# What a kind of background is in the libraries, and the files that can be used
LIBRARIES = {IMAGE: (library.IMAGE, IMAGE_SUFFIXES), VIDEO: (library.VIDEO, VIDEO_SUFFIXES)}

# A file in a library: what it is as a background, and the path of a small picture of it or None
LibraryFile = namedtuple('LibraryFile', ['background', 'picture'])


def has_library(kind):
    """
    Whether OpenLP has the library: its plugin can be inactive.

    :param kind: IMAGE or VIDEO
    """
    return library.has_library(LIBRARIES[kind][0])


def library_path(background):
    """
    The path of a background that is still in a library, otherwise None.
    """
    return Path(background[len(FILE):]) if background and background.startswith(FILE) else None


def _video_picture(path):
    """
    The file to show a video with, or None when it has no still.
    """
    # OpenLP has no pictures of videos, and making one takes seconds. Those that were used before have one
    copy = media_folder() / path.name
    still = still_paths(copy)[1]
    return still if still.is_file() and copy.is_file() and copy.stat().st_size == path.stat().st_size else None


def list_library(kind):
    """
    The files in one of OpenLP's libraries that are on this computer, by name.

    :param kind: IMAGE or VIDEO
    :return: A list of LibraryFile
    """
    return [LibraryFile(FILE + str(file.path), _video_picture(file.path) if kind == VIDEO else file.picture)
            for file in library.list_library(*LIBRARIES[kind])]
