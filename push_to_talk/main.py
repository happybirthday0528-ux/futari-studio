"""プッシュ・トゥ・トーク音声入力（フェーズ2：貼り付け）

左Ctrl を押している間だけ録音し、離したら文字起こしして、
いまカーソルがある入力欄に貼り付ける（Enter は押さない）。

起動:  python main.py        終了:  Ctrl + C
"""
import logging
import queue
import sys
import threading
import time

import numpy as np

from hotkey import HoldHotkey
from paster import Paster
from recorder import SAMPLE_RATE, Recorder, device_label, find_input_device
from transcriber import LocalTranscriber

# ---- 設定（フェーズ3で config.yaml に移します） ----
HOTKEY = "ctrl_l"          # 録音キー（左Ctrl）
INPUT_DEVICE = None        # None=既定のマイク。デバイス名の一部でも指定可
LOCAL_MODEL = "small"      # tiny / base / small / medium / large-v3
LANGUAGE = "ja"
MIN_DURATION_SEC = 0.4     # これより短い録音は無視する
SILENCE_THRESHOLD = 0.01   # 音の大きさがこれより小さければ無音として無視する
AUTO_ENTER = False         # True で貼り付け後に Enter を押す
RESTORE_CLIPBOARD = True   # 貼り付けたあと、元のクリップボードに戻す
INITIAL_PROMPT = (
    "仲介手数料0円不動産のアンドフォート。"
    "重要事項説明書、売買契約書、媒介契約、レインズ、SUUMO。"
)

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

    device = find_input_device(INPUT_DEVICE)
    log.info("マイク: %s", device_label(device))
    log.info("文字起こし: ローカル（faster-whisper / %s）", LOCAL_MODEL)

    recorder = Recorder(device=device)
    transcriber = LocalTranscriber(LOCAL_MODEL, LANGUAGE, INITIAL_PROMPT)
    log.info("準備中です（初回だけモデルのダウンロードで数分かかります）")
    transcriber.load()

    jobs = queue.Queue()  # 録音した音声を、文字起こし係に渡す箱

    def on_press():
        recorder.start()
        log.info("● 録音中…（キーを離すと止まります）")

    def on_release():
        audio = recorder.stop()
        duration = len(audio) / SAMPLE_RATE
        if duration < MIN_DURATION_SEC:
            log.info("短すぎるので無視しました（%.2f秒）", duration)
            return
        level = float(np.sqrt(np.mean(audio**2)))
        if level < SILENCE_THRESHOLD:
            log.info("ほぼ無音なので無視しました（音の大きさ %.4f）", level)
            return
        log.info("録音 %.1f秒（音の大きさ %.4f）→ 変換します", duration, level)
        jobs.put(audio)

    def worker():
        while True:
            audio = jobs.get()
            try:
                started = time.time()
                text = transcriber.transcribe(audio)
                took = time.time() - started
                if text:
                    log.info("結果（%.1f秒）: %s", took, text)
                    paster.paste(text)
                else:
                    log.info("声が聞き取れませんでした（%.1f秒）", took)
            except Exception:
                log.exception("文字起こしでエラーが起きました")

    def on_cancel():
        recorder.stop()
        log.info("ほかのキーが押されたので、録音を取り消しました（ショートカット操作）")

    hotkey = HoldHotkey(HOTKEY, on_press, on_release, on_cancel)
    paster = Paster(
        restore_clipboard=RESTORE_CLIPBOARD,
        auto_enter=AUTO_ENTER,
        before_keys=hotkey.begin_inject,
        after_keys=hotkey.end_inject,
    )
    threading.Thread(target=worker, daemon=True).start()
    hotkey.start()
    log.info("準備できました。録音キー（%s）を押している間だけ録音します。", HOTKEY)
    log.info("終了するときは Ctrl + C を押してください。")

    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        log.info("終了します")
        hotkey.stop()


if __name__ == "__main__":
    main()
