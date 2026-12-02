"""文字起こし。いまはローカル（faster-whisper）のみ。"""
import glob
import logging
import os
import site
import sys

import numpy as np

log = logging.getLogger(__name__)

GPU_HELP = "GPU を使うには「py -m pip install -r requirements-gpu.txt」を実行してください"


def _add_nvidia_dll_dirs():
    """Windows で、pip で入れた GPU 用の部品（DLL）を見つけられるようにする。"""
    if sys.platform != "win32":
        return
    bases = []
    try:
        bases += site.getsitepackages()
        bases.append(site.getusersitepackages())
    except Exception:
        pass
    for base in bases:
        for d in glob.glob(os.path.join(base, "nvidia", "*", "bin")):
            try:
                os.add_dll_directory(d)
            except Exception:
                pass
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")


class LocalTranscriber:
    """faster-whisper を使って、パソコンの中だけで文字起こしする。

    GPU（CUDA）が使えれば GPU、だめなら CPU で動かす。
    """

    def __init__(self, model_name="small", language="ja", initial_prompt=None):
        self.model_name = model_name
        self.language = language
        self.initial_prompt = initial_prompt
        self._model = None
        self.device = None

    def _load(self, device):
        from faster_whisper import WhisperModel

        compute_type = "float16" if device == "cuda" else "int8"
        log.info("モデル %s を読み込みます（%s）…", self.model_name, device)
        self._model = WhisperModel(
            self.model_name, device=device, compute_type=compute_type
        )
        self.device = device
        # 一度ためしに動かす（GPU の部品が足りないと、ここで初めて分かる。
        # 1回目の変換を速くする準備運動にもなる）
        segments, _info = self._model.transcribe(
            np.zeros(8000, dtype=np.float32), language=self.language, vad_filter=False
        )
        for _ in segments:
            pass

    def load(self):
        """モデルを読み込む。初回だけモデルのダウンロードで数分かかる。"""
        if self._model is not None:
            return
        _add_nvidia_dll_dirs()
        device = "cpu"
        try:
            import ctranslate2

            if ctranslate2.get_cuda_device_count() > 0:
                device = "cuda"
        except Exception:
            pass
        try:
            self._load(device)
        except Exception as e:
            if device == "cpu":
                raise
            log.warning("GPU で動かせなかったので CPU で動かします（%s）", e)
            log.warning(GPU_HELP)
            self._model = None
            self._load("cpu")

    def _run(self, audio):
        segments, _info = self._model.transcribe(
            audio,
            language=self.language,
            initial_prompt=self.initial_prompt or None,
            beam_size=5,
            vad_filter=True,  # 声のない部分を捨てる（無音で変な文が出るのを防ぐ）
            condition_on_previous_text=False,
        )
        return "".join(seg.text for seg in segments).strip()

    def transcribe(self, audio):
        """16kHz・モノラルの float32 配列を受け取り、文字にして返す。"""
        self.load()
        try:
            return self._run(audio)
        except Exception as e:
            if self.device != "cuda":
                raise
            log.warning("GPU で変換できなかったので CPU に切り替えます（%s）", e)
            self._model = None
            self._load("cpu")
            return self._run(audio)
