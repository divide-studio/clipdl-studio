# ClipDL Studio

**開発中のα版（v0.1.0）** — Windows向け動画クリップ・字幕編集アプリです。

機能・操作方法・保存データ形式は開発中に変更される場合があります。動作確認は開発環境のWindows 11 x64で行っています。編集元の動画や下書きはバックアップを取り、まずコピーした素材でお試しください。不具合報告は[Issues](https://github.com/divide-studio/clipdl-studio/issues)へお願いします。ログ・画像を添付する際は、認証情報や個人情報を取り除いてください。

現時点ではソースコードを公開しています。配布用EXEのリリースはまだありません。

旧名称はClipDownloaderです。設定・認証・キュー・編集下書きの互換性を保つため、保存先の `%LOCALAPPDATA%\ClipDownloader` と既存の `clip-downloader` 起動コマンドは継続使用します。

YouTube動画を検索・保存し、必要な場面をMP4に切り出して、日本語字幕を作成できるWindowsデスクトップアプリです。保存済み動画の編集と文字起こしはPC上で実行します。

## 主な機能

- **検索とダウンロード** — キーワード検索または動画URLから、全編・指定区間を取得できます。複数動画をキューに追加し、同時に1〜4件を処理できます。待機中・中断・失敗した項目は再起動後も復元されます。
- **リサーチ** — 切り抜き動画の概要欄から元配信候補を集め、リンク元のチャンネル数と切り抜き本数を確認できます。
- **YouTubeアカウント連携** — 読み取り専用で高評価動画・追加日時・再生リストを表示します。検索結果や一覧の右クリックから動画をDLキューに追加できます。
- **下見・クリップ作成** — 保存済みMP4の倍速再生、直前30秒の候補保存、視聴位置からの再開に対応します。区間ごとのタイトルを付け、1区間を切り出したり、複数区間を好きな順で1本にまとめたりできます。
- **日本語字幕** — faster-whisperで全編または指定範囲を文字起こしし、時刻付き字幕をSRTと解析JSONに保存します。ClipDL Studioでは日本語と英訳を編集し、完成プレビューと同じレイアウトでMP4に焼き込めます。
- **内蔵ClipStudio** — TL（字幕）の編集・非表示、話者・アイコン・色の設定、数字キーによる話者割当、解説の追加、イントロ・区間タイトルのプレビューと字幕付きMP4書き出しに対応します。
- **Codex・公開準備（任意）** — Windows版Codexを使った日本語チェック・英語化・公開準備、YouTubeへの非公開アップロードに対応します。日本語チェックと要確認一覧にWSLは不要です。

## システム要件

| 用途 | 用意するもの |
| --- | --- |
| 基本動作 | 動作確認環境はWindows 11 x64。動画・一時ファイルを書き込める保存先を用意します。初期値は `%USERPROFILE%\Videos\ClipDL Studio` です。既存の保存先設定を引き継ぎます。 |
| ソースから起動・EXE作成 | Windows版Git、PowerShell、uv。セットアップスクリプトがPython 3.12と固定バージョンの依存を取得します。FFmpegとDenoはプロジェクトの依存に含まれます。 |
| YouTube検索・動画取得 | インターネット接続。公開動画の検索・URL指定にはGoogleアカウント連携やAPIキーは不要です。 |
| 高評価・再生リストの参照 | Googleアカウント、ブラウザ、YouTube Data API v3を有効にしたデスクトップアプリ用OAuthクライアントJSON。 |
| クリップの映像プレビュー | Microsoft Edge WebView2 Runtime。時刻を直接入力して切り出す方法もあります。 |
| ローカル文字起こし | CPUで実行できます。GPUを使う場合はCUDA対応NVIDIA GPUと対応ドライバーが必要です。モデルの初回取得にはネット接続とモデル保存用の空き容量が必要です。既定の `large-v3` はモデル本体だけで約3.1 GBです。 |
| 英語化・公開準備 | Windows版の `codex.exe` とログインが必要です。YouTubeへのアップロードには、アップロード権限を持つOAuth設定と接続が別途必要です。 |
| 外部Studio連携 | WSL上に対応版のStudioとEngineを別途用意します。これらの外部アプリは本リポジトリに含まれません。 |

## α版の制約と利用上の注意

- 基本の動画編集・ローカル文字起こしはWindows側で実行します。日本語チェックなど、一部の機能は外部環境に依存しており、このリポジトリだけでは利用できません。
- イントロ・アウトロのBGMなど、開発環境にある追加素材は同梱していません。「設定」からアウトロ用MP3を登録できます。音源がない場合、新しい編集のアウトロはオフです。
- 自身が権利を持つ素材や必要な許可を得た素材など、利用が認められる範囲で使用し、配信元の利用規約も確認してください。アプリ内の[利用上の注意・免責事項](src/clip_downloader/usage_notice.py)も参照してください。
- 本アプリはYouTube・Google・ホロライブの公式アプリではありません。登録済みキャラクターの画像・名称などの権利は各権利者に帰属します。
- 本リポジトリのソースコードに対するライセンスは、現時点では未設定です。オープンソースライセンスによる利用許諾はまだ付与していません。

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

[リニューアル計画と進捗](docs/renewal.md)に、Phase 1〜5の目的、実装状況、別のPCで開発を再開する手順をまとめています。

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


## 動画分析（Studio）

1. 「管理 → YouTube連携」でデスクトップ用のOAuth JSONを選択します。Google CloudではYouTube Data API v3とYouTube Analytics APIを有効にしてください。
2. 「管理 → 動画分析」で「分析用に接続」を押し、対象チャンネルの閲覧を許可します。分析用の接続は高評価・再生リスト用や投稿用とは別です。動画分析は投稿や公開状態の変更を行いません。
3. 投稿一覧を開くと最新の動画を選択します。タイトル、動画ID、URLで絞り込めます。グラフにマウスを合わせると時刻と維持率を表示し、クリックでその時刻のYouTube動画を開きます。未集計の分析値は「—」になります。
4. 再生回数は動画の現在値、平均視聴時間と平均視聴率は公開から取得日までの集計済みの値です。「時刻別の数値」に取得対象期間も表示します。コメントは同じチャンネルで接続済みの投稿用認証を読み取りにだけ使い、親コメントを新着順に50件ずつ表示します。
5. 投稿一覧と再生回数は再読み込み時に全ページを照合します。分析結果は選択した動画単位で4時間（未集計は10分）、サムネイルはURLごとに24時間再利用します。「再読み込み」は選択中の動画の分析結果も取り直します。コメントはディスクに保存しません。
6. 「分析用の接続を解除」はこのPCから分析用の認証情報を削除します。保存済みの分析結果・サムネイルも削除したい場合は、アプリを閉じて %LOCALAPPDATA%\ClipDownloader\video-analysis 内の対象チャンネルのフォルダーを削除してください。
