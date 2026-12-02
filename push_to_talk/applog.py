"""ログ。logs/ フォルダに日別のファイル（例: logs/2026-12-03.log）で残す。"""
import datetime
import logging
import os
import sys

FORMAT = "%(asctime)s %(levelname)s %(message)s"


class DailyFileHandler(logging.Handler):
    """その日の日付のファイルに書く（日付が変わったら、自動で新しいファイルになる）。

    1行書くたびにファイルを閉じる。こうすると、アプリを動かしたままでも
    ファイルの大きさが正しく見え、メモ帳で開いたり消したりできる。
    """

    def __init__(self, logs_dir):
        super().__init__()
        self.logs_dir = logs_dir

    def emit(self, record):
        try:
            os.makedirs(self.logs_dir, exist_ok=True)
            today = datetime.date.today().isoformat()
            path = os.path.join(self.logs_dir, today + ".log")
            with open(path, "a", encoding="utf-8") as f:
                f.write(self.format(record) + "\n")
        except Exception:
            self.handleError(record)


def setup_logging(logs_dir, console=True):
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    for h in list(root.handlers):
        root.removeHandler(h)

    file_handler = DailyFileHandler(logs_dir)
    file_handler.setFormatter(logging.Formatter(FORMAT, "%Y-%m-%d %H:%M:%S"))
    root.addHandler(file_handler)

    # 黒い画面がある時だけ、画面にも出す（画面なしで起動した時は sys.stderr が無い）
    if console and sys.stderr is not None:
        try:
            sys.stderr.reconfigure(errors="replace")
        except Exception:
            pass
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter(FORMAT, "%H:%M:%S"))
        root.addHandler(console)

    # ライブラリの細かい記録は出さない
    for name in ("httpx", "httpx2", "httpcore", "httpcore2", "huggingface_hub", "openai"):
        logging.getLogger(name).setLevel(logging.ERROR)
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)
