"""Shared quiet, rounded desktop theme; generated assets scale with Windows DPI."""
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

BG = '#f7f7f8'
SURFACE = '#ffffff'
FIELD = '#ffffff'
TEXT = '#252525'
MUTED = '#676767'
BORDER = '#dddddf'
SELECT = '#dcece5'


def size_dialog(window, width, height):
    scale = window.winfo_fpixels('1i') / 96
    width = min(round(width * scale), window.winfo_screenwidth() - round(40 * scale))
    height = min(round(height * scale), window.winfo_screenheight() - round(100 * scale))
    window.geometry(f'{width}x{height}')
    window.minsize(min(width, round(790 * scale)), min(height, round(460 * scale)))


def apply_theme(root):
    style = ttk.Style(root)
    style.theme_use('clam')
    root.configure(background=BG)
    options = {
        '*Background': BG, '*Foreground': TEXT, '*selectBackground': SELECT,
        '*selectForeground': TEXT, '*insertBackground': TEXT,
        '*Text.background': FIELD, '*Text.relief': 'flat', '*Text.borderWidth': 0,
        '*Text.highlightThickness': 1, '*Text.highlightBackground': BORDER,
        '*Text.highlightColor': '#648c79', '*Text.padX': 8, '*Text.padY': 6,
        '*Canvas.background': BG, '*Canvas.highlightThickness': 0,
        '*Menu.background': FIELD, '*Menu.foreground': TEXT,
        '*Menu.activeBackground': BORDER, '*Menu.activeForeground': TEXT,
        '*Menu.relief': 'flat', '*Menu.borderWidth': 0,
        '*Button.background': SURFACE, '*Button.foreground': TEXT,
        '*Button.activeBackground': BORDER, '*Button.activeForeground': TEXT,
        '*Button.relief': 'flat', '*Button.borderWidth': 0,
        '*Button.highlightThickness': 0,
        '*TCombobox*Listbox.background': FIELD, '*TCombobox*Listbox.foreground': TEXT,
        '*TCombobox*Listbox.selectBackground': SELECT,
    }
    for name, value in options.items():
        root.option_add(name, value)
    style.configure('.', background=BG, foreground=TEXT, bordercolor=BORDER,
                    darkcolor=BG, lightcolor=BG, troughcolor=SURFACE,
                    selectbackground=SELECT, selectforeground=TEXT, font='TkDefaultFont')
    style.configure('TFrame', background=BG)
    style.configure('TLabel', background=BG, foreground=TEXT)
    style.configure('TLabelframe', background=BG, bordercolor=BORDER, relief='flat')
    style.configure('TLabelframe.Label', background=BG, foreground=MUTED)
    style.configure('TEntry', fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT,
                    padding=(8, 6), borderwidth=1)
    style.configure('TCombobox', fieldbackground=FIELD, foreground=TEXT, arrowcolor=MUTED,
                    padding=(6, 4), borderwidth=1)
    style.map('TCombobox', fieldbackground=[('readonly', FIELD), ('disabled', SURFACE)],
              foreground=[('disabled', MUTED), ('readonly', TEXT)], selectbackground=[('readonly', FIELD)])
    style.configure('TSpinbox', fieldbackground=FIELD, foreground=TEXT, arrowcolor=MUTED, padding=5)
    for kind in ('TCheckbutton', 'TRadiobutton'):
        style.configure(kind, background=BG, foreground=TEXT, indicatorbackground=FIELD,
                        indicatorforeground=TEXT, padding=(2, 4))
        style.map(kind, background=[('active', BG)], foreground=[('disabled', '#777777')])
    style.configure('Treeview', background=SURFACE, fieldbackground=SURFACE, foreground=TEXT,
                    borderwidth=0, relief='flat')
    style.map('Treeview', background=[('selected', SELECT)], foreground=[('selected', TEXT)])
    style.configure('Treeview.Heading', background=FIELD, foreground=MUTED,
                    relief='flat', padding=(8, 8))
    style.map('Treeview.Heading', background=[('active', BORDER)])
    style.configure('TNotebook', background=BG, borderwidth=0, tabmargins=(4, 4, 4, 6))
    for direction in ('Vertical', 'Horizontal'):
        style.configure(direction+'.TScrollbar', background=BORDER, troughcolor=BG,
                        borderwidth=0, arrowcolor=MUTED, arrowsize=12)
        style.map(direction+'.TScrollbar', background=[('active', '#aaaaaf')])
        style.configure(direction+'.TProgressbar', background='#7aa98f', troughcolor=FIELD,
                        borderwidth=0)
    # Nine-slice images retain true rounded corners at every button width.
    size = max(24, root.winfo_pixels('22p'))
    radius = max(6, root.winfo_pixels('6p'))
    images = []
    def tile(fill, outline, gap=0):
        image = Image.new('RGBA', ((size+gap*2)*3, size*3))
        ImageDraw.Draw(image).rounded_rectangle((gap*3+1, 1, (size+gap)*3-2, size*3-2),
                                               radius=radius*3, fill=fill, outline=outline, width=3)
        photo = ImageTk.PhotoImage(image.resize((size+gap*2, size), Image.Resampling.LANCZOS), master=root)
        images.append(photo)
        return photo
    normal, hover, pressed, disabled = [tile(*colors) for colors in
        ((FIELD, BORDER), ('#eeeeef', '#c7c7ca'), ('#dddddf', '#9b9ba0'), (SURFACE, '#e5e5e7'))]
    style.element_create('Modern.button', 'image', normal,
                         ('disabled', disabled), ('pressed', pressed), ('active', hover),
                         ('focus', hover), border=radius, padding=0, sticky='nsew')
    style.layout('TButton', [('Modern.button', {'sticky': 'nsew', 'children': [
        ('Button.padding', {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]})]})])
    style.configure('TButton', padding=(10, 6), anchor='center', foreground=TEXT)
    style.map('TButton', foreground=[('disabled', '#777777')])
    style.configure('Primary.TButton', foreground='white', padding=('12p', '6p'))
    style.element_create('Primary.fill', 'image', tile('#08755f', '#08755f'),
                         ('disabled', disabled), ('pressed', tile('#064d40', '#064d40')),
                         ('active', tile('#096550', '#096550')), border=radius, sticky='nsew')
    style.layout('Primary.TButton', [('Primary.fill', {'sticky': 'nsew', 'children': [
        ('Button.padding', {'sticky': 'nsew', 'children': [('Button.label', {'sticky': 'nsew'})]})]})])
    style.layout('Main.TNotebook.Tab', [])
    style.configure('Main.TNotebook', tabmargins=0)
    gap = max(4, root.winfo_pixels('3p'))
    tab_normal = tile(FIELD, BORDER, gap)
    tab_hover = tile('#eeeeef', '#c7c7ca', gap)
    selected = tile(SELECT, '#abcabd', gap)
    style.element_create('Modern.tab', 'image', tab_normal, ('selected', selected),
                         ('active', tab_hover), border=(radius+gap, radius), padding=0, sticky='nsew')
    style.layout('TNotebook.Tab', [('Modern.tab', {'sticky': 'nsew', 'children': [
        ('Notebook.padding', {'sticky': 'nsew', 'children': [('Notebook.label', {'sticky': 'nsew'})]})]})])
    style.configure('TNotebook.Tab', padding=(10, 7), foreground=MUTED)
    style.map('TNotebook.Tab', foreground=[('selected', TEXT), ('active', TEXT)])
    root._modern_theme_images = images
