"""後処理。フィラー除去・ユーザー辞書による置き換え・前後の空白削り。"""
import logging
import os
import re

import yaml

log = logging.getLogger(__name__)

# 消す言葉（長いものを先に書く）
FILLERS = [
    "えーっと", "えーと", "えっと", "ええと", "えー",
    "あのー", "あのう", "あのぉ",
    "うーん", "んー",
    "まあ", "まぁ",
]

_PUNCT = "、。,，.．!！?？"
# 単独で出てきたものだけを消す：
#   前が「文の頭・句読点・空白」で、後ろが「句読点・空白・文の終わり」のもの。
#   例）「えー、明日は」→ 消す ／「まあまあです」「あの物件」→ 消さない
_FILLER_RE = re.compile(
    r"(?:^|(?<=[" + re.escape(_PUNCT) + r"\s]))"
    r"(?:" + "|".join(re.escape(w) for w in FILLERS) + r")"
    r"(?:[、,，\s]+|(?=[。.．!！?？])|$)"
)


def remove_fillers(text):
    prev = None
    while prev != text:  # 「えー、あのー、」のように続く時のために繰り返す
        prev = text
        text = _FILLER_RE.sub("", text)
    # 消した結果、頭に残った句読点を取る
    return text.lstrip(_PUNCT + " 　")


class Dictionary:
    """ユーザー辞書。ファイルが書き換わったら、次の変換から自動で読み直す。"""

    def __init__(self, path):
        self.path = path
        self._mtime = None
        self._pairs = []

    def _reload_if_changed(self):
        try:
            mtime = os.path.getmtime(self.path)
        except OSError:
            if self._mtime is not None or self._pairs:
                log.warning("辞書ファイルが見つかりません: %s", self.path)
            self._mtime, self._pairs = None, []
            return
        if mtime == self._mtime:
            return
        self._mtime = mtime
        try:
            with open(self.path, encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            if not isinstance(data, dict):
                raise ValueError("「誤変換: 正しい表記」の形で書いてください")
            pairs = [(str(k), "" if v is None else str(v)) for k, v in data.items() if str(k)]
            # 長い言葉から先に置き換える
            self._pairs = sorted(pairs, key=lambda p: len(p[0]), reverse=True)
            log.info("辞書を読み込みました（%d件）", len(self._pairs))
        except Exception as e:
            # 書き間違いがあっても止めない。直前まで使えていた辞書をそのまま使う
            log.error("辞書ファイルを読めませんでした。前の内容のまま続けます（%s）", e)

    def apply(self, text):
        self._reload_if_changed()
        for wrong, right in self._pairs:
            text = text.replace(wrong, right)
        return text


def postprocess(text, dictionary=None, do_remove_fillers=True):
    """文字起こし結果を整えて返す。空になったら空文字を返す。"""
    text = (text or "").strip()
    if do_remove_fillers:
        text = remove_fillers(text)
    if dictionary is not None:
        text = dictionary.apply(text)
    return text.strip()
