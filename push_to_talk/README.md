# プッシュ・トゥ・トーク音声入力

録音キー（初期値：**左Alt**）を押している間だけ録音し、離したら文字起こしして、
いまカーソルがある入力欄（Claude・メール・LINE・ブラウザなど）に貼り付ける常駐アプリです。

- キーを押していない間は、マイクを開きません（独り言や周りの声は入りません）
- Enter は自動で押しません（送信前に内容を確認できます）
- 文字起こしはパソコンの中だけで行います（初期設定。音声を外に送りません）

## 使い方

1. 画面右下（タスクトレイ）にマイクのアイコンが出ていることを確かめる
2. 文字を入れたい場所をクリックする
3. 左Alt を押しながら話す → 離す
4. 1〜2秒で文字が入る

| アイコンの色 | 状態 |
|---|---|
| 灰 | 待機中 |
| 赤 | 録音中 |
| 黄 | 変換中（起動直後の準備中も黄色） |
| 黒 | 一時停止中 |

アイコンを右クリックすると、「一時停止／再開」「設定ファイルを開く」「辞書ファイルを開く」「ログフォルダを開く」「終了」が選べます。

左Alt を押したまま別のキーを押した時（Alt+Tab など）は、ショートカット操作と判断して録音を取り消します。

## セットアップ（Windows）

Python 3.10 以上が必要です。PowerShell で、この `push_to_talk` フォルダに移動してから実行します。

```
py -m pip install -r requirements.txt
```

NVIDIA の GPU がある場合は、これも入れると変換が速くなります（合計1GB以上のダウンロード）。

```
py -m pip install -r requirements-gpu.txt
```

環境の確認（OS・Python・マイク・GPU が表示されます）。

```
py check_env.py
```

起動（初回だけ、モデルのダウンロードで数分かかります）。

```
py main.py
```

### パソコンの起動時に自動で立ち上げる

```
py install_startup.py
```

スタートアップに「PushToTalk」というショートカットが作られます。黒い画面を出さない `pythonw.exe` で起動します。
解除する時は次のとおりです。

```
py install_startup.py remove
```

黒い画面なしで今すぐ起動したい時は、次のコマンドでも起動できます。

```
pythonw main.py
```

## 設定（config.yaml）

トレイのメニュー「設定ファイルを開く」で開けます。**書き換えたら、アプリを終了して起動し直すと反映されます。**

| 項目 | 内容 |
|---|---|
| `hotkey` | 録音キー。`alt_l`（左Alt）/ `alt_r` / `ctrl_l`（左Ctrl）/ `ctrl_r` / `f13` など |
| `input_device` | `null` で既定のマイク。デバイス名の一部でも指定可（例：`K66`） |
| `engine` | `local`（パソコンの中で変換）/ `api`（OpenAI の API で変換） |
| `local_model` | `tiny` / `base` / `small` / `medium` / `large-v3`。右ほど正確で、重い |
| `api_model` | API 版のモデル名 |
| `openai_api_key_env` | API キーを入れておく環境変数の名前 |
| `api_fallback_local` | `true` で、API が失敗した時にパソコンの中で変換し直す |
| `language` | 言語（`ja`） |
| `min_duration_sec` | これより短い録音は無視する |
| `silence_threshold` | 音の大きさがこれより小さければ無視する。小声が無視される時は小さくする |
| `auto_enter` | `true` で、貼り付けたあと Enter を押す |
| `beep` | 開始音・終了音 |
| `restore_clipboard` | 貼り付けたあと、元のクリップボードに戻す |
| `remove_fillers` | 「えー」「あのー」などを消す |
| `dictionary_file` | 辞書ファイルの名前 |
| `initial_prompt` | よく使う固有名詞・専門用語。書いておくと認識されやすくなる |

### 辞書（dictionary.yaml）

「誤変換: 正しい表記」を1行ずつ書きます。**保存すれば、起動し直さなくても次の変換から反映されます。**

```yaml
アンドフォード: アンドフォート
じゅうせつ: 重説
```

### API 版を使う時

API キーは、ファイルに書かず環境変数に入れます（PowerShell で1回だけ実行し、アプリを起動し直します）。

```
setx OPENAI_API_KEY "ここにキー"
```

そのあと `config.yaml` の `engine` を `api` にします。API 版では、音声が OpenAI に送られます。

## ログ

`logs` フォルダに、日別のファイル（例：`2026-12-03.log`）で残ります。
**話した内容（文字起こし結果）もログに残ります。** 不要になったファイルは消して構いません。

## よくあるトラブル

| 症状 | 確かめること |
|---|---|
| 文字が入らない | アイコンが黒（一時停止中）になっていないか。ログに「短すぎる」「ほぼ無音」と出ていないか |
| 小声だと無視される | `silence_threshold` を `0.005` などに下げる |
| 聞き間違いが多い | `local_model` を `medium` にする。固有名詞は `initial_prompt` や辞書に足す |
| 話し始めが欠ける | キーを押して、開始音が鳴ってから話す |
| 管理者として開いた画面に入らない | アプリを管理者として起動する（通常の起動では、管理者の画面にはキーを送れません） |
| 「マイクを使えません」と通知が出る | USB マイクの接続と、Windows の「設定 → プライバシーとセキュリティ → マイク」を確かめる |
| GPU で動かない | `py -m pip install -r requirements-gpu.txt` を実行する。入れなくても CPU で動きます |
| 文字が2回入る | 二重起動は防いでいますが、念のためトレイのアイコンが1つか確かめる |
| 画像をコピーしていたのに消えた | 元に戻せるのは文字だけです。画像・ファイルのコピーは、音声入力のあと消えます |
| 何が起きたか知りたい | トレイのメニュー「ログフォルダを開く」から、今日のログを見る |

## macOS で使う時

（Windows で作って確かめたアプリです。mac では動作を確かめていません。）

1. `python3 -m pip install -r requirements.txt` → `python3 main.py`
2. 「システム設定 → プライバシーとセキュリティ」で、起動に使うアプリ（ターミナルなど）に次の権限を与える
   - **アクセシビリティ**（Cmd+V を送るため）
   - **入力監視**（録音キーを監視するため）
   - **マイク**
3. 自動起動：「システム設定 → 一般 → ログイン項目」に、起動用のスクリプト（またはアプリ）を追加する
4. `config.yaml` の `hotkey` は、mac のキーボードにあるキー（`alt_r` など）に変える

## exe にする時（任意）

Python の入っていないパソコンに配りたい時は、PyInstaller で exe にできます（こちらも未確認の手順です）。

```
py -m pip install pyinstaller
py -m PyInstaller --noconsole --name PushToTalk --collect-all faster_whisper --collect-all ctranslate2 main.py
```

`dist\PushToTalk` フォルダに、`config.yaml` と `dictionary.yaml` をコピーして使います。

## ファイル構成

| ファイル | 役割 |
|---|---|
| `main.py` | エントリーポイント（全体の流れ） |
| `recorder.py` | 録音 |
| `hotkey.py` | キー監視 |
| `transcriber.py` | 文字起こし（ローカル／API） |
| `postprocess.py` | フィラー除去・辞書置換 |
| `paster.py` | クリップボード貼り付け |
| `tray.py` | トレイアイコン |
| `sound.py` | 開始音・終了音 |
| `applog.py` | ログ |
| `config.py` / `config.yaml` | 設定 |
| `dictionary.yaml` | 辞書 |
| `single_instance.py` | 二重起動の防止 |
| `install_startup.py` | スタートアップへの登録 |
| `check_env.py` | 環境の確認 |
