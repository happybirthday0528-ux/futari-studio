"""貼り付け。クリップボードに入れてから Ctrl+V（mac は Cmd+V）を送る。

日本語は1文字ずつキーを送ると IME で文字化けするので、必ずクリップボード経由にする。
"""
import logging
import sys
import time

import pyperclip
from pynput.keyboard import Controller, Key, KeyCode

log = logging.getLogger(__name__)

IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"


class Paster:
    def __init__(self, restore_clipboard=True, auto_enter=False,
                 before_keys=None, after_keys=None):
        """before_keys / after_keys は、このアプリがキーを送る前後に呼ぶ関数。

        自分で送った Ctrl+V を「人が押したショートカット」と勘違いしないために使う。
        """
        self.restore_clipboard = restore_clipboard
        self.auto_enter = auto_enter
        self._before_keys = before_keys
        self._after_keys = after_keys
        self._kb = Controller()

    def _send_paste(self):
        mod = Key.cmd if IS_MAC else Key.ctrl
        # Windows では文字ではなくキーの番号（V）で送る（IME の状態に左右されないように）
        v = KeyCode.from_vk(0x56) if IS_WIN else "v"
        self._kb.press(mod)
        try:
            self._kb.press(v)
            self._kb.release(v)
        finally:
            self._kb.release(mod)

    def paste(self, text):
        """text を、いまカーソルがある入力欄に貼り付ける。"""
        if not text:
            return
        old = None
        if self.restore_clipboard:
            try:
                old = pyperclip.paste()
            except Exception:
                log.warning("元のクリップボードを読めませんでした", exc_info=True)

        pyperclip.copy(text)
        time.sleep(0.05)  # クリップボードに入るのを待つ

        if self._before_keys:
            self._before_keys()
        try:
            self._send_paste()
            if self.auto_enter:
                time.sleep(0.15)
                self._kb.press(Key.enter)
                self._kb.release(Key.enter)
            time.sleep(0.1)  # 送ったキーがキー監視に届き終わるのを待つ
        finally:
            if self._after_keys:
                self._after_keys()

        if old is not None:
            time.sleep(0.4)  # 相手のアプリが貼り付け終わるのを待ってから戻す
            try:
                pyperclip.copy(old)
            except Exception:
                log.warning("クリップボードを元に戻せませんでした", exc_info=True)
