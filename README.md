# ClipDL Studio

旧名称はClipDownloaderです。設定・認証・キュー・編集下書きの互換性を保つため、保存先の `%LOCALAPPDATA%\ClipDownloader` と既存の `clip-downloader` 起動コマンドは継続使用します。

YouTube動画を検索・保存し、必要な場面をMP4に切り出して、日本語字幕を作成できるWindowsデスクトップアプリです。保存済み動画の編集と文字起こしはPC上で実行します。

## 主な機能

- **検索とダウンロード** — キーワード検索または動画URLから、全編・指定区間を取得できます。複数動画をキューに追加し、同時に1〜4件を処理できます。待機中・中断・失敗した項目は再起動後も復元されます。
- **リサーチ** — 切り抜き動画の概要欄から元配信候補を集め、リンク元のチャンネル数と切り抜き本数を確認できます。
- **YouTubeアカウント連携** — 読み取り専用で高評価動画・追加日時・再生リストを表示します。検索結果や一覧の右クリックから動画をDLキューに追加できます。
- **クリップ作成** — 保存済みMP4を再生しながら開始・終了を指定し、1区間を切り出したり、複数区間を好きな順で1本にまとめたりできます。
- **日本語字幕** — faster-whisperで全編または指定範囲を文字起こしし、時刻付き字幕をSRTと解析JSONに保存します。ClipDL Studioでは日本語と英訳を編集し、完成プレビューと同じレイアウトでMP4に焼き込めます。
- **Studio連携（任意）** — 対応する外部のVTuber Clip Studioを導入している場合は、解析履歴から字幕と素材を引き渡せます。トピック編集、翻訳、動画の公開準備は連携先Studioの機能です。

## システム要件

| 用途 | 用意するもの |
| --- | --- |
| 基本動作 | 動作確認環境はWindows 11 x64。動画・一時ファイルを書き込める保存先を用意します。初期値は `D:\Youtube` です。Dドライブがない場合は「参照…」で別のフォルダを選べます。 |
| ソースから起動・EXE作成 | Windows版Git、PowerShell、uv。セットアップスクリプトがPython 3.12と固定バージョンの依存を取得します。FFmpegとDenoはプロジェクトの依存に含まれます。 |
| YouTube検索・動画取得 | インターネット接続。公開動画の検索・URL指定にはGoogleアカウント連携やAPIキーは不要です。 |
| 高評価・再生リストの参照 | Googleアカウント、ブラウザ、YouTube Data API v3を有効にしたデスクトップアプリ用OAuthクライアントJSON。 |
| クリップの映像プレビュー | Microsoft Edge WebView2 Runtime。時刻を直接入力して切り出す方法もあります。 |
| ローカル文字起こし | CPUで実行できます。GPUを使う場合はCUDA対応NVIDIA GPUと対応ドライバーが必要です。モデルの初回取得にはネット接続とモデル保存用の空き容量が必要です。既定の `large-v3` はモデル本体だけで約3.1 GBです。 |
| Studio・Codex連携 | WSL上に対応版のStudioとEngineを別途用意します。日本語チェックを使う場合は、WSL側でCodex CLIへのログインも必要です。 |

## 起動方法

**ソースから起動する場合**は、Windows版uvを導入し、このリポジトリを取得します。リポジトリのルートでPowerShellを開いて実行してください。[uvのインストール手順](https://docs.astral.sh/uv/getting-started/installation/)

```powershell
# 初回セットアップ
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1

# アプリを起動
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

**ビルド済みフォルダから起動する場合**は、`ClipDLStudio` フォルダ全体を展開し、中の `ClipDLStudio.exe` を実行します。自分でビルドした場合は `dist\latest-build.json` で最新のEXEの場所を確認できます。

## 最初のダウンロード

1. 「ダウンロード・範囲書き出し」タブに単体動画のURLを1行ずつ入力します。
2. 保存先と画質を選び、「キューに追加・開始」を押します。
3. 完了した動画は「ダウンロード済み」タブから開けます。中断した場合はキューで元の行を選び、「選択したDLを再開」を押します。全編DLは配信元が対応していれば続きから、区間指定DLは指定区間の先頭から取得します。

Googleアカウントの接続、範囲クリップ、文字起こし、Studioへの取り込みの手順は[操作ガイド](docs/usage.md)にまとめています。

## 設定・データの保存場所

| データ | 保存場所 |
| --- | --- |
| 動画・クリップ・字幕 | ユーザーが選んだ保存先。各動画のフォルダに取得情報や解析結果を保存します。 |
| 設定・再開用キュー | `%LOCALAPPDATA%\ClipDownloader\settings.json` と `download-queue.db` |
| 文字起こしモデル | `%LOCALAPPDATA%\ClipDownloader\models\` |
| YouTube認証 | OAuthクライアントJSONはリポジトリ外に保存して指定します。アプリはトークンをWindows DPAPIで暗号化し、`%LOCALAPPDATA%\ClipDownloader\youtube-token.dat` に保存します。 |

## 開発・検証

Windows版uv・Gitを使います。Python 3.12と依存は `.venv` に分離し、WSLと共有しません。

```powershell
uv run --locked clip-downloader --check
uv run --locked clip-downloader --smoke
uv run --locked ruff check .
uv run --locked python -m unittest discover -s tests -v
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

テストはローカルHTTPサーバーと生成した短い動画を使い、外部動画を大量取得しません。
UIテストはWindows上で短時間ウィンドウを表示します。
`build.ps1` は毎回 `dist\build-日時\ClipDLStudio` に別版を作り、起動中のアプリを終了させません。
最新exeのパスは `dist\latest-build.json` に記録します。

## 構成・依存

- `src/clip_downloader/app.py`: Tkinter画面、設定、プロセス管理
- `src/clip_downloader/download.py`: 入力検証、yt-dlp実行、取得情報保存
- `src/clip_downloader/jobs.py`: 並列数・個別キャンセル・待機キュー
- `src/clip_downloader/history.py`: 完了ファイル照合とプロセス間ロック
- `tests/`: 全編／区間取得、重複防止、並列制御、キャンセル、エラー復帰の検証
- `scripts/`: Windows用セットアップ、起動、exeビルド

`yt-dlp[default]` のEJSとDenoを同梱し、別途Node.jsの導入は不要です。
FFmpegはimageio-ffmpegのWindows wheelから供給します。
[yt-dlpのEJS構成](https://github.com/yt-dlp/yt-dlp/wiki/EJS)

依存更新は `uv lock --upgrade` → `uv sync --locked` → テスト → exe再ビルド。
`pyproject.toml`・`uv.lock`・`.python-version` はGit管理します。
動画・Cookie・認証情報・個人設定・ログ・仮想環境・exeはGit管理しません。

配布前に同梱依存のライセンス・告知を確認し、Python未導入のWindowsでも検証してください。
現時点のexeはこのPCでの利用・動作確認用です。
