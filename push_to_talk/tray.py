"""タスクトレイ（mac はメニューバー）のアイコン。"""
import logging
import os
import subprocess
import sys

log = logging.getLogger(__name__)

APP_NAME = "音声入力"

# 状態ごとの色と説明
STATES = {
    "idle": ((128, 128, 128), "待機中"),
    "recording": ((220, 40, 40), "録音中"),
    "busy": ((235, 185, 0), "変換中"),
    "paused": ((50, 50, 50), "一時停止中"),
}


def _make_image(color):
    """色つきの丸に、白いマイクの絵を描く。"""
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    white = (255, 255, 255, 255)
    d.ellipse((2, 2, 62, 62), fill=color + (255,))
    d.rounded_rectangle((25, 12, 39, 36), radius=7, fill=white)
    d.arc((19, 20, 45, 44), 0, 180, fill=white, width=3)
    d.line((32, 44, 32, 51), fill=white, width=3)
    d.line((24, 51, 40, 51), fill=white, width=3)
    return img


def open_file(path):
    """ファイルをメモ帳（mac は既定のアプリ）で開く。"""
    if sys.platform == "win32":
        subprocess.Popen(["notepad.exe", path])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-t", path])
    else:
        subprocess.Popen(["xdg-open", path])


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    if sys.platform == "win32":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class Tray:
    def __init__(self, on_toggle_pause, is_paused, on_quit,
                 config_path, dictionary_path, logs_dir):
        import pystray

        self._images = {name: _make_image(color) for name, (color, _t) in STATES.items()}
        self._on_toggle_pause = on_toggle_pause
        self._on_quit = on_quit

        def safe(func, *args):
            def run(icon=None, item=None):
                try:
                    func(*args)
                except Exception:
                    log.exception("メニューの操作でエラーが起きました")
            return run

        menu = pystray.Menu(
            pystray.MenuItem(
                lambda item: "再開" if is_paused() else "一時停止",
                safe(self._toggle),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("設定ファイルを開く", safe(open_file, config_path)),
            pystray.MenuItem("辞書ファイルを開く", safe(open_file, dictionary_path)),
            pystray.MenuItem("ログフォルダを開く", safe(open_folder, logs_dir)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("終了", safe(self._on_quit)),
        )
        self.icon = pystray.Icon(
            "push_to_talk", self._images["idle"], f"{APP_NAME}（待機中）", menu
        )

    def _toggle(self):
        self._on_toggle_pause()
        self.icon.update_menu()

    def set_state(self, state):
        try:
            self.icon.icon = self._images[state]
            self.icon.title = f"{APP_NAME}（{STATES[state][1]}）"
        except Exception:
            log.debug("アイコンを変えられませんでした", exc_info=True)

    def notify(self, message):
        try:
            self.icon.notify(message, APP_NAME)
        except Exception:
            log.debug("通知を出せませんでした", exc_info=True)

    def run(self):
        """アイコンを出して、終了が選ばれるまで待つ。"""
        self.icon.run()

    def stop(self):
        try:
            self.icon.stop()
        except Exception:
            pass
