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
Where the stages are on the network.
"""
import socket

import qrcode
from PyQt5 import QtGui

from openlp.core.common import get_network_interfaces
from openlp.core.common.registry import Registry


def _main_address():
    """
    The address of this computer on the network it uses, as it can have more, such as of virtual machines.
    """
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            # Nothing is sent: this only looks up which network it would be
            probe.connect(('10.255.255.255', 1))
            return probe.getsockname()[0]
    except OSError:
        return ''


def get_addresses():
    """
    The addresses of this computer that OpenLP answers to, the most likely one first.
    """
    chosen = Registry().get('settings').value('api/ip address')
    if chosen and chosen != '0.0.0.0':
        return [chosen]
    addresses = [interface['ip'] for interface in get_network_interfaces().values()]
    main = _main_address()
    return sorted(set(addresses) | ({main} - {''}), key=lambda address: (address != main, address)) or ['127.0.0.1']


def get_url(address, slug):
    """
    The address of a stage.

    :param address: The IP address of this computer.
    :param slug: The folder of the stage.
    """
    port = Registry().get('settings').value('api/port')
    return f'http://{address}:{port}/stage/{slug}/'


def make_qr_code(text, size):
    """
    :param int size: The width and height of the picture, at most.
    """
    code = qrcode.QRCode(border=2)
    code.add_data(text)
    rows = code.get_matrix()
    image = QtGui.QImage(len(rows), len(rows), QtGui.QImage.Format.Format_RGB32)
    for y, row in enumerate(rows):
        for x, is_dark in enumerate(row):
            image.setPixelColor(x, y, QtGui.QColor('black' if is_dark else 'white'))
    # Whole pixels, as it is hard to scan otherwise
    scale = max(1, size // len(rows))
    return QtGui.QPixmap.fromImage(image.scaled(len(rows) * scale, len(rows) * scale))
