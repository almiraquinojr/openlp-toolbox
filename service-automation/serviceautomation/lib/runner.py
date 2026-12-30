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
Does the actions of the items that go live, and tells the user above the service when one did not work.
"""
import logging
import threading

import requests
from PyQt5 import QtCore

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry

from .actions import START, Kind
from .notice import NoticeBar
from .obs import ObsClient, ObsError, ObsState

log = logging.getLogger(__name__)

WEB_SECONDS = 5
WEB_SCHEMES = ('http://', 'https://')


class ActionRunner(QtCore.QObject, RegistryProperties):
    """
    Nothing here waits: whether an action worked is known later.
    """
    # What to tell the user, when an action did not work
    failed = QtCore.pyqtSignal(str)
    # From the thread of a web address: the number of the action, and whether it worked
    _called = QtCore.pyqtSignal(int, bool)

    def __init__(self):
        """
        It does nothing with OBS before start().
        """
        super().__init__()
        self.obs = ObsClient()
        self.obs.answered.connect(self.on_answered)
        self._called.connect(self.on_called)
        # The actions of which it is not known yet whether they worked
        self.pending = {}
        self.web_number = 0
        # The last action of each sort, as an older one that did not work does not matter anymore
        self.latest = {}
        # What did not work, and can be tried again
        self.failures = {}
        self.notice = None

    def start(self):
        """
        Connect with OBS if the user set that up, and add the notice above the service.
        """
        self.notice = NoticeBar(self.service_manager, translate('ServiceAutomationPlugin', 'Try Again'), self.try_again,
                                self.dismiss)
        self.connect_obs()

    def stop(self):
        """
        Disconnect, and take the notice away.
        """
        self.obs.stop()
        self.pending.clear()
        self.notice.remove()
        self.notice = None

    def connect_obs(self):
        """
        Use what is in the settings now.
        """
        settings = self.settings
        self.obs.start(settings.value('service_automation/obs address') if
                       settings.value('service_automation/use obs') else None,
                       settings.value('service_automation/obs port'), settings.value('service_automation/obs password'))

    def item_is_live(self, actions):
        """
        Do the actions of an item that was made live.

        :param actions: A list with each ``ItemAction``.
        """
        # That was for the item before
        for sort in [sort for sort in self.failures if sort[0] == Kind.Web]:
            del self.failures[sort]
        self.show_failures()
        self.run(actions)

    def run(self, actions):
        """
        Do some actions, in their order.

        :param actions: A list with each ``ItemAction``.
        """
        for action in actions:
            log.info('Action: %s', action.kind)
            if action.kind == Kind.Alert:
                Registry().execute('alerts_text', [action.value])
            elif action.kind == Kind.Web:
                self.call(action)
            elif self.obs.state == ObsState.NotSetUp:
                # Such as a computer on which the service is only prepared
                log.info('OBS is not set up on this computer')
            elif action.kind == Kind.Scene:
                self.expect(self.obs.send('SetCurrentProgramScene', {'sceneName': action.value}), action)
            else:
                self.expect(self.obs.send('StartRecord' if action.value == START else 'StopRecord'), action)

    def expect(self, number, action):
        """
        Remember what an answer will be about.
        """
        self.pending[number] = action
        self.latest[self.sort_of(action)] = number

    @staticmethod
    def sort_of(action):
        """
        Actions of the same sort replace each other: the scene of the item before does not matter anymore.
        """
        return action.kind, action.value if action.kind == Kind.Web else None

    def call(self, action):
        """
        Ask for a web address, in a thread as that can take a while.
        """
        # OBS has the positive numbers
        self.web_number -= 1
        number = self.web_number
        self.expect(number, action)

        def work():
            works = False
            try:
                if action.value.lower().startswith(WEB_SCHEMES):
                    with requests.get(action.value, timeout=WEB_SECONDS, stream=True) as answer:
                        works = answer.ok
            except (requests.RequestException, ValueError) as error:
                # Without the address, which can have a password in it
                log.warning('A web address did not answer: %s', type(error).__name__)
            try:
                self._called.emit(number, works)
            except RuntimeError:
                # OpenLP was closed in the meantime
                pass
        threading.Thread(target=work, name='service-automation-web', daemon=True).start()

    def on_called(self, number, works):
        """
        A web address answered, or did not.
        """
        self.finish(number, None if works else translate('ServiceAutomationPlugin', 'The web address did not work'))

    def on_answered(self, number, error):
        """
        OBS answered, or did not.

        :param number: The number that ``ObsClient.send()`` gave.
        :param error: None, or an ``ObsError``.
        """
        action = self.pending.get(number)
        if action is None:
            return
        if error is None:
            text = None
        elif error == ObsError.NoScene:
            text = translate('ServiceAutomationPlugin', 'OBS has no scene "{name}"').format(name=action.value)
        elif error == ObsError.Refused:
            text = translate('ServiceAutomationPlugin', 'OBS could not do it')
        elif self.obs.state == ObsState.WrongPassword:
            text = translate('ServiceAutomationPlugin', 'OBS did not accept the password')
        else:
            text = translate('ServiceAutomationPlugin', 'OBS did not answer')
        self.finish(number, text)

    def finish(self, number, text):
        """
        It is known now whether an action worked.

        :param number: The number of the action.
        :param text: What to tell the user, or None when it worked.
        """
        action = self.pending.pop(number, None)
        if action is None or self.latest.get(self.sort_of(action)) != number:
            return
        if text is None:
            self.failures.pop(self.sort_of(action), None)
        else:
            self.failures[self.sort_of(action)] = action, text
            self.failed.emit(text)
        self.show_failures()

    def show_failures(self):
        """
        Tell the user what did not work, or stop doing so.
        """
        if self.notice is None:
            return
        texts = list(dict.fromkeys(text for _, text in self.failures.values()))
        self.notice.label.setText('\n'.join(texts))
        self.notice.setVisible(bool(texts))

    def try_again(self):
        """
        The user wants what did not work to be done after all.
        """
        actions = [action for action, _ in self.failures.values()]
        self.dismiss()
        self.run(actions)

    def dismiss(self):
        """
        The user has read it.
        """
        self.failures.clear()
        self.show_failures()
