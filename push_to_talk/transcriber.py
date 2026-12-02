"""文字起こし。ローカル（faster-whisper）と API（OpenAI）を切り替えられる。"""
import glob
import io
import logging
import os
import site
import sys
import wave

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


class ApiTranscriber:
    """OpenAI の音声認識 API で文字起こしする。APIキーは環境変数から読む。"""

    def __init__(self, model="whisper-1", language="ja", initial_prompt=None,
                 key_env="OPENAI_API_KEY", samplerate=16000):
        self.model = model
        self.language = language
        self.initial_prompt = initial_prompt
        self.key_env = key_env
        self.samplerate = samplerate
        self._client = None

    def _wav_bytes(self, audio):
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.samplerate)
            w.writeframes(pcm.tobytes())
        return buf.getvalue()

    def transcribe(self, audio):
        if self._client is None:
            key = os.environ.get(self.key_env)
            if not key:
                raise RuntimeError(f"環境変数 {self.key_env} に APIキーが入っていません")
            from openai import OpenAI

            self._client = OpenAI(api_key=key, timeout=30.0, max_retries=1)
        options = {"model": self.model, "file": ("audio.wav", self._wav_bytes(audio), "audio/wav")}
        if self.language:
            options["language"] = self.language
        if self.initial_prompt:
            options["prompt"] = self.initial_prompt
        result = self._client.audio.transcriptions.create(**options)
        return (getattr(result, "text", "") or "").strip()
