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
import math
import threading
import time

import requests
from PyQt5 import QtCore

from openlp.core.common.i18n import translate
from openlp.core.common.mixins import RegistryProperties
from openlp.core.common.registry import Registry

from .actions import START, STOP, ItemAction, Kind, describe, get_actions
from .countdown import format_seconds
from .notice import NoticeBar
from .obs import ObsClient, ObsError, ObsState
from .obsdialog import get_password
from .sequence import Sequence, starts_stream

log = logging.getLogger(__name__)

WEB_SECONDS = 5
# How long OBS gets to be on air, which takes it longer than an answer
STREAM_SECONDS = 20
# Nobody wants to wait for minutes to see whether actions work
TEST_SECONDS = 2
# Items that go to each other in a circle would never let OpenLP do anything else
MIN_SECONDS_AGAIN = 1
WEB_SCHEMES = ('http://', 'https://')
REQUESTS = {(Kind.Recording, START): 'StartRecord', (Kind.Recording, STOP): 'StopRecord',
            (Kind.Stream, START): 'StartStream', (Kind.Stream, STOP): 'StopStream'}


class ItemRun:
    """
    An item of the service that is doing its actions.
    """
    def __init__(self, item, sequence, notice):
        """
        :param item: The ``ServiceItem``.
        :param sequence: The ``Sequence`` that does them.
        :param notice: The ``NoticeBar`` about its waits.
        """
        self.item = item
        self.sequence = sequence
        self.notice = notice


def wait_text(sequence):
    """
    What a ``Sequence`` waits for, or an empty text.
    """
    if sequence.left() is None:
        return ''
    return translate('ServiceAutomationPlugin', 'In {time}: {action}').format(
        time=format_seconds(sequence.left()), action=describe(sequence.next_action()))


class ActionRunner(QtCore.QObject, RegistryProperties):
    """
    Nothing here waits: whether an action worked is known later.
    """
    # What to tell the user, when an action did not work
    failed = QtCore.pyqtSignal(str)
    # An item that only does actions has done them
    item_done = QtCore.pyqtSignal(object)
    # Other items than before are doing their actions
    runs_changed = QtCore.pyqtSignal()
    # They wait for another time or action than before
    time_changed = QtCore.pyqtSignal()
    # From the thread of a web address: the number of the action, and whether it worked
    _called = QtCore.pyqtSignal(int, bool)

    def __init__(self):
        """
        It does nothing with OBS before start().
        """
        super().__init__()
        self.obs = ObsClient()
        self.obs.answered.connect(self.on_answered)
        self.obs.stream_changed.connect(self.on_stream_changed)
        self._called.connect(self.on_called)
        self.stream_timer = QtCore.QTimer(self)
        self.stream_timer.setSingleShot(True)
        self.stream_timer.setInterval(STREAM_SECONDS * 1000)
        self.stream_timer.timeout.connect(self.on_stream_late)
        # The actions of which it is not known yet whether they worked
        self.pending = {}
        self.web_number = 0
        # The last action of each sort, as an older one that did not work does not matter anymore
        self.latest = {}
        # What did not work, and can be tried again
        self.failures = {}
        self.sequence = self.make_sequence()
        # The ServiceItem that is live, of which that does the actions
        self.live_item = None
        # The ItemRun of each item that went on by itself before its actions were done, by its identifier
        self.left_runs = {}
        # The identifiers of all items that are doing their actions
        self.busy_names = set()
        # Each ItemRun, by the identifier of its item. Those go on when another item goes live.
        self.item_runs = {}
        self.started = {}
        # For trying actions, which leaves those of the live item alone
        self.test_sequence = Sequence(lambda action: self.run([action]), self)
        self.notice = None
        self.stream_notice = None
        self.wait_notice = None

    def start(self):
        """
        Connect with OBS if the user set that up, and add the notices above the service.
        """
        self.notice = NoticeBar(self.service_manager, translate('ServiceAutomationPlugin', 'Try Again'), self.try_again,
                                self.dismiss)
        self.stream_notice = NoticeBar(self.service_manager, translate('ServiceAutomationPlugin', 'Start Stream'),
                                       self.on_stream_confirmed, self.close_question)
        self.wait_notice = self.make_live_notice(self.sequence)
        self.connect_obs()

    def stop(self):
        """
        Disconnect, and take the notices away.
        """
        for name in list(self.item_runs):
            self.stop_item(name)
        for name in list(self.left_runs):
            self.stop_left(name)
        self.sequence.stop()
        self.test_sequence.stop()
        self.obs.stop()
        self.stream_timer.stop()
        self.pending.clear()
        for notice in (self.notice, self.stream_notice, self.wait_notice):
            notice.remove()
        self.notice = self.stream_notice = self.wait_notice = None

    def make_sequence(self):
        """
        :return: A ``Sequence`` that does its actions here, and shows what it waits for.
        """
        sequence = Sequence(lambda action: self.run([action]), self)
        sequence.changed.connect(self.show_sequence)
        return sequence

    def make_live_notice(self, sequence):
        """
        :param sequence: The ``Sequence`` of the live item. The notice stays with it when another item goes live.
        :return: The ``NoticeBar``.
        """
        def close():
            name = next((name for name, run in self.left_runs.items() if run.sequence is sequence), None)
            if name is None:
                self.stop_sequence(sequence)
            else:
                self.stop_left(name)
        return self.make_wait_notice(sequence, close)

    def make_wait_notice(self, sequence, on_close):
        """
        :param sequence: The ``Sequence`` that it is about.
        :param on_close: Called when the user does not want the rest to be done.
        :return: The ``NoticeBar``.
        """
        notice = NoticeBar(self.service_manager, translate('ServiceAutomationPlugin', 'Skip Wait'), sequence.skip,
                           on_close)
        notice.close_button.setToolTip(translate('ServiceAutomationPlugin', 'Do not do the rest'))
        return notice

    def connect_obs(self):
        """
        Use what is in the settings now.
        """
        settings = self.settings
        self.obs.start(settings.value('service_automation/obs address') if
                       settings.value('service_automation/use obs') else None,
                       settings.value('service_automation/obs port'), get_password(settings))

    def item_is_live(self, actions, is_by_hand, item=None):
        """
        Do the actions of an item that was made live. Those of the items before that still wait are not done anymore
        when the user chose the item. When it went live by itself, they go on.

        :param actions: A list with each ``ItemAction``.
        :param is_by_hand: Whether the user chose the item. That can be a mistake, so the stream does not start at once.
        :param item: The ``ServiceItem``.
        """
        # That was for the item before
        for sort in [sort for sort in self.failures if sort[0] == Kind.Web]:
            del self.failures[sort]
        self.show_failures()
        name = item.unique_identifier if item else None
        for left in list(self.left_runs):
            # An item that is live again begins again
            if is_by_hand or left == name:
                self.stop_left(left)
        if (not is_by_hand and self.sequence.actions and self.live_item is not None and
                self.live_item.unique_identifier != name):
            self.leave_sequence()
        else:
            self.stop_sequence(self.sequence)
        self.live_item = item
        self.start_sequence(self.sequence, actions, is_by_hand)

    def leave_sequence(self):
        """
        Let the actions of the live item go on without it, and have a new sequence for the next one.
        """
        name, sequence = self.live_item.unique_identifier, self.sequence
        self.left_runs[name] = ItemRun(self.live_item, sequence, self.wait_notice)
        sequence.done.connect(lambda: self.stop_left(name))
        self.sequence = self.make_sequence()
        self.wait_notice = self.make_live_notice(self.sequence)

    def stop_left(self, name):
        """
        Do not do the rest of an item that is not live anymore.

        :param name: The unique identifier of the item. It does not have to be doing anything.
        """
        run = self.left_runs.pop(name, None)
        if run is not None:
            self.stop_sequence(run.sequence)
            run.sequence.deleteLater()
            run.notice.remove()

    def run_item(self, item, is_by_hand):
        """
        Do the actions of an item that only does those. When it is doing them already, it begins again.

        :param item: The ``ServiceItem``.
        :param is_by_hand: Whether the user chose the item.
        """
        name = item.unique_identifier
        self.started[name] = time.monotonic()
        self.stop_item(name)
        log.info('The actions of an item begin')
        sequence = self.make_sequence()
        run = ItemRun(item, sequence, self.make_wait_notice(sequence, lambda: self.stop_item(name)))
        self.item_runs[name] = run
        sequence.done.connect(lambda: self.on_item_done(name, run))
        self.update_busy()
        self.start_sequence(sequence, get_actions(item), is_by_hand)

    def has_just_begun(self, item):
        """
        Whether an item that only does actions began so shortly ago that it is going in a circle.
        """
        return time.monotonic() - self.started.get(item.unique_identifier, -math.inf) < MIN_SECONDS_AGAIN

    def on_item_done(self, name, run):
        """
        An item has done all of its actions.
        """
        if self.item_runs.get(name) is run:
            self.stop_item(name)
            self.item_done.emit(run.item)

    def stop_item(self, name):
        """
        Do not do the rest of an item that only does actions.

        :param name: The unique identifier of the item. It does not have to be doing anything.
        """
        run = self.item_runs.pop(name, None)
        if run is None:
            return
        self.stop_sequence(run.sequence)
        run.sequence.deleteLater()
        run.notice.remove()
        self.update_busy()

    def stop_removed_items(self, items):
        """
        Stop those that are not in the service anymore.

        :param items: All ``ServiceItem`` objects of the service.
        """
        for name in set(self.item_runs) - {item.unique_identifier for item in items}:
            self.stop_item(name)

    def is_running(self, item):
        """
        Whether an item is doing its actions, or waits before the next one.
        """
        return item.unique_identifier in self.busy_names

    def busy_text(self, item):
        """
        :return: What an item that is doing its actions does next, or None when it is not doing them.
        """
        name = item.unique_identifier
        if name not in self.busy_names:
            return None
        run = self.left_runs.get(name) or self.item_runs.get(name)
        sequence = run.sequence if run else self.sequence
        return translate('ServiceAutomationPlugin', 'Go on air?') if sequence.is_stream_due else wait_text(sequence)

    def update_busy(self):
        """
        Tell it when other items than before are doing their actions.
        """
        names = {*self.left_runs, *self.item_runs}
        if self.live_item is not None and (self.sequence.actions or self.sequence.is_stream_due):
            names.add(self.live_item.unique_identifier)
        if names != self.busy_names:
            self.busy_names = names
            self.runs_changed.emit()

    def start_sequence(self, sequence, actions, is_by_hand):
        """
        Begin with actions, and ask about the stream if that is necessary.
        """
        is_question = is_by_hand and self.goes_on_air(actions)
        if is_question:
            self.stream_notice.show()
        sequence.start(actions, may_stream=None if is_question else True)

    def stop_sequence(self, sequence):
        """
        Do not do the rest, and do not ask anymore about a stream that is part of that.
        """
        is_early = sequence.may_stream is None and not sequence.is_stream_due
        sequence.stop()
        if is_early and not self.asking():
            self.stream_notice.hide()

    def asking(self):
        """
        :return: Each ``Sequence`` for which the user was asked about the stream, and has not answered.
        """
        return [sequence for sequence, _ in self.waiting_runs() if sequence.may_stream is None]

    def waiting_runs(self):
        """
        :return: Each ``Sequence`` of the service with its ``NoticeBar``, that of the live item first.
        """
        return [(self.sequence, self.wait_notice),
                *((run.sequence, run.notice) for run in (*self.left_runs.values(), *self.item_runs.values()))]

    def test(self, actions):
        """
        Do actions without an item, and with short waits.

        :param actions: A list with each ``ItemAction``.
        """
        self.test_sequence.start(actions, longest=TEST_SECONDS)

    def show_sequence(self):
        """
        Show what the live item and the others are waiting for.
        """
        self.update_busy()
        self.time_changed.emit()
        if self.wait_notice is None:
            return
        # What is live is not the item that these are about
        titles = {run.sequence: run.item.get_display_title() for run in self.left_runs.values()}
        for sequence, notice in self.waiting_runs():
            text = wait_text(sequence)
            if text and sequence in titles:
                text = f'{titles[sequence]}  \u2022 {text}'
            notice.label.setText(text)
            notice.setVisible(bool(text))
        asking = self.asking()
        is_early = bool(asking) and not any(sequence.is_stream_due for sequence in asking)
        self.stream_notice.label.setText(
            translate('ServiceAutomationPlugin', 'Go on air after the wait?') if is_early else
            translate('ServiceAutomationPlugin', 'Go on air?'))

    def goes_on_air(self, actions):
        """
        Whether these actions start a stream that is not running yet.
        """
        return (self.obs.state != ObsState.NotSetUp and not self.obs.is_streaming and
                any(starts_stream(action) for action in actions))

    def on_stream_confirmed(self):
        """
        The user does want to go on air.
        """
        self.stream_notice.hide()
        start = ItemAction(Kind.Stream, START)
        asking = self.asking()
        for sequence in asking:
            sequence.answer(True, start)
        if not asking:
            # Another item is live since then
            self.run([start])

    def close_question(self):
        """
        The user does not want to go on air, or the question is outdated.
        """
        self.stream_notice.hide()
        for sequence in self.asking():
            sequence.answer(False, None)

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
                if action.kind == Kind.Stream:
                    # Whatever was asked, this is newer
                    self.close_question()
                    self.stream_timer.stop()
                self.expect(self.obs.send(REQUESTS[action.kind, action.value]), action)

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
            if starts_stream(action) and not self.obs.is_streaming:
                # OBS only began with it. on_stream_changed() or on_stream_late() finishes this.
                self.stream_timer.start()
                return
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

    def find_stream_start(self):
        """
        :return: The number of the action that starts the stream, when it is not known yet whether that worked.
        """
        return next((number for number, action in self.pending.items() if starts_stream(action)), None)

    def on_stream_changed(self):
        """
        OBS is on air, or is not or no longer.
        """
        number = self.find_stream_start()
        if self.obs.is_streaming:
            self.stream_timer.stop()
            self.close_question()
            failure = self.failures.get((Kind.Stream, None))
            if number is not None:
                self.finish(number, None)
            elif failure is not None and failure[0].value == START:
                # It took long, or the user did it in OBS
                del self.failures[Kind.Stream, None]
                self.show_failures()
        elif number is not None and self.stream_timer.isActive():
            self.on_stream_late()

    def on_stream_late(self):
        """
        OBS was asked to stream, but is not on air.
        """
        self.stream_timer.stop()
        self.finish(self.find_stream_start(),
                    translate('ServiceAutomationPlugin', 'OBS is not on air. Look there why.'))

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
