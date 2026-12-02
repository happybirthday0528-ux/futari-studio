"""プッシュ・トゥ・トーク音声入力（フェーズ3：設定と後処理）

録音キー（初期値：左Ctrl）を押している間だけ録音し、離したら文字起こしして、
いまカーソルがある入力欄に貼り付ける（Enter は押さない）。

起動:  python main.py        終了:  Ctrl + C
"""
import logging
import queue
import sys
import threading
import time

import numpy as np

from config import load_config, resolve_path
from hotkey import HoldHotkey
from paster import Paster
from postprocess import Dictionary, postprocess
from recorder import SAMPLE_RATE, Recorder, device_label, find_input_device
from transcriber import LocalTranscriber

log = logging.getLogger("push_to_talk")


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    # モデルのダウンロード時に出る通信の記録は、画面が埋まるので出さない
    for name in ("httpx", "httpx2", "httpcore", "httpcore2", "huggingface_hub"):
        logging.getLogger(name).setLevel(logging.ERROR)
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)

    cfg = load_config()
    if cfg["engine"] != "local":
        log.warning("engine: %s はまだ使えないので、local で動かします", cfg["engine"])
    min_duration = float(cfg["min_duration_sec"])
    silence_threshold = float(cfg["silence_threshold"])
    dictionary = Dictionary(resolve_path(cfg["dictionary_file"]))

    device = find_input_device(cfg["input_device"])
    log.info("マイク: %s", device_label(device))
    log.info("文字起こし: ローカル（faster-whisper / %s）", cfg["local_model"])

    recorder = Recorder(device=device)
    transcriber = LocalTranscriber(
        cfg["local_model"], cfg["language"], cfg["initial_prompt"]
    )
    log.info("準備中です（初回だけモデルのダウンロードで数分かかります）")
    transcriber.load()

    jobs = queue.Queue()  # 録音した音声を、文字起こし係に渡す箱

    def on_press():
        recorder.start()
        log.info("● 録音中…（キーを離すと止まります）")

    def on_release():
        audio = recorder.stop()
        duration = len(audio) / SAMPLE_RATE
        if duration < min_duration:
            log.info("短すぎるので無視しました（%.2f秒）", duration)
            return
        level = float(np.sqrt(np.mean(audio**2)))
        if level < silence_threshold:
            log.info("ほぼ無音なので無視しました（音の大きさ %.4f）", level)
            return
        log.info("録音 %.1f秒（音の大きさ %.4f）→ 変換します", duration, level)
        jobs.put(audio)

    def worker():
        while True:
            audio = jobs.get()
            try:
                started = time.time()
                raw = transcriber.transcribe(audio)
                took = time.time() - started
                text = postprocess(raw, dictionary, bool(cfg["remove_fillers"]))
                if text:
                    log.info("結果（%.1f秒）: %s", took, text)
                    if text != raw:
                        log.info("  （整える前: %s）", raw)
                    paster.paste(text)
                else:
                    log.info("声が聞き取れませんでした（%.1f秒）", took)
            except Exception:
                log.exception("文字起こしでエラーが起きました")

    def on_cancel():
        recorder.stop()
        log.info("ほかのキーが押されたので、録音を取り消しました（ショートカット操作）")

    hotkey = HoldHotkey(cfg["hotkey"], on_press, on_release, on_cancel)
    paster = Paster(
        restore_clipboard=bool(cfg["restore_clipboard"]),
        auto_enter=bool(cfg["auto_enter"]),
        before_keys=hotkey.begin_inject,
        after_keys=hotkey.end_inject,
    )
    threading.Thread(target=worker, daemon=True).start()
    hotkey.start()
    log.info("準備できました。録音キー（%s）を押している間だけ録音します。", cfg["hotkey"])
    log.info("終了するときは Ctrl + C を押してください。")

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        log.info("終了します")
        hotkey.stop()


if __name__ == "__main__":
    main()
