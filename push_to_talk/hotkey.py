"""キー監視。指定したキーを「押した」「離した」を知らせる。"""
import logging
import queue
import sys
import threading

from pynput import keyboard

log = logging.getLogger(__name__)


def parse_key(name):
    """'ctrl_r' / 'alt_r' / 'f13' などの名前を pynput のキーに直す。"""
    name = str(name).strip().lower()
    if hasattr(keyboard.Key, name):
        return getattr(keyboard.Key, name)
    if len(name) == 1:
        return keyboard.KeyCode.from_char(name)
    raise ValueError(f"録音キー「{name}」は使えません（例: ctrl_r / alt_r / f13）")


class HoldHotkey:
    """キーを押した時に on_press、離した時に on_release を呼ぶ。

    キーを押しっぱなしにすると OS が「押した」を何度も送ってくるので、
    最初の1回だけを拾う。
    呼び出しは専用のスレッドで順番に行う（キー監視そのものを待たせると、
    Windows がキー監視を止めてしまうことがあるため）。
    """

    def __init__(self, key_name, on_press, on_release, on_cancel=None):
        self.key = parse_key(key_name)
        # 左右の区別がない「Ctrl」として届くことがあるので、同じ仲間のキーは別のキー扱いしない
        family = str(key_name).strip().lower().split("_")[0]
        self._family = {self.key}
        if family in ("ctrl", "alt", "shift", "cmd") and hasattr(keyboard.Key, family):
            self._family.add(getattr(keyboard.Key, family))
        # Windows で Alt を録音キーにする時の対策が必要か
        self._mask_alt = family == "alt" and sys.platform == "win32"
        self._on_press = on_press
        self._on_release = on_release
        self._on_cancel = on_cancel
        self._held = False
        self._cancelled = False
        self._injecting = False  # このアプリ自身がキーを送っている間は True
        self._events = queue.Queue()
        self._listener = None

    def _handle_press(self, key):
        if key == self.key:
            if not self._held:
                self._held = True
                self._cancelled = False
                if self._mask_alt:
                    self._events.put(self._send_alt_mask)
                self._events.put(self._on_press)
        elif key in self._family or self._injecting:
            return
        elif self._held and not self._cancelled and self._on_cancel is not None:
            # 録音キーを押したまま別のキーを押した ＝ Alt+Tab などのショートカット。
            # 音声入力ではないので、録音を取り消す。
            self._cancelled = True
            log.info("録音キーと一緒に押されたキー: %s", key)
            self._events.put(self._on_cancel)

    def _handle_release(self, key):
        if key == self.key and self._held:
            self._held = False
            if self._cancelled:
                self._cancelled = False
            else:
                self._events.put(self._on_release)

    def _send_alt_mask(self):
        """Alt だけを押して離すと、Windows はメニューバーを選んだ状態にしてしまう。

        Alt を押している間に「何の働きもないキー」を1回送っておくと、
        Windows は「Alt だけを押した」とは見なさなくなる。
        """
        mask = keyboard.KeyCode.from_vk(0xE8)  # どのアプリも使っていない番号のキー
        kb = keyboard.Controller()
        kb.press(mask)
        kb.release(mask)

    def _dispatch(self):
        while True:
            func = self._events.get()
            try:
                func()
            except Exception:
                log.exception("キー操作の処理でエラーが起きました")

    def begin_inject(self):
        """このアプリがキー（Ctrl+V など）を送る前に呼ぶ。"""
        self._injecting = True

    def end_inject(self):
        self._injecting = False

    @staticmethod
    def _win32_filter(msg, data):
        # Windows：プログラムが送ったキー（このアプリの Ctrl+V など）は見ない。
        # 人がキーボードで押したキーだけを相手にする。
        return not (data.flags & 0x10)

    def start(self):
        threading.Thread(target=self._dispatch, daemon=True).start()
        options = {}
        if sys.platform == "win32":
            options["win32_event_filter"] = self._win32_filter
        self._listener = keyboard.Listener(
            on_press=self._handle_press, on_release=self._handle_release, **options
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self):
        if self._listener is not None:
            self._listener.stop()
