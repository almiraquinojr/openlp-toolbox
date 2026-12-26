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
The pictures in the areas of a theme. They are in the theme's own file, as OpenLP only takes the background along when
it copies or renames a theme.
"""
import base64
import hashlib
import re

from PyQt5 import QtCore, QtGui

from .common.design import IMAGE_NAME

# The name in the file of a theme: a list of {'name', 'data'}. Blocks refer to the names
PICTURES = 'designer_pictures'
TYPES = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp'}
BASE64 = re.compile(r'[A-Za-z0-9+/]+={0,2}')
# In bytes: up to where a file is kept as it is, and what a theme can have for each picture
SMALL_SIZE = 500 * 1024
MAX_SIZE = 8 * 1024 * 1024
MAX_WIDTH, MAX_HEIGHT = 1920, 1080


class PictureError(Exception):
    """
    A file cannot be used as a picture. The text is Qt's reason.
    """


def clean_pictures(pictures):
    """
    The pictures that can be used, whatever is in the file: a theme can come from someone else.
    """
    result, used = [], set()
    for picture in (pictures if isinstance(pictures, list) else [])[:100]:
        picture = picture if isinstance(picture, dict) else {}
        name, data = picture.get('name'), picture.get('data')
        if isinstance(name, str) and IMAGE_NAME.fullmatch(name) and name not in used and isinstance(data, str) and \
                len(data) <= MAX_SIZE * 4 / 3 + 4 and BASE64.fullmatch(data):
            used.add(name)
            result.append({'name': name, 'data': data})
    return result


def used_pictures(pictures, blocks):
    """
    Only the pictures that blocks have.
    """
    names = {block['options'].get('file') for block in blocks}
    return [picture for picture in pictures if picture['name'] in names]


def as_addresses(pictures):
    """
    What the page shows for each name.
    """
    return {picture['name']: f"data:{TYPES[picture['name'].rpartition('.')[2]]};base64,{picture['data']}"
            for picture in pictures}


def read_picture(path):
    """
    Make a picture for a theme of a file. A large one is made no larger than a screen.

    :return: The picture, and its width and height.
    """
    reader = QtGui.QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise PictureError(reader.errorString())
    size = image.width(), image.height()
    suffix = path.suffix.lower().lstrip('.')
    if suffix in TYPES and path.stat().st_size <= SMALL_SIZE:
        # As it is, so that it can also move
        content = path.read_bytes()
    else:
        if image.width() > MAX_WIDTH or image.height() > MAX_HEIGHT:
            image = image.scaled(MAX_WIDTH, MAX_HEIGHT, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                 QtCore.Qt.TransformationMode.SmoothTransformation)
        suffix, content = 'png', _encode(image, 'PNG')
        if len(content) > SMALL_SIZE and not image.hasAlphaChannel():
            suffix, content = 'jpg', _encode(image, 'JPG', 92)
    if not content or len(content) > MAX_SIZE:
        raise PictureError(path.name)
    # The same picture has the same name, so a theme has it once
    name = f'{hashlib.sha256(content).hexdigest()[:20]}.{suffix}'
    return {'name': name, 'data': base64.b64encode(content).decode('ascii')}, size


def _encode(image, kind, quality=-1):
    """
    The content of a file with an image.
    """
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, kind, quality)
    return bytes(buffer.data())
