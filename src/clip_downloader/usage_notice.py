"""Reviewable usage notice; acknowledgement is not a platform authorization."""
import tkinter as tk
import webbrowser
from tkinter import ttk

NOTICE_VERSION = 1
NOTICE_TEXT = """ClipDL Studio 利用上の注意・免責事項

1. 保存・編集・公開の権利を確認してください
自身が権利を持つ動画、権利者から必要な許可を得た動画、その他適用法で認められる範囲で利用してください。違法にアップロードされたと知りながらのダウンロードや、無断転載・権利侵害を目的とする利用はしないでください。切り抜きの公開には、権利者のガイドラインや許諾条件の確認が必要です。

2. 配信元の利用規約も別途適用されます
YouTubeなどの配信元の最新の利用規約を確認してください。個人利用・非営利目的、動画が公開されていること、権利者の許可だけで、配信元がダウンロードを認めているとは限りません。YouTubeの規約は、許可のないダウンロードや自動アクセスなどを制限しています。APIポリシーにも、事前の書面承認なしの動画保存等を禁止する規定があります。

3. 本アプリはYouTube公式アプリではありません
本アプリの利用、OAuthでのアカウント接続、APIの利用許可、本注意事項の確認は、YouTubeによるダウンロード機能の承認を意味しません。yt-dlp等の第三者ソフトウェアを使用しますが、その普及や提供をもって適法性・規約適合性を保証するものではありません。

4. 動作・解析結果について
配信元や依存ソフトウェアの変更により、ダウンロード等が利用できなくなる場合があります。字幕・翻訳・解析結果には誤りが含まれることがあります。公開前に内容を確認し、必要なデータは別途バックアップしてください。利用方法に応じて、配信元からアクセスやアカウントを制限される可能性があります。

5. 免責の範囲
本アプリは現状のまま提供され、動作の継続性、取得・解析結果の正確性、特定目的への適合性を保証しません。利用者は、対象コンテンツの権利と配信元の規約を確認し、適用法に従って利用してください。適用法で認められる範囲で、開発者は本アプリの利用によって生じた損害について責任を負いません。ただし、故意・重過失による責任や、その他法令上免除・制限できない責任を免除するものではありません。

この注意事項は、権利者や配信元からの許諾に代わるものではなく、法律上の個別判断を示すものでもありません。
"""


class UsageNotice:
    def __init__(self, parent, acknowledge):
        self.acknowledge = acknowledge
        self.window = tk.Toplevel(parent)
        self.window.title("利用上の注意・免責事項 — ClipDL Studio")
        from clip_downloader.theme import size_dialog
        size_dialog(self.window, 820, 640)
        self.window.transient(parent)
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(0, weight=1)
        body = ttk.Frame(self.window, padding=16)
        body.grid(row=0, column=0, sticky="nsew")
        self.text = tk.Text(body, wrap="word", width=72, height=22, padx=12, pady=12)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(fill="both", expand=True)
        self.text.insert("1.0", NOTICE_TEXT)
        self.text.configure(state="disabled")
        links = ttk.Frame(self.window, padding=(16, 0))
        links.grid(row=1, column=0, sticky="ew")
        for label, url in (("YouTube利用規約", "https://www.youtube.com/static?template=terms"),
                           ("YouTube APIポリシー", "https://developers.google.com/youtube/terms/developer-policies?hl=ja")):
            ttk.Button(links, text=label, command=lambda target=url: webbrowser.open(target)).pack(side="left", padx=(0, 8))
        self.status = tk.StringVar()
        ttk.Label(self.window, textvariable=self.status, wraplength=700).grid(row=2, column=0, sticky="w", padx=16)
        actions = ttk.Frame(self.window, padding=16)
        actions.grid(row=3, column=0, sticky="ew")
        ttk.Label(actions, text="設定からいつでも読み直せます。").pack(side="left")
        ttk.Button(actions, text="内容を確認しました", command=self.confirm).pack(side="right")
        self.window.bind("<Control-w>", lambda _: self.window.destroy())

    def confirm(self):
        if self.acknowledge():
            self.window.destroy()
        else:
            self.status.set("確認状態を保存できませんでした。設定の保存先を確認してください。")
