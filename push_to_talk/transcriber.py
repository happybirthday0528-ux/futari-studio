"""文字起こし。フェーズ1はローカル（faster-whisper）のみ。"""
import logging

log = logging.getLogger(__name__)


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

    def load(self):
        """モデルを読み込む。初回だけモデルのダウンロードで数分かかる。"""
        if self._model is not None:
            return
        device = "cpu"
        try:
            import ctranslate2

            if ctranslate2.get_cuda_device_count() > 0:
                device = "cuda"
        except Exception:
            pass
        try:
            self._load(device)
        except Exception:
            if device == "cpu":
                raise
            log.warning("GPU で読み込めなかったので CPU で動かします", exc_info=True)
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
        except Exception:
            if self.device != "cuda":
                raise
            # GPU の部品が足りないと、変換の時に初めてエラーになることがある
            log.warning("GPU で変換できなかったので CPU に切り替えます", exc_info=True)
            self._model = None
            self._load("cpu")
            return self._run(audio)
