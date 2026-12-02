"""Windows のスタートアップに登録する（パソコンを起動したら自動で立ち上がるようにする）。

登録:  py install_startup.py
解除:  py install_startup.py remove

黒い画面を出さない pythonw.exe で main.py を起動するショートカットを、
スタートアップのフォルダに作ります。
"""
import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LINK_NAME = "PushToTalk.lnk"


def startup_dir():
    return os.path.join(
        os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup"
    )


def q(text):
    """PowerShell の '…' の中に入れられる形にする。"""
    return "'" + str(text).replace("'", "''") + "'"


def main():
    if sys.platform != "win32":
        print("このスクリプトは Windows 用です。mac は README.md の手順を見てください。")
        return 1
    link = os.path.join(startup_dir(), LINK_NAME)

    if len(sys.argv) > 1 and sys.argv[1] == "remove":
        if os.path.exists(link):
            os.remove(link)
            print("スタートアップから外しました:", link)
        else:
            print("登録されていませんでした。")
        return 0

    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pythonw):
        print("pythonw.exe が見つかりません:", pythonw)
        return 1
    main_py = os.path.join(BASE_DIR, "main.py")
    command = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + q(link) + "); "
        "$s.TargetPath = " + q(pythonw) + "; "
        "$s.Arguments = " + q('"' + main_py + '"') + "; "
        "$s.WorkingDirectory = " + q(BASE_DIR) + "; "
        "$s.Description = 'Push to talk voice input'; "
        "$s.Save()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", command], check=True)
    print("スタートアップに登録しました:", link)
    print("次にパソコンを起動した時から、自動で立ち上がります。")
    print("今すぐ試すには、エクスプローラーでこのショートカットをダブルクリックしてください。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
