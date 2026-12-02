"""パソコンの環境を確認するスクリプト。

使い方:  python check_env.py
出てきた文字を、そのままチャットに貼り付けてください。
"""
import importlib
import platform
import sys

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass


def line(title=""):
    print()
    print("=" * 8, title, "=" * 8)


def main():
    line("OS と Python")
    print("OS      :", platform.system(), platform.release(), platform.version())
    print("マシン  :", platform.machine())
    print("Python  :", sys.version.replace("\n", " "))
    if sys.version_info < (3, 10):
        print("  ※ Python 3.10 以上が必要です。新しい Python を入れてください。")

    line("ライブラリ")
    modules = ["numpy", "sounddevice", "pynput", "faster_whisper", "ctranslate2"]
    missing = []
    for name in modules:
        try:
            mod = importlib.import_module(name)
            print(f"OK   {name} {getattr(mod, '__version__', '')}")
        except Exception as e:
            missing.append(name)
            print(f"なし {name}  ({type(e).__name__}: {e})")
    if missing:
        print("  ※ 「pip install -r requirements.txt」を実行してから、もう一度試してください。")

    line("録音デバイス（マイク）")
    try:
        import sounddevice as sd

        hostapis = sd.query_hostapis()
        try:
            default_in = sd.default.device[0]
        except Exception:
            default_in = None
        found = False
        for i, dev in enumerate(sd.query_devices()):
            if dev["max_input_channels"] <= 0:
                continue
            found = True
            mark = "★既定" if i == default_in else "      "
            api = hostapis[dev["hostapi"]]["name"]
            print(
                f"{mark} [{i:2d}] {dev['name']}"
                f"  / {api} / {dev['max_input_channels']}ch"
                f" / {int(dev['default_samplerate'])}Hz"
            )
        if not found:
            print("録音デバイスが見つかりません。USBマイクの接続を確認してください。")
    except Exception as e:
        print(f"確認できませんでした ({type(e).__name__}: {e})")

    line("GPU（あれば文字起こしが速くなります）")
    try:
        import ctranslate2

        n = ctranslate2.get_cuda_device_count()
        print("CUDA が使える GPU の数:", n)
    except Exception as e:
        print(f"確認できませんでした ({type(e).__name__}: {e})")

    print()
    print("ここまでを全部コピーして、チャットに貼り付けてください。")


if __name__ == "__main__":
    main()
