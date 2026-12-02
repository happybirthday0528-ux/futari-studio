"""設定（config.yaml）の読み込み。"""
import logging
import os

import yaml

log = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.yaml")

# config.yaml に書かれていない項目は、この値を使う
DEFAULTS = {
    "hotkey": "ctrl_l",
    "input_device": None,
    "engine": "local",
    "local_model": "small",
    "api_model": "whisper-1",
    "openai_api_key_env": "OPENAI_API_KEY",
    "api_fallback_local": True,
    "language": "ja",
    "min_duration_sec": 0.4,
    "silence_threshold": 0.01,
    "auto_enter": False,
    "beep": True,
    "restore_clipboard": True,
    "remove_fillers": True,
    "dictionary_file": "dictionary.yaml",
    "initial_prompt": "",
}


def resolve_path(path):
    """相対パスは、このアプリのフォルダからの場所として扱う。"""
    path = str(path)
    return path if os.path.isabs(path) else os.path.join(BASE_DIR, path)


def load_config(path=CONFIG_PATH):
    """設定を読む。ファイルが無い・書き間違いがある時は、初期値で動かす。"""
    cfg = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        if not isinstance(data, dict):
            raise ValueError("「項目: 値」の形で書いてください")
        for key, value in data.items():
            if key not in DEFAULTS:
                log.warning("設定ファイルに知らない項目があります: %s", key)
            cfg[key] = value
    except FileNotFoundError:
        log.warning("設定ファイルが無いので、初期値で動かします: %s", path)
    except Exception as e:
        log.error("設定ファイルを読めなかったので、初期値で動かします（%s）", e)
        cfg = dict(DEFAULTS)
    return cfg
