"""Shared Windows-native ending card and Studio jingle."""
import os
from pathlib import Path

from PIL import Image, ImageDraw

from clip_downloader.captions import caption_font

DURATION = 6
VOLUME = .34


def music_path():
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'ClipDownloader/assets/outro-jingle.mp3'


def intro_music_path():
    return music_path().with_name('opening-bgm.ogg')


def card(path, width=1280, height=720):
    image = Image.new('RGB', (width, height), '#eef8fd')
    draw = ImageDraw.Draw(image)
    sx, sy = width/1280, height/720
    draw.rounded_rectangle((width*.08, height*.14, width*.92, height*.86), radius=round(28*sy), fill='white', outline='#ffbd59', width=max(1,round(3*sy)))
    def text(value, y, size, color):
        font = caption_font(round(size*sy))
        while draw.textlength(value, font=font)>width*.78 and size>16:
            size-=1
            font=caption_font(round(size*sy))
        draw.text((width/2,y*sy),value,font=font,anchor='mt',fill=color)
    text('THANK YOU FOR WATCHING!',160,25,'#bd7b0f')
    text('Enjoyed the clip?',235,40,'#102b4f')
    text('Please like & subscribe!',295,40,'#102b4f')
    text('チャンネル登録と高評価をよろしくお願いします！',375,27,'#bd7b0f')
    for x, label in ((450,'♥ LIKE'),(830,'＋ SUBSCRIBE')):
        draw.rounded_rectangle(((x-140)*sx,445*sy,(x+140)*sx,505*sy),radius=round(28*sy),fill='#ffe1a1')
        draw.text((x*sx,462*sy),label,font=caption_font(round(23*sy)),anchor='mt',fill='#102b4f')
    image.save(path)
    return Path(path)
