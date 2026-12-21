# ClipDL Studio 開発指示

このリポジトリは Windows デスクトップアプリです。開発・検証・EXE ビルドは Windows 側の PowerShell と、このリポジトリの `.venv` を使います。WSL の Python 環境で Windows の動作確認を代用しないでください。

## 作業の進め方

- 作業前に `git status --short` を確認し、ユーザーや他の作業者の未コミット変更を保護する。
- リニューアルやフェーズ番号を指定された作業では、まず [リニューアル計画と進捗](docs/renewal.md) を確認する。進捗が変わったら、同じ変更で実装状況・検証結果・残作業を更新する。
- 依存は `uv.lock` に固定する。普段の検証では `uv run --locked` を使い、環境を毎回作り直さない。
- UI を変更したら Windows 上で起動を確認する。認証・保存・ダウンロードなどの変更は、対応する既存テストも実行する。
- EXE は `scripts/build.ps1` で作る。ビルド先は `dist/build-日時/`、最新の場所は `dist/latest-build.json`。配布には `ClipDLStudio` フォルダ全体が必要。
- 変更内容に応じて `uv run --locked ruff check .`、`uv run --locked python -m unittest discover -s tests -v`、`uv run --locked clip-downloader --check`、`uv run --locked clip-downloader --smoke` を使う。

## 認証情報と公開リポジトリ

- OAuth クライアント JSON、アクセストークン、更新トークン、Cookie、動画、個人設定、ビルド成果物を Git に追加しない。
- YouTube 連携の OAuth JSON はリポジトリ外に置く。アプリのトークンは `%LOCALAPPDATA%\ClipDownloader\youtube-token.dat` に Windows DPAPI で暗号化して保存する。
- YouTube の実アカウントを使う確認では、認証先のチャンネル名を確かめる。トークンや OAuth JSON の内容をログやチャットに表示しない。
- コミット前に差分と追加ファイルを確認する。Git のローカルユーザーは `divide-studio`、メールは GitHub の noreply を使う。

詳しい使い方とセットアップは `README.md` を参照する。
