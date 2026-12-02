"""録音。キーを押している間だけマイクを開く。"""
import logging
import threading

import numpy as np
import sounddevice as sd

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000  # Whisper が使う 16kHz・モノラル


def find_input_device(name=None):
    """使うマイクの番号を返す。name が None なら既定のマイク（None を返す）。

    name にはデバイス名の一部を書けばよい（大文字・小文字は区別しない）。
    """
    if not name:
        return None
    key = str(name).lower()
    for i, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] > 0 and key in dev["name"].lower():
            return i
    raise RuntimeError(f"マイク「{name}」が見つかりません")


def device_label(device=None):
    """ログに出すためのマイク名。"""
    try:
        info = sd.query_devices(device, "input")
        return info["name"]
    except Exception as e:
        return f"(不明: {e})"


class Recorder:
    """start() から stop() までの間だけ録音する。

    マイクは start() で開き、stop() で閉じる。
    キーを押していない間はマイクを開いていないので、音は一切拾わない。
    """

    def __init__(self, device=None, samplerate=SAMPLE_RATE):
        self.device = device
        self.samplerate = samplerate
        self._stream = None
        self._frames = []
        self._lock = threading.Lock()

    def _callback(self, indata, frames, time_info, status):
        if status:
            log.debug("録音の状態: %s", status)
        self._frames.append(indata.copy())

    def start(self):
        with self._lock:
            if self._stream is not None:
                return
            self._frames = []
            self._stream = sd.InputStream(
                samplerate=self.samplerate,
                channels=1,
                dtype="float32",
                device=self.device,
                callback=self._callback,
            )
            self._stream.start()

    def stop(self):
        """録音を止めて、音声（float32 の1次元配列）を返す。"""
        with self._lock:
            stream, self._stream = self._stream, None
            if stream is None:
                return np.zeros(0, dtype=np.float32)
            try:
                stream.stop()
            finally:
                stream.close()
            frames, self._frames = self._frames, []
        if not frames:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(frames, axis=0).reshape(-1)
