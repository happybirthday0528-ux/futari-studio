"""プッシュ・トゥ・トーク音声入力

録音キー（初期値：左Alt）を押している間だけ録音し、離したら文字起こしして、
いまカーソルがある入力欄に貼り付ける（Enter は押さない）。
タスクトレイにアイコンを出して常駐する。

起動:  python main.py        終了:  トレイのアイコンを右クリック →「終了」（または Ctrl + C）
使い方は README.md を見てください。
"""
import logging
import os
import queue
import sys
import threading
import time

import numpy as np

from applog import setup_logging
from config import BASE_DIR, CONFIG_PATH, load_config, resolve_path
from hotkey import HoldHotkey
from paster import Paster
from postprocess import Dictionary, postprocess
from recorder import SAMPLE_RATE, Recorder, device_label, find_input_device
from single_instance import already_running
from transcriber import ApiTranscriber, LocalTranscriber
import sound

log = logging.getLogger("push_to_talk")

LOGS_DIR = os.path.join(BASE_DIR, "logs")
BEEP_DELAY_SEC = 0.2  # 開始音を鳴らすまでの間（Alt+Tab などの一瞬の操作では鳴らさないため）


class App:
    def __init__(self):
        self.cfg = cfg = load_config()
        self.min_duration = float(cfg["min_duration_sec"])
        self.silence_threshold = float(cfg["silence_threshold"])
        self.beep = bool(cfg["beep"])
        self.dictionary_path = resolve_path(cfg["dictionary_file"])
        self.dictionary = Dictionary(self.dictionary_path)

        self.paused = False
        self.recording = False
        self.beeped = False     # 今回の録音で開始音を鳴らしたか
        self.record_id = 0      # 何回目の録音か（開始音を鳴らす相手を間違えないため）
        self.pending = 0        # 変換待ち・変換中の数
        self.lock = threading.Lock()
        self.jobs = queue.Queue()
        self.stop_event = threading.Event()
        self.tray = None
        self.startup_messages = []

        # マイク
        device = None
        try:
            device = find_input_device(cfg["input_device"])
        except Exception as e:
            log.error("%s。既定のマイクを使います", e)
            self.startup_messages.append(f"{e}。既定のマイクを使います")
        self.recorder = Recorder(device=device)
        log.info("マイク: %s", device_label(device))

        # 文字起こし
        self.engine = "api" if str(cfg["engine"]).lower() == "api" else "local"
        self.local = LocalTranscriber(
            cfg["local_model"], cfg["language"], cfg["initial_prompt"]
        )
        self.api = None
        if self.engine == "api":
            self.api = ApiTranscriber(
                cfg["api_model"], cfg["language"], cfg["initial_prompt"],
                cfg["openai_api_key_env"],
            )
            log.info("文字起こし: API（%s）", cfg["api_model"])
        else:
            log.info("文字起こし: ローカル（faster-whisper / %s）", cfg["local_model"])

        self.hotkey = HoldHotkey(
            cfg["hotkey"], self.on_press, self.on_release, self.on_cancel
        )
        self.paster = Paster(
            restore_clipboard=bool(cfg["restore_clipboard"]),
            auto_enter=bool(cfg["auto_enter"]),
            before_keys=self.hotkey.begin_inject,
            after_keys=self.hotkey.end_inject,
        )

    # ---- 画面まわり ----
    def refresh_state(self):
        if self.tray is None:
            return
        if self.paused:
            state = "paused"
        elif self.recording:
            state = "recording"
        elif self.pending > 0:
            state = "busy"
        else:
            state = "idle"
        self.tray.set_state(state)

    def notify(self, message):
        """トレイの通知を出す（ログにも残す）。"""
        log.warning("通知: %s", message)
        if self.tray is not None:
            self.tray.notify(message)

    def toggle_pause(self):
        self.paused = not self.paused
        if self.paused and self.recording:
            self.on_cancel()
        log.info("一時停止しました" if self.paused else "再開しました")
        self.refresh_state()

    def quit(self):
        log.info("終了します")
        self.stop_event.set()
        try:
            self.hotkey.stop()
            self.recorder.stop()
        except Exception:
            log.exception("終了の処理でエラーが起きました")
        if self.tray is not None:
            self.tray.stop()

    # ---- キー操作 ----
    def _delayed_start_beep(self, record_id):
        time.sleep(BEEP_DELAY_SEC)
        if self.recording and self.record_id == record_id:
            self.beeped = True
            sound.play("start")

    def on_press(self):
        if self.paused or self.recording:
            return
        try:
            self.recorder.start()
        except Exception as e:
            log.exception("録音を始められませんでした")
            self.notify(f"マイクを使えません。接続を確認してください（{e}）")
            return
        self.recording = True
        self.beeped = False
        self.record_id += 1
        log.info("● 録音中…")
        if self.beep:
            threading.Thread(
                target=self._delayed_start_beep, args=(self.record_id,), daemon=True
            ).start()
        self.refresh_state()

    def on_release(self):
        if not self.recording:
            return
        self.recording = False
        try:
            audio = self.recorder.stop()
        except Exception:
            log.exception("録音を止める時にエラーが起きました")
            self.refresh_state()
            return
        if self.beep and self.beeped:
            sound.play("end")
        duration = len(audio) / SAMPLE_RATE
        if duration < self.min_duration:
            log.info("短すぎるので無視しました（%.2f秒）", duration)
        else:
            level = float(np.sqrt(np.mean(audio**2)))
            if level < self.silence_threshold:
                log.info("ほぼ無音なので無視しました（音の大きさ %.4f）", level)
            else:
                log.info("録音 %.1f秒（音の大きさ %.4f）→ 変換します", duration, level)
                with self.lock:
                    self.pending += 1
                self.jobs.put(audio)
        self.refresh_state()

    def on_cancel(self):
        if not self.recording:
            return
        self.recording = False
        try:
            self.recorder.stop()
        except Exception:
            log.exception("録音を止める時にエラーが起きました")
        log.info("ほかのキーが押されたので、録音を取り消しました（ショートカット操作）")
        self.refresh_state()

    # ---- 文字起こし ----
    def transcribe(self, audio):
        if self.api is not None:
            try:
                return self.api.transcribe(audio)
            except Exception as e:
                log.exception("API での文字起こしに失敗しました")
                if not self.cfg["api_fallback_local"]:
                    raise
                self.notify(f"API で変換できなかったので、パソコンの中で変換します（{e}）")
        return self.local.transcribe(audio)

    def worker(self):
        # 最初にモデルを読み込んでおく（1回目の変換を待たせないため）
        if self.engine == "local":
            try:
                log.info("準備中です（初回だけモデルのダウンロードで数分かかります）")
                self.local.load()
            except Exception as e:
                log.exception("モデルを読み込めませんでした")
                self.notify(f"文字起こしの準備に失敗しました（{e}）")
        with self.lock:
            self.pending -= 1
        self.refresh_state()
        log.info("準備できました。録音キー（%s）を押している間だけ録音します。",
                 self.cfg["hotkey"])

        while not self.stop_event.is_set():
            try:
                audio = self.jobs.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                started = time.time()
                raw = self.transcribe(audio)
                took = time.time() - started
                text = postprocess(raw, self.dictionary, bool(self.cfg["remove_fillers"]))
                if text:
                    log.info("結果（%.1f秒）: %s", took, text)
                    if text != raw:
                        log.info("  （整える前: %s）", raw)
                    # 次の録音でキーを押している最中は、離すまで貼り付けを待つ
                    # （録音キーを押したままだと、Ctrl+V が別のショートカットになるため）
                    waited = 0.0
                    while self.recording and waited < 60:
                        time.sleep(0.05)
                        waited += 0.05
                    self.paster.paste(text)
                else:
                    log.info("声が聞き取れませんでした（%.1f秒）", took)
            except Exception as e:
                log.exception("文字起こし・貼り付けでエラーが起きました")
                self.notify(f"変換に失敗しました（{e}）")
            finally:
                with self.lock:
                    self.pending -= 1
                self.refresh_state()

    # ---- 起動 ----
    def run(self):
        try:
            from tray import Tray

            self.tray = Tray(
                on_toggle_pause=self.toggle_pause,
                is_paused=lambda: self.paused,
                on_quit=self.quit,
                config_path=CONFIG_PATH,
                dictionary_path=self.dictionary_path,
                logs_dir=LOGS_DIR,
            )
        except Exception:
            log.exception("トレイのアイコンを出せないので、アイコンなしで動かします")
            self.tray = None

        self.pending = 1  # モデルの読み込み中は「変換中」の色にしておく
        threading.Thread(target=self.worker, daemon=True).start()
        self.hotkey.start()

        if self.tray is not None and sys.platform == "darwin":
            # mac はアイコンをメインスレッドで動かす決まり
            self.tray.icon.run(setup=self._tray_ready)
            return
        if self.tray is not None:
            threading.Thread(
                target=lambda: self.tray.icon.run(setup=self._tray_ready), daemon=True
            ).start()
        try:
            while not self.stop_event.is_set():
                time.sleep(0.3)
        except KeyboardInterrupt:
            self.quit()

    def _tray_ready(self, icon):
        icon.visible = True
        self.refresh_state()
        for message in self.startup_messages:
            self.tray.notify(message)


def main():
    # 黒い画面なし（pythonw）で起動した時は、文字の出力先が無い。
    # 出力しようとした部品が止まらないように、捨てる先を用意しておく。
    console = sys.stderr is not None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    setup_logging(LOGS_DIR, console=console)
    if already_running():
        log.warning("すでに起動しているので、こちらは終了します")
        return
    log.info("==== 起動します ====")
    try:
        App().run()
    except Exception:
        log.exception("起動できませんでした")
        raise


if __name__ == "__main__":
    main()
