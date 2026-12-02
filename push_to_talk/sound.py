"""開始音・終了音（短いビープ）。"""
import logging
import subprocess
import sys
import threading

log = logging.getLogger(__name__)

# 種類: (音の高さHz, 長さミリ秒)
TONES = {"start": (880, 70), "end": (660, 70)}
MAC_SOUNDS = {
    "start": "/System/Library/Sounds/Tink.aiff",
    "end": "/System/Library/Sounds/Pop.aiff",
}


def _play(kind):
    try:
        if sys.platform == "win32":
            import winsound

            freq, ms = TONES[kind]
            winsound.Beep(freq, ms)
        elif sys.platform == "darwin":
            subprocess.run(["afplay", MAC_SOUNDS[kind]], check=False)
    except Exception:
        log.debug("音を鳴らせませんでした", exc_info=True)


def play(kind):
    """音を鳴らす（鳴り終わるのを待たない）。"""
    threading.Thread(target=_play, args=(kind,), daemon=True).start()
