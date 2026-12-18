"""Standalone Behzad Color Studio scene editor using only the Python standard GUI.

The 0.7.0 edition introduced 3D scene authoring; 0.8.0 builds on it.
This deliberately does not force a second large GUI dependency on the stable
Panda3D runtime. The central map is a precise editable plan view; the 3D
preview uses the actual game renderer in a separate window.
"""
from __future__ import annotations
from game.ui.language import tr, language, remember_language, set_language, initialize_language
import json
from pathlib import Path
from editor.child_processes import GameChildren
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from PIL import Image, ImageDraw, ImageFont, ImageTk
from editor.model import LevelDocument, ALLOWED_OBJECTS, safe_project_name
from game.core.decor import parse_layers, DEFAULT_LAYER
from editor.persian_text import display_text
from game.territory.themes import THEMES
from game.territory.water_settings import WaterSettings,CONTROLS,PALETTES
from game.core.powers import PowerSettings,ABILITIES
from game.core.modes import MatchRules, VICTORY_MODES
from game.core.grenade import GrenadeSettings
from game.territory.scene_settings import SceneSettings, SCENE_LIMITS, BOOL_KEYS, PRESETS
from game.territory.cinematic_settings import CinematicSettings

# Native Tk ComboBox can draw Persian in reversed glyph order on some systems.
# The heading remains rasterized Persian; only native option text is ASCII.
THEME_CHOICES={'sky_island':'Sky Island','neon_city':'Neon City','prism_garden':'Prism Gardens'}

ROOT=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1]))
PROJECTS=(Path.home()/'BehzadColorStudio'/'projects') if getattr(sys,'frozen',False) else (ROOT/'projects')
LEVELS=ROOT/'levels'
BG='#11192e'
PANEL='#192640'
PANEL2='#22314f'
INK='#eaf4ff'
MUTED='#a8bddb'
ACCENT='#19c9f3'
ORANGE='#ff9e39'
CELL=43

LABELS={'block':'مانع','erase':'حذف مانع','spawn_blue':'شروع آبی',
        'spawn_orange':'شروع نارنجی','crystal':'کریستال','column':'ستون',
        'crate':'جعبه','clear_decor':'حذف شیء','bonus':'خانه امتیاز ×۲',
        'speed_pad':'سکوی سرعت','paint_fountain':'چشمه رنگی'}
COLORS={'block':'#273249','spawn_blue':'#19c8ff','spawn_orange':'#ff9b3d',
        'crystal':'#c765ed','column':'#9be4d7','crate':'#bc916b','bonus':'#ffe169',
        'speed_pad':'#46e9a2','paint_fountain':'#ff80be'}

class Studio:
    def __init__(self,root:tk.Tk,document=None):
        self.root=root
        self.root.title(tr('Behzad Color Studio 0.17.11.2 | محیط اختصاصی جنگ قلمرو رنگی بهزاد'))
        self.root.geometry('1240x810')
        self.root.minsize(1080,700)
        self.root.configure(bg=BG)
        self.game_children=GameChildren()  # Own Play / Preview subprocesses.
        self.restart_language=False
        if document is None:
            self.doc=LevelDocument.load(LEVELS/'island01.json')
            self.doc.path=None  # Built-in demo is a template; never overwrite a bundled file.
        else:
            self.doc=document  # Preserve unsaved edits and undo/redo on a language restart.
        self.tool=tk.StringVar(value='block')
        self.status=tk.StringVar(value='ویرایشگر نقشه آماده است — با ابزارها روی میدان کلیک کنید.')
        self.theme_selection=tk.StringVar(value=self.doc.data.get('theme','sky_island'))
        self.water_variable=tk.BooleanVar(value=self.doc.data.get('water_enabled',True))
        self.particles_variable=tk.BooleanVar(value=self.doc.data.get('particles_enabled',True))
        self.bomb_variable=tk.BooleanVar(value=self.doc.data.get('color_bomb_enabled',True))
        self.zoom=1.0
        self.cell_px=CELL
        self.current_cell=None
        self._build_style()
        self._build_ui()
        self._update_properties()
        self._draw()
        self._refresh_project_list()
        self._update_title()
        self.root.protocol('WM_DELETE_WINDOW',self._quit)
        self.root.bind('<Control-s>',lambda e:self.save())
        self.root.bind('<Control-Shift-S>',lambda e:self.save_as())
        self.root.bind('<Control-o>',lambda e:self.open_level())
        self.root.bind('<Control-n>',lambda e:self.new_level())
        self.root.bind('<Control-z>',lambda e:self._undo())
        self.root.bind('<Control-y>',lambda e:self._redo())
        self.root.bind('<F5>',lambda e:self.play())
        self.root.bind('<F6>',lambda e:self.preview())
        self.root.bind('<F7>',lambda e:self.open_scene3d())
        self.root.bind('<Control-e>',lambda e:self.export_windows_game())
        self.root.bind('<Control-Shift-P>',lambda e:self.open_physics_editor())
        self.root.bind('<Control-Shift-A>',lambda e:self.open_character_editor())
        self.root.bind('<Control-Shift-L>',lambda e:self.open_logic_editor())
        self.root.bind('<Control-Shift-I>',lambda e:self.open_ai_editor())
        self.root.bind('<Control-Shift-C>',lambda e:self.open_cinematic_editor())
        self.root.bind('<Control-Shift-O>',lambda e:self.open_performance_editor())
        self._project_mtime=None
        self.root.bind('<Destroy>',self._root_destroyed,add='+')
        self._poll_timer=self.root.after(950,self._poll_3d_edits)

    def _build_style(self):
        sty=ttk.Style(self.root)
        try:sty.theme_use('clam')
        except tk.TclError:pass
        sty.configure('Treeview',background=PANEL,foreground=INK,fieldbackground=PANEL,
                      rowheight=28,borderwidth=0,font=('Segoe UI',10))
        sty.map('Treeview',background=[('selected','#27648a')])
        sty.configure('Treeview.Heading',background=PANEL2,foreground=INK,font=('Segoe UI',10,'bold'))
        sty.configure('TScrollbar',background=PANEL2,arrowcolor=MUTED)

    def _font_path(self,bold=False):
        """Use a locally installed font. No fonts are bundled/distributed."""
        if sys.platform=='win32':
            base=Path('C:/Windows/Fonts')
            for name in (('tahomabd.ttf' if bold else 'tahoma.ttf'),
                         ('segoeuib.ttf' if bold else 'segoeui.ttf')):
                if (base/name).is_file():return str(base/name)
        # DejaVu Sans covers both Arabic presentation glyphs AND punctuation.
        # Arabic-only fonts can display tofu squares for parentheses and bars.
        for name in ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                     '/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf'
                     if bold else '/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf'):
            if Path(name).is_file():return name
        return None

    def _rtl_icon(self,text,bg,fg,size=14,bold=False):
        """Rasterize *visual-order* Persian glyphs without depending on RAQM.

        The Windows build in 0.2.0 showed mirrored Persian because optional
        HarfBuzz/FriBiDi shaping was not consistently present in Pillow.
        Use Unicode Arabic presentation forms + deterministic RTL run ordering,
        then Pillow's BASIC layout everywhere. Keep project text unchanged.
        """
        path=self._font_path(bold)
        font=(ImageFont.truetype(path,size,layout_engine=ImageFont.Layout.BASIC)
              if path else ImageFont.load_default())
        text=tr(text)
        lines=display_text(text).split('\n')
        sample=ImageDraw.Draw(Image.new('RGB',(1,1),bg))
        boxes=[sample.textbbox((0,0),line or ' ',font=font) for line in lines]
        lineheight=max(size+9, max((box[3]-box[1] for box in boxes),default=0)+6)
        width=max((box[2]-box[0] for box in boxes),default=0)+12
        img=Image.new('RGB',(max(12,width),max(10,lineheight*len(lines)+4)),bg)
        draw=ImageDraw.Draw(img)
        for i,(line,rect) in enumerate(zip(lines,boxes)):
            # Images contain already visually ordered text: NEVER set direction='rtl'.
            x=(6-rect[0]) if language() == 'en' else img.width-6-rect[2]
            y=3+i*lineheight-rect[1]
            draw.text((x,y),line,font=font,fill=fg)
        return ImageTk.PhotoImage(img,master=self.root)

    def _label(self,parent,text,*,size=10,color=INK,bold=False,**kw):
        image=self._rtl_icon(text,parent.cget('bg'),color,size=round(size*1.5),bold=bold)
        label=tk.Label(parent,image=image,bg=parent.cget('bg'),**kw)
        label.image=image  # pin only while the label is alive
        return label

    def _variable_label(self,parent,variable,*,color=ACCENT,size=10,maxchars=94):
        bg=parent.cget('bg')
        widget=tk.Label(parent,bg=bg)
        def redraw(*_):
            value=tr(variable.get())
            if len(value)>maxchars:
                value='…'+value[-(maxchars-1):]
            img=self._rtl_icon(value,bg,color,size=round(size*1.5))
            widget.configure(image=img)
            widget.image=img
        variable.trace_add('write',redraw)
        redraw()
        return widget

    def _button(self,parent,text,command,*,color=PANEL2,fg=INK,width=None):
        if text in ('+','−'):
            return tk.Button(parent,text=text,command=command,bg=color,fg=fg,
                             activebackground='#31577c',activeforeground='white',
                             font=('Segoe UI',14,'bold'),bd=0,padx=10,pady=6,cursor='hand2',
                             width=width if width else 2)
        image=self._rtl_icon(text,color,fg,size=15,bold=True)
        b=tk.Button(parent,image=image,command=command,bg=color,fg=fg,
                    activebackground='#31577c',activeforeground='white',
                    font=('Tahoma',10,'bold'),bd=0,relief='flat',padx=13,pady=8,
                    cursor='hand2')
        b.image=image
        return b

    def _build_ui(self):
        menu=tk.Menu(self.root,tearoff=False)
        languages=tk.Menu(menu,tearoff=False)
        languages.add_command(label='English',command=lambda:self.change_language('en'),
                              state='disabled' if language()=='en' else 'normal')
        languages.add_command(label='فارسی',command=lambda:self.change_language('fa'),
                              state='disabled' if language()=='fa' else 'normal')
        menu.add_cascade(label='Language / زبان',menu=languages)
        self.root.configure(menu=menu)
        rtl=language()=='fa'
        leading='right' if rtl else 'left'
        trailing='left' if rtl else 'right'
        top=tk.Frame(self.root,bg='#0b1428')
        top.pack(side='top',fill='x')
        tk.Label(top,text='BEHZAD COLOR STUDIO',fg=ACCENT,bg=top['bg'],
                 font=('Segoe UI',17,'bold')).pack(side='top',anchor='e' if rtl else 'w',padx=15,pady=(5,2))
        actions=tk.Frame(top,bg=top['bg'])
        actions.pack(fill='x',padx=8,pady=(0,5))
        toolbar=[

            ('پروژه جدید',self.new_level,PANEL2),('باز کردن',self.open_level,PANEL2),
            ('ذخیره',self.save,PANEL2),('ذخیره با نام',self.save_as,PANEL2),
            ('بازگشت',self._undo,PANEL2),('تکرار',self._redo,PANEL2),
            ('ویرایشگر 3D',self.open_scene3d,'#4f478f'),('پیش‌نمایش 3D',self.preview,'#255c7a'),('اجرای بازی  F5',self.play,'#247c67')]
        self.toolbar_buttons=[]
        for i,(title,callback,shade) in enumerate(toolbar):
            # Two compact rows keep every action visible at the minimum width.
            row,col=divmod(i,5)
            if rtl:col=4-col
            actions.columnconfigure(col,weight=1)
            button=self._button(actions,title,callback,color=shade)
            button.grid(row=row,column=col,sticky='ew',padx=2,pady=2)
            self.toolbar_buttons.append(button)
        tk.Frame(self.root,bg=ACCENT,height=2).pack(fill='x')
        body=tk.PanedWindow(self.root,orient='horizontal',bg=BG,bd=0,sashwidth=6,
                            sashrelief='flat')
        body.pack(fill='both',expand=True,padx=10,pady=10)
        tools=tk.Frame(body,bg=PANEL,width=220)
        center=tk.Frame(body,bg=BG)
        right=tk.Frame(body,bg=PANEL,width=335)
        self.tools_panel=tools
        self.properties_panel=right
        if rtl:
            body.add(right,minsize=245)
            body.add(center,minsize=430,stretch='always')
            body.add(tools,minsize=195)
        else:
            body.add(tools,minsize=195)
            body.add(center,minsize=430,stretch='always')
            body.add(right,minsize=245)
        tools_canvas=tk.Canvas(tools,bg=PANEL,highlightthickness=0,bd=0)
        tools_scroll=ttk.Scrollbar(tools,orient='vertical',command=tools_canvas.yview)
        tools_canvas.configure(yscrollcommand=tools_scroll.set)
        tools_scroll.pack(side=trailing,fill='y')
        tools_canvas.pack(side=leading,fill='both',expand=True)
        tools_inner=tk.Frame(tools_canvas,bg=PANEL)
        tools_window=tools_canvas.create_window((0,0),window=tools_inner,anchor='nw')
        tools_inner.bind('<Configure>',lambda e:tools_canvas.configure(scrollregion=tools_canvas.bbox('all')))
        tools_canvas.bind('<Configure>',lambda e:tools_canvas.itemconfigure(tools_window,width=e.width))
        self._left_panel(tools_inner)
        self._viewport(center)
        # Properties extend with future game features: scroll rather than clipping.
        right_canvas=tk.Canvas(right,bg=PANEL,highlightthickness=0,bd=0)
        right_scroll=ttk.Scrollbar(right,orient='vertical',command=right_canvas.yview)
        right_canvas.configure(yscrollcommand=right_scroll.set)
        right_scroll.pack(side=trailing,fill='y')
        right_canvas.pack(side=leading,fill='both',expand=True)
        right_inner=tk.Frame(right_canvas,bg=PANEL)
        right_window=right_canvas.create_window((0,0),window=right_inner,anchor='nw')
        right_inner.bind('<Configure>',lambda e:right_canvas.configure(scrollregion=right_canvas.bbox('all')))
        right_canvas.bind('<Configure>',lambda e:right_canvas.itemconfigure(right_window,width=e.width))
        self.right_canvas=right_canvas
        self._right_panel(right_inner)
        def initial_panes():
            if body.winfo_width() > 1000:
                body.sash_place(0, 335 if rtl else 220, 0)
                body.sash_place(1, body.winfo_width()-(220 if rtl else 335), 0)
        self._pane_timer=self.root.after(80,initial_panes)
        bottom=tk.Frame(self.root,bg='#0b1428',height=36)
        bottom.pack(fill='x',side='bottom')
        self._label(bottom,'  محیط طراحی نقشه — آزمون سه‌بعدی با F6',color=ACCENT).pack(side=leading,padx=10)
        self._variable_label(bottom,self.status,color=MUTED,size=9,maxchars=92).pack(side=trailing,padx=16)

    def _left_panel(self,parent):
        self._button(parent,'ساخت بازی ویندوز EXE',self.export_windows_game,color='#247c67').pack(fill='x',padx=10,pady=(12,7))
        self._label(parent,'ابزارهای طراحی',size=13,bold=True).pack(padx=12,pady=(8,12),anchor=('w' if language() == 'en' else 'e'))
        self.tool_buttons={}
        for tool in ('block','erase','spawn_blue','spawn_orange','crystal','column','crate','clear_decor','bonus','speed_pad','paint_fountain'):
            color='#174c70' if tool=='block' else PANEL2
            b=self._button(parent,LABELS[tool],lambda t=tool:self._select_tool(t),color=color)
            b.pack(fill='x',padx=12,pady=3)
            self.tool_buttons[tool]=b
        tk.Frame(parent,height=2,bg='#314664').pack(fill='x',padx=12,pady=13)
        self._label(parent,'نقشه‌های پروژه',size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(0,8))
        self.project_list=tk.Listbox(parent,bg='#101d34',fg=INK,
                                    selectbackground='#26658a',selectforeground='white',
                                    highlightthickness=0,bd=0,font=('Segoe UI',10),height=7)
        self.project_list.pack(fill='both',expand=True,padx=12)
        self.project_list.bind('<Double-1>',self._open_selected)
        self._button(parent,'باز کردن نقشه انتخابی',self._open_selected).pack(fill='x',padx=12,pady=12)

    def _viewport(self,parent):
        header=tk.Frame(parent,bg=PANEL2,height=48)
        header.pack(fill='x')
        leading='right' if language()=='fa' else 'left'
        trailing='left' if leading=='right' else 'right'
        self._label(header,'نمای طراحی زمین (ویرایش مستقیم)',size=12,bold=True).pack(side=leading,padx=16,pady=10)
        self._button(header,'−',lambda:self._zoom(.82),width=2).pack(side=trailing,padx=4,pady=3)
        self._button(header,'+',lambda:self._zoom(1.22),width=2).pack(side=trailing,padx=4,pady=3)
        wrap=tk.Frame(parent,bg=BG)
        wrap.pack(fill='both',expand=True,pady=5)
        self.canvas=tk.Canvas(wrap,background='#111a30',highlightthickness=0,
                              borderwidth=0,scrollregion=(0,0,700,550))
        bar_y=ttk.Scrollbar(wrap,orient='vertical',command=self.canvas.yview)
        bar_x=ttk.Scrollbar(wrap,orient='horizontal',command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=bar_y.set,xscrollcommand=bar_x.set)
        bar_y.pack(side='right',fill='y')
        bar_x.pack(side='bottom',fill='x')
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Button-1>',self._paint)
        self.canvas.bind('<B1-Motion>',self._paint)
        self.canvas.bind('<Motion>',self._hover)
        self.canvas.bind('<MouseWheel>',self._wheel)
        self._label(parent,'آبی: بازیکن اول  |  نارنجی: بازیکن دوم  |  خانه تیره: مانع',color=MUTED).pack(pady=8)

    def _right_panel(self,parent):
        self._label(parent,'ویژگی‌های نقشه',size=13,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=(16,15))
        fields=[('title','نام نقشه'),('width','تعداد ستون'),('height','تعداد ردیف'),
                ('duration','زمان مسابقه (ثانیه)'),('tile_size','اندازه کاشی'),
                ('player_speed','سرعت بازیکن')]
        self.fields={}
        for key,label in fields:
            holder=tk.Frame(parent,bg=PANEL)
            holder.pack(fill='x',padx=15,pady=4)
            self._label(holder,label,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'))
            field=tk.Entry(holder,bg='#0f1b30',fg=INK,insertbackground=ACCENT,
                           highlightthickness=1,highlightcolor=ACCENT,highlightbackground='#30425c',
                           bd=0,justify=('left' if language() == 'en' else 'right'),font=('Tahoma',11))
            field.pack(fill='x',ipady=6,pady=3)
            self.fields[key]=field
        theme_box=tk.Frame(parent,bg=PANEL)
        theme_box.pack(fill='x',padx=15,pady=(7,2))
        self._label(theme_box,'محیط سه‌بعدی مسابقه',color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'))
        self.theme_combo=ttk.Combobox(theme_box,state='readonly',font=('Segoe UI',11),
                                     values=[THEME_CHOICES[k] for k in THEMES])
        self.theme_combo.pack(fill='x',ipady=3,pady=(4,3))
        self.theme_combo.bind('<<ComboboxSelected>>',self._theme_changed)
        self._sync_theme()
        fx_frame=tk.Frame(parent,bg=PANEL)
        fx_frame.pack(fill='x',padx=15,pady=(10,4))
        self._label(fx_frame,'جلوه‌های محیط و مسابقه',color=MUTED,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),pady=(0,6))
        for caption,variable in [('آب متحرک اطراف میدان',self.water_variable),
                                 ('ذرات رنگ و انفجار',self.particles_variable),
                                 ('بمب رنگی بازیکنان',self.bomb_variable)]:
            label=self._rtl_icon(caption,PANEL,INK,size=15)
            toggle=tk.Checkbutton(fx_frame,image=label,variable=variable,
                bg=PANEL,activebackground=PANEL,selectcolor='#1f5672',
                bd=0,highlightthickness=0,anchor=('w' if language() == 'en' else 'e'))
            toggle.image=label
            toggle.pack(fill='x',anchor=('w' if language() == 'en' else 'e'),pady=2)
        self._button(parent,'قوانین پیروزی و حالت بقا',self.open_match_rules,color='#825536').pack(fill='x',padx=15,pady=5)
        self._button(parent,'تنظیمات قدرت‌ها و توانایی‌ها',self.open_power_settings,color='#60417e').pack(fill='x',padx=15,pady=5)
        self._button(parent,'بمب انفجاری و جان بازیکنان',self.open_grenade_settings,color='#9c4b36').pack(fill='x',padx=15,pady=5)
        self._button(parent,'تنظیم نور، باران و آتش',self.open_scene_settings,color='#8b4d39').pack(fill='x',padx=15,pady=6)
        self._button(parent,'ورود به ویرایشگر سه‌بعدی',self.open_scene3d,color='#4f478f').pack(fill='x',padx=15,pady=6)
        self._button(parent,'لایه‌ها و درخت اشیای سه‌بعدی',self.open_layer_manager,color='#335d78').pack(fill='x',padx=15,pady=5)
        self._button(parent,'زمین‌سازی: کوه، ساحل، جاده و رود',self.open_terrain_editor,color='#32745a').pack(fill='x',padx=15,pady=5)
        self._button(parent,'ویرایشگر متریال و شیدر',self.open_material_editor,color='#635089').pack(fill='x',padx=15,pady=5)
        self._button(parent,'ویرایشگر سیستم ذرات',self.open_particle_editor,color='#266b7b').pack(fill='x',padx=15,pady=5)
        self._button(parent,'ویرایشگر شخصیت و انیمیشن',self.open_character_editor,color='#665b99').pack(fill='x',padx=15,pady=5)
        self._button(parent,'فیزیک سه‌بعدی و اجسام شکستنی',self.open_physics_editor,color='#8b6339').pack(fill='x',padx=15,pady=5)
        self._button(parent,'ویرایشگر بصری منطق بازی',self.open_logic_editor,color='#31766b').pack(fill='x',padx=15,pady=5)
        self._button(parent,'ویرایشگر هوش مصنوعی',self.open_ai_editor,color='#456d98').pack(fill='x',padx=15,pady=5)
        self._button(parent,'نورپردازی و جلوه‌های سینمایی',self.open_cinematic_editor,color='#74619a').pack(fill='x',padx=15,pady=5)
        self._button(parent,'بهینه‌سازی و تحلیل عملکرد',self.open_performance_editor,color='#26767b').pack(fill='x',padx=15,pady=5)
        self._button(parent,'تنظیمات پیشرفته آب و امواج',self.open_water_settings,color='#174f72').pack(fill='x',padx=15,pady=8)
        self._button(parent,'اعمال تنظیمات',self.apply_properties,color='#255c7a').pack(fill='x',padx=15,pady=9)
        tk.Frame(parent,height=2,bg='#314664').pack(fill='x',padx=12,pady=12)
        self._label(parent,'اطلاعات انتخاب',size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=8)
        self.selection_text=tk.StringVar(value='یک خانه را انتخاب کنید')
        self._variable_label(parent,self.selection_text,color=ACCENT,size=10,maxchars=30).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=4)
        self._label(parent,'ویرایش دو‌بعدی و سه‌بعدی هر دو روی یک نقشه ذخیره می‌شوند.\nبرای انتخاب مستقیم اشیا از ویرایشگر 3D استفاده کنید.',
                    color=MUTED,justify=('left' if language() == 'en' else 'right'),wraplength=245).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=12)


    def _root_destroyed(self,event):
        """Cancel timed refresh before Tk destroys its callback command."""
        if event.widget is self.root:
            for name in ('_poll_timer','_pane_timer'):
                timer=getattr(self,name,None)
                if timer is not None:
                    try:self.root.after_cancel(timer)
                    except tk.TclError:pass
                setattr(self,name,None)

    def _poll_3d_edits(self):
        """Reflect 3D edits in 2D editor without overwriting unsaved changes."""
        try:
            path=self.doc.path
            if path and path.is_file():
                stamp=path.stat().st_mtime_ns
                if self._project_mtime is None:self._project_mtime=stamp
                elif stamp != self._project_mtime and not self.doc.dirty:
                    self.doc=LevelDocument.load(path)
                    self._update_properties();self._draw()
                    self.status.set('تغییرات ویرایشگر سه‌بعدی در نقشه بارگذاری شد.')
                    self._project_mtime=stamp
            else:self._project_mtime=None
        except (OSError,ValueError,KeyError):pass
        if self.root.winfo_exists():self._poll_timer=self.root.after(950,self._poll_3d_edits)

    def open_scene3d(self):
        """Open *real* Panda3D perspective authoring viewport, not a static preview."""
        if not self.save():return
        if getattr(sys,'frozen',False):
            args=[sys.executable,'--scene3d','--level',str(self.doc.path)]
        else:
            args=[sys.executable,str(ROOT/'main.py'),'--scene3d','--level',str(self.doc.path)]
        try:
            self._project_mtime=self.doc.path.stat().st_mtime_ns
            self.game_children.start(args,cwd=str(ROOT))
            self.status.set('ویرایش سه‌بعدی: H زمین‌سازی پیرامونی، P طراحی، V انتخاب، T حرکت، Ctrl+S ذخیره.')
        except OSError as exc:
            messagebox.showerror(tr('خطای ویرایشگر سه‌بعدی'),tr(str(exc)),parent=self.root)

    def open_material_editor(self):
        """Open game-specific visual material controls with live swatch preview."""
        from editor.material_window import MaterialWindow
        self._material_window=MaterialWindow(self)

    def open_particle_editor(self):
        """Open validated visual particle controls for this specific game."""
        from editor.particle_window import ParticleWindow
        self._particle_window=ParticleWindow(self)

    def open_logic_editor(self):
        from editor.logic_window import LogicWindow
        self._logic_window=LogicWindow(self)

    def open_performance_editor(self):
        from editor.performance_window import PerformanceWindow
        self._performance_window=PerformanceWindow(self)

    def open_cinematic_editor(self):
        from editor.cinematic_window import CinematicWindow
        self._cinematic_window=CinematicWindow(self)

    def open_ai_editor(self):
        from editor.ai_window import AIWindow
        self._ai_window=AIWindow(self)

    def open_physics_editor(self):
        from editor.physics_window import PhysicsWindow
        PhysicsWindow(self)

    def open_character_editor(self):
        """Edit bundled GLB characters and animation transitions, not the game rules."""
        from editor.character_window import CharacterWindow
        self._character_window=CharacterWindow(self)

    def open_terrain_editor(self):
        """Sculpt the game-specific exterior while preserving playable tiles."""
        from editor.terrain_window import TerrainWindow
        self._terrain_window=TerrainWindow(self)

    def open_layer_manager(self):
        """Full layer name/lock/visibility management for dedicated scene props."""
        win=tk.Toplevel(self.root)
        win.title(tr('لایه‌ها و اشیای سه‌بعدی — Behzad Color Studio'))
        win.configure(bg=BG)
        win.geometry('860x730')
        win.minsize(740,620)
        win.transient(self.root)
        self._label(win,'مدیریت لایه‌ها و درخت اشیای صحنه',size=15,bold=True).pack(padx=12,pady=13)
        self._label(win,'مخفی‌سازی فقط در ویرایشگر است؛ اشیا در خود بازی همیشه دیده می‌شوند.',
                    color=MUTED,size=10).pack(pady=3)
        layers_box=tk.Frame(win,bg=PANEL)
        layers_box.pack(fill='x',padx=16,pady=8)
        objs_box=tk.Frame(win,bg=PANEL)
        objs_box.pack(fill='both',expand=True,padx=16,pady=8)
        selection=tk.StringVar(value='برای تخصیص، یک شیء و سپس دکمهٔ لایهٔ دلخواه را انتخاب کنید.')
        self._variable_label(win,selection,size=10,maxchars=82).pack(pady=5)
        def apply_change(func, *args, **kw):
            try:
                changed=func(*args, **kw)
                if changed:
                    self._draw()
                    self.status.set('تنظیمات اشیا و لایه‌ها تغییر کرد؛ برای ثبت در فایل، ذخیره را بزنید.')
                refresh()
            except (ValueError,OSError) as exc:
                messagebox.showerror(tr('مدیریت لایه‌ها'),tr(str(exc)),parent=win)
        def rename_layer(name):
            new=simpledialog.askstring(tr('تغییر نام لایه'),tr('نام تازهٔ لایه را وارد کنید:'),
                                       initialvalue=name,parent=win)
            if new is not None:
                apply_change(self.doc.set_layer,name,rename=new.strip())
        def create_layer():
            new=simpledialog.askstring(tr('لایه جدید'),tr('نام لایهٔ جدید:'),parent=win)
            if new is not None:apply_change(self.doc.add_layer,new.strip())
        def refresh():
            for item in layers_box.winfo_children():item.destroy()
            for item in objs_box.winfo_children():item.destroy()
            header=tk.Frame(layers_box,bg=PANEL)
            header.pack(fill='x',padx=8,pady=(8,2))
            self._label(header,'لایه‌ها',color=ACCENT,size=12,bold=True).pack(side='right',padx=8)
            self._button(header,'افزودن لایه',create_layer,color='#217661').pack(side='left',padx=4)
            for layer in parse_layers(self.doc.data.get('scene_layers')):
                line=tk.Frame(layers_box,bg=PANEL)
                line.pack(fill='x',padx=10,pady=3)
                self._label(line,layer.name,color=INK,size=11,bold=True).pack(side='right',padx=7)
                for name,fn in [
                    ('تخصیص شیء',lambda n=layer.name:choose_object_layer(n)),
                    ('پنهان‌کردن' if layer.visible else 'نمایش',
                     lambda n=layer.name,v=layer.visible:apply_change(self.doc.set_layer,n,visible=not v)),
                    ('بازکردن قفل' if layer.locked else 'قفل',
                     lambda n=layer.name,v=layer.locked:apply_change(self.doc.set_layer,n,locked=not v)),
                    ('تغییر نام',lambda n=layer.name:rename_layer(n)),
                    ('حذف لایه',lambda n=layer.name:apply_change(self.doc.remove_layer,n))]:
                    self._button(line,name,fn,color=PANEL2).pack(side='left',padx=3)
            self._label(objs_box,'اشیای قرارگرفته در نقشه',color=ACCENT,size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=9,pady=9)
            tree=tk.Listbox(objs_box,bg='#0e1c31',fg=INK,
                            selectbackground='#236c91',selectforeground='white',
                            font=('Consolas',11),height=6,bd=0,highlightthickness=0)
            tree.pack(fill='both',expand=True,padx=12,pady=(0,12))
            for item in sorted(self.doc.data.get('objects',[]),key=lambda o:(o['y'],o['x'])):
                tree.insert('end',f"{item['kind']:10s}   X={item['x']+1:02d}  Y={item['y']+1:02d}    [{item.get('layer',DEFAULT_LAYER)}]")
            nonlocal_tree[0]=tree
            inspector=tk.Frame(objs_box,bg=PANEL)
            inspector.pack(fill='x',padx=10,pady=7)
            self._label(inspector,'تبدیل دقیق شیء انتخابی',color=ACCENT,size=11,bold=True).pack(side='right',padx=6)
            value_vars={name:tk.StringVar(value=str(default)) for name,default in
                        (('X',0),('Y',0),('Z',0),('Yaw',0),('Scale',1))}
            for field in ('Scale','Yaw','Z','Y','X'):
                entry=tk.Frame(inspector,bg=PANEL)
                entry.pack(side='left',padx=3)
                tk.Label(entry,text=field,bg=PANEL,fg=MUTED,font=('Segoe UI',9)).pack()
                tk.Entry(entry,textvariable=value_vars[field],bg=BG,fg=INK,
                         insertbackground=ACCENT,justify='center',width=7,
                         font=('Segoe UI',10)).pack(ipady=3)
            def show_selected(event=None):
                indices=tree.curselection()
                if not indices:return
                obj=sorted(self.doc.data.get('objects',[]),key=lambda o:(o['y'],o['x']))[indices[0]]
                from game.core.decor import DecorTransform
                pose=DecorTransform.from_object(obj,tile_size=self.doc.data['tile_size'],
                    layer_names=tuple(l.name for l in parse_layers(self.doc.data.get('scene_layers'))))
                for name,value in zip(('X','Y','Z','Yaw','Scale'),(*pose.offset,pose.yaw,pose.scale)):
                    value_vars[name].set(f'{value:g}')
                selection.set(f"{obj['kind']} — ({obj['x']+1}, {obj['y']+1}) — {pose.layer}")
            tree.bind('<<ListboxSelect>>',show_selected)
            def save_transform():
                indices=tree.curselection()
                if not indices:
                    selection.set('ابتدا یک شیء را انتخاب کنید.')
                    return
                obj=sorted(self.doc.data.get('objects',[]),key=lambda o:(o['y'],o['x']))[indices[0]]
                try:
                    values={k:float(v.get()) for k,v in value_vars.items()}
                except ValueError:
                    messagebox.showerror(tr('مقدار نامعتبر'),tr('همهٔ مقادیر باید عددی باشند.'),parent=win)
                    return
                apply_change(self.doc.set_decoration,obj['x'],obj['y'],
                    offset=(values['X'],values['Y'],values['Z']),
                    yaw=values['Yaw'],scale=values['Scale'])
            self._button(objs_box,'اعمال موقعیت، چرخش و مقیاس',save_transform,
                         color='#236c82').pack(pady=(2,7))
        nonlocal_tree=[None]
        # Keep list selection responsive even after the widget is rebuilt.
        # choose_object_layer resolves the latest list rather than a stale Listbox.
        def choose_object_layer(name):
            tree=nonlocal_tree[0]
            index=tree.curselection()
            if not index:
                selection.set('ابتدا یک شیء را از فهرست پایین انتخاب کنید.')
                return
            obj=sorted(self.doc.data.get('objects',[]),key=lambda o:(o['y'],o['x']))[index[0]]
            apply_change(self.doc.set_decoration,obj['x'],obj['y'],layer=name)
        refresh()

    def open_match_rules(self):
        """Rule selection and survival tuning, persisted with the level and Undo/Redo."""
        win=tk.Toplevel(self.root)
        win.title(tr('قوانین پیروزی و بقا | Behzad Color Studio'))
        win.geometry('610x545');win.minsize(530,490);win.configure(bg=BG)
        win.transient(self.root)
        self._label(win,'قوانین پایان مسابقه و موج‌های طوفان رنگی',size=14,bold=True).pack(pady=15)
        current=MatchRules.from_dict(self.doc.data.get('match_rules')).to_dict()
        box=tk.Frame(win,bg=PANEL);box.pack(fill='both',expand=True,padx=18,pady=5)
        self._label(box,'حالت مسابقه',color=INK).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=(12,3))
        selection=ttk.Combobox(box,state='readonly',values=list(VICTORY_MODES),font=('Segoe UI',12))
        selection.set(current['victory_mode'])
        selection.pack(fill='x',padx=15,pady=4)
        rows=(('territory_percent','درصد لازم برای پیروزی (۳۵ تا ۹۵)',35,95,1),
              ('score_target','امتیاز لازم برای پیروزی',3,3200,1),
              ('survival_wave_period','فاصلهٔ موج‌های طوفان (ثانیه)',3,45,.5),
              ('survival_intensity','تعداد خطر اولیه در هر موج',1,7,1),
              ('survival_seed','بذر الگوی تصادفی ثابت',0,2147483647,1))
        variables={}
        for key,label,minimum,maximum,step in rows:
            line=tk.Frame(box,bg=PANEL);line.pack(fill='x',padx=15,pady=9)
            self._label(line,label,color=INK,size=10).pack(side='right',padx=8)
            value=tk.StringVar(value=str(current[key]));variables[key]=value
            tk.Spinbox(line,from_=minimum,to=maximum,increment=step,textvariable=value,
                       width=16,justify=('left' if language() == 'en' else 'right'),bg=BG,fg=INK,insertbackground=ACCENT,
                       relief='flat',font=('Segoe UI',11)).pack(side='left',ipady=4)
        self._label(box,'بقا: خانه‌های هشدار پس از ۰٫۸ ثانیه طوفانی و بی‌طرف می‌شوند.\n'
                       'حریف هم می‌تواند از این خطرها آسیب ببیند.',color=MUTED,size=10).pack(pady=10)
        def apply():
            try:
                values={'victory_mode':selection.get(),
                        'territory_percent':int(variables['territory_percent'].get()),
                        'score_target':int(variables['score_target'].get()),
                        'survival_wave_period':float(variables['survival_wave_period'].get()),
                        'survival_intensity':int(variables['survival_intensity'].get()),
                        'survival_seed':int(variables['survival_seed'].get())}
                rules=MatchRules.from_dict(values)
                self.doc.update_properties(match_rules=rules.to_dict())
                self._draw();self.status.set('قوانین مسابقه و بقا ذخیره شد؛ برای تست F5 بزنید.')
                win.destroy()
            except (ValueError,TypeError) as exc:
                messagebox.showerror(tr('خطای قوانین مسابقه'),tr(str(exc)),parent=win)
        buttons=tk.Frame(win,bg=BG);buttons.pack(fill='x',padx=22,pady=12)
        self._button(buttons,'ذخیرهٔ قوانین',apply,color='#247c67').pack(side='right',padx=8)
        self._button(buttons,'انصراف',win.destroy).pack(side='right',padx=8)

    def open_scene_settings(self):
        """Map-specific, validated light/fog/rain/fire material controls."""
        win=tk.Toplevel(self.root)
        win.title(tr('نورپردازی، باران و آتش | Behzad Color Studio'))
        win.geometry('710x710');win.minsize(550,500);win.configure(bg=BG)
        win.transient(self.root)
        self._label(win,'تنظیمات اختصاصی محیط، متریال و سامانه ذرات',size=14,bold=True).pack(pady=12)
        head=tk.Frame(win,bg=PANEL);head.pack(fill='x',padx=14,pady=4)
        preset=ttk.Combobox(head,values=list(PRESETS),state='readonly',width=22)
        preset.set('Daylight');preset.pack(side='left',padx=12,pady=8)
        container=tk.Frame(win,bg=PANEL);container.pack(fill='both',expand=True,padx=14,pady=5)
        canvas=tk.Canvas(container,bg=PANEL,highlightthickness=0)
        scroll=ttk.Scrollbar(container,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        inner=tk.Frame(canvas,bg=PANEL)
        window=canvas.create_window((0,0),window=inner,anchor='nw')
        inner.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        labels={'sun_intensity':'شدت نور خورشید','ambient_intensity':'نور محیط',
                'fill_intensity':'نور مکمل','light_warmth':'گرمی رنگ نور',
                'fog_density':'تراکم مه','metal_shine':'براقیت متریال',
                'rain_intensity':'شدت بارش','rain_wind':'باد افقی باران',
                'rain_speed':'سرعت قطرات','rain_radius':'وسعت بارش',
                'fire_intensity':'شدت شعله','explosion_scale':'مقیاس انفجار',
                'smoke_intensity':'تراکم دود','spark_intensity':'تعداد جرقه'}
        initial=SceneSettings.from_dict(self.doc.data.get('scene_settings')).to_dict()
        vars={}
        for key,(lower,upper) in SCENE_LIMITS.items():
            row=tk.Frame(inner,bg=PANEL);row.pack(fill='x',padx=15,pady=5)
            self._label(row,f'{labels[key]}  ({lower:g} .. {upper:g})',color=INK).pack(side='right',padx=6)
            var=tk.StringVar(value=str(initial[key]));vars[key]=var
            field=tk.Spinbox(row,from_=lower,to=upper,textvariable=var,justify=('left' if language() == 'en' else 'right'),
                increment=.001 if upper<=.1 else .05 if upper<=4 else .5,
                bg='#0e1c31',fg=INK,insertbackground=ACCENT,relief='flat',width=13,
                font=('Segoe UI',11))
            field.pack(side='left',padx=7,ipady=3)
        flags={}
        texts={'rain_enabled':'باران تصادفی فعال','fire_enabled':'شعله و انفجار فعال',
               'impact_fx_enabled':'پاشش قطرات هنگام برخورد','lightning_enabled':'رعد و برق (نمایشی)'}
        for key in BOOL_KEYS:
            var=tk.BooleanVar(value=initial[key]);flags[key]=var
            image=self._rtl_icon(texts[key],PANEL,INK,size=15)
            ck=tk.Checkbutton(inner,image=image,variable=var,bg=PANEL,
               activebackground=PANEL,selectcolor='#234563',bd=0,anchor=('w' if language() == 'en' else 'e'))
            ck.image=image;ck.pack(fill='x',anchor=('w' if language() == 'en' else 'e'),padx=20,pady=4)
        seed_line=tk.Frame(inner,bg=PANEL);seed_line.pack(fill='x',padx=18,pady=9)
        self._label(seed_line,'بذر تصادفی باران',color=INK).pack(side='right')
        seed=tk.StringVar(value=str(initial['rain_seed']))
        tk.Entry(seed_line,textvariable=seed,bg=BG,fg=INK,insertbackground=ACCENT,width=13).pack(side='left')
        def use_preset():
            for key,value in PRESETS[preset.get()].items():
                if key in vars:vars[key].set(str(value))
                else:flags[key].set(bool(value))
        self._button(head,'اعمال حالت آماده',use_preset,color='#245b7b').pack(side='left',padx=8)
        def apply():
            try:
                values={key:float(var.get()) for key,var in vars.items()}
                values.update({key:bool(var.get()) for key,var in flags.items()})
                values['rain_seed']=int(seed.get())
                settings=SceneSettings.from_dict(values)
                self.doc.update_properties(scene_settings=settings.to_dict())
                self._draw();self.status.set('نور و باران و آتش ذخیره شدند؛ F7 ویرایش سه‌بعدی.')
                win.destroy()
            except (ValueError,TypeError) as exc:
                messagebox.showerror(tr('تنظیمات نور و هوا'),tr(str(exc)),parent=win)
        foot=tk.Frame(win,bg=BG);foot.pack(fill='x',padx=15,pady=9)
        self._button(foot,'ثبت تنظیمات',apply,color='#247c67').pack(side='right',padx=8)
        self._button(foot,'انصراف',win.destroy).pack(side='right',padx=8)

    def open_water_settings(self):
        """Specialized high-detail ocean settings; all saved into level JSON."""
        window=tk.Toplevel(self.root)
        window.title(tr('تنظیمات پیشرفته اقیانوس | Behzad Color Studio'))
        window.geometry('680x690')
        window.minsize(540,520)
        window.configure(bg=BG)
        window.transient(self.root)
        current=WaterSettings.from_dict(self.doc.data.get('water_settings')).to_dict()
        tk.Label(window,text='OCEAN WATER DESIGN',bg=BG,fg=ACCENT,
                 font=('Segoe UI',17,'bold')).pack(fill='x',pady=14)
        self._label(window,'کنترل دقیق نور، موج، کف، عمق و عملکرد آب',size=12,bold=True).pack(pady=(0,10))
        head=tk.Frame(window,bg=PANEL)
        head.pack(fill='x',padx=15,pady=4)
        self._label(head,'حالت آماده آب',size=10).pack(side='right',padx=9)
        presets={
            'Natural Ocean':dict(palette='ocean',amplitude=.36,wavelength=9.5,roughness=.29,reflectivity=.64),
            'Calm Lagoon':dict(palette='tropical',amplitude=.12,wavelength=12.,roughness=.18,reflectivity=.82),
            'Storm Waves':dict(palette='ocean',amplitude=.94,wavelength=6.,choppiness=.90,wave_speed=2.6,foam=1.8),
            'Neon Sea':dict(palette='neon',amplitude=.30,reflectivity=.85,sparkle=1.5),
            'Icy Sea':dict(palette='arctic',amplitude=.26,reflectivity=.75,roughness=.24),
        }
        names=list(presets)
        preset=ttk.Combobox(head,state='readonly',values=names,width=23)
        preset.current(0);preset.pack(side='left',padx=8,pady=8)
        pane=tk.Frame(window,bg=PANEL);pane.pack(fill='both',expand=True,padx=15,pady=7)
        canvas=tk.Canvas(pane,bg=PANEL,highlightthickness=0)
        scrollbar=ttk.Scrollbar(pane,command=canvas.yview)
        scrollbar.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        canvas.configure(yscrollcommand=scrollbar.set)
        inner=tk.Frame(canvas,bg=PANEL)
        anchor=canvas.create_window((0,0),window=inner,anchor='nw')
        inner.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(anchor,width=e.width))
        vars={}
        for key,(description,minimum,maximum,default) in CONTROLS.items():
            row=tk.Frame(inner,bg=PANEL)
            row.pack(fill='x',padx=16,pady=4)
            self._label(row,f'{description}  ({minimum:g} .. {maximum:g})',color=INK).pack(side='right',padx=8)
            var=tk.StringVar(value=str(current[key]))
            field=tk.Spinbox(row,from_=minimum,to=maximum,
                increment=.05 if maximum<=5 else .5,
                textvariable=var,bg='#0e1c31',fg='#e9f7ff',insertbackground=ACCENT,
                buttonbackground='#29456a',relief='flat',width=13,
                justify=('left' if language() == 'en' else 'right'),font=('Segoe UI',11))
            field.pack(side='left',padx=8,ipady=3)
            vars[key]=var
        palette_line=tk.Frame(inner,bg=PANEL)
        palette_line.pack(fill='x',padx=16,pady=7)
        self._label(palette_line,'رنگ‌بندی آب',color=INK).pack(side='right',padx=8)
        palette=ttk.Combobox(palette_line,state='readonly',values=list(PALETTES),width=18)
        palette.set(current['palette']);palette.pack(side='left',padx=8)
        shader_var=tk.BooleanVar(value=current['shader'])
        line=tk.Frame(inner,bg=PANEL);line.pack(fill='x',padx=16,pady=6)
        tk.Checkbutton(line,variable=shader_var,text='GPU SHADER (GLSL 3.3)',
                       bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,
                       activeforeground=INK).pack(side='left')
        def apply_preset(*_):
            for key,value in presets[preset.get()].items():
                if key=='palette':palette.set(value)
                else:vars[key].set(str(value))
        self._button(head,'بارگذاری نمونه',apply_preset,color='#286785').pack(side='left',padx=8)
        def save_changes():
            try:
                values={key:float(var.get()) for key,var in vars.items()}
                values['palette']=palette.get();values['shader']=bool(shader_var.get())
                parsed=WaterSettings.from_dict(values)
                self.doc.update_properties(water_settings=parsed.to_dict())
                self.status.set('تنظیمات پیشرفته آب ذخیره شد؛ برای دیدن آن F6 را بزنید.')
                self._draw()
                window.destroy()
            except (ValueError,TypeError) as exc:
                messagebox.showerror(tr('تنظیمات آب'),tr(str(exc)),parent=window)
        foot=tk.Frame(window,bg=BG)
        foot.pack(fill='x',padx=15,pady=12)
        self._button(foot,'اعمال تغییرات آب',save_changes,color='#247c67').pack(side='right',padx=7)
        self._button(foot,'انصراف',window.destroy).pack(side='right',padx=7)
        self._label(foot,'برای مشاهده در بازی، نقشه را ذخیره کنید.',color=MUTED).pack(side='left')

    def open_grenade_settings(self):
        """Map-specific damage, blast radius and fuse controls; validated on save."""
        window=tk.Toplevel(self.root)
        window.title(tr('بهزاد — تنظیمات بمب انفجاری'))
        window.configure(bg=PANEL)
        window.geometry('530x700')
        window.transient(self.root)
        window.grab_set()
        self._label(window,'بمب انفجاری، جان و محدوده آسیب',size=16,bold=True).pack(padx=14,pady=16)
        current=GrenadeSettings.from_dict(self.doc.data.get('grenade')).to_dict()
        enabled=tk.BooleanVar(value=current['enabled'])
        friendly=tk.BooleanVar(value=current['friendly_fire'])
        for label,var in (('فعال بودن بمب انفجاری',enabled),
                          ('آسیب دیدن پرتاب‌کننده از بمب خودش',friendly)):
            img=self._rtl_icon(label,PANEL,INK,size=15)
            checkbox=tk.Checkbutton(window,image=img,variable=var,bg=PANEL,
                selectcolor='#235072',activebackground=PANEL,anchor=('w' if language() == 'en' else 'e'),bd=0)
            checkbox.image=img
            checkbox.pack(fill='x',padx=18,pady=4)
        fields={}
        labels={'max_health':'جان اولیه هر بازیکن','fuse':'تأخیر انفجار (ثانیه)',
                'radius_tiles':'شعاع آسیب (برحسب خانه)',
                'damage':'بیشترین آسیب در مرکز انفجار',
                'cooldown':'زمان شارژ مجدد بمب (ثانیه)',
                'throw_tiles':'فاصله پرتاب (برحسب خانه)'}
        for key,label in labels.items():
            area=tk.Frame(window,bg=PANEL)
            area.pack(fill='x',padx=24,pady=5)
            self._label(area,label,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'))
            entry=tk.Entry(area,bg='#0f1b30',fg=INK,insertbackground=ACCENT,
                    justify=('left' if language() == 'en' else 'right'),font=('Segoe UI',11))
            entry.insert(0,str(current[key]));entry.pack(fill='x',ipady=5)
            fields[key]=entry
        self._label(window,'توجه: بمب پس از پرتاب روی میدان می‌ماند و پس از زمان تعیین‌شده منفجر می‌شود.',
            color=MUTED,size=10,wraplength=465).pack(padx=16,pady=12)
        def save():
            try:
                values={'enabled':bool(enabled.get()),'friendly_fire':bool(friendly.get())}
                for key,entry in fields.items():
                    values[key]=int(entry.get()) if key in ('max_health','damage') else float(entry.get())
                cfg=GrenadeSettings.from_dict(values)
                self.doc.update_properties(grenade=cfg.to_dict())
                self.status.set('تنظیمات بمب و جان بازیکنان ثبت شد؛ نقشه را ذخیره کنید.')
                window.destroy()
            except (ValueError,TypeError) as exc:
                messagebox.showerror(tr('تنظیمات بمب'),tr(str(exc)),parent=window)
        self._button(window,'ثبت تنظیمات بمب',save,color='#247c67').pack(fill='x',padx=22,pady=9)
        self._button(window,'انصراف',window.destroy).pack(fill='x',padx=22,pady=3)

    def open_power_settings(self):
        """Map-specific ability flags and bounded durations; validation in PowerSettings."""
        window=tk.Toplevel(self.root)
        window.title(tr('Behzad Color Studio — تنظیمات قدرت‌ها'))
        window.configure(bg=PANEL)
        window.geometry('590x700')
        window.transient(self.root)
        window.grab_set()
        header=tk.Frame(window,bg='#0b1428')
        header.pack(fill='x')
        self._label(header,'تنظیمات اختصاصی قدرت‌های ویژه',size=15,bold=True).pack(padx=15,pady=18)
        canvas=tk.Canvas(window,bg=PANEL,highlightthickness=0)
        scroll=ttk.Scrollbar(window,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');canvas.pack(fill='both',expand=True)
        inner=tk.Frame(canvas,bg=PANEL)
        frame=canvas.create_window((0,0),window=inner,anchor='nw')
        inner.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(frame,width=e.width))
        current=PowerSettings.from_dict(self.doc.data.get('powers')).to_dict()
        check={}
        titles={'spray':'رنگ‌پاش مستقیم','shield':'سپر محافظ قلمرو',
                'speed':'افزایش سرعت','trap':'تله رنگی','chain':'انفجار زنجیره‌ای',
                'tornado':'گردباد رنگی','orbital_laser':'لیزر ماهواره‌ای',
                'dome':'گنبد محافظ','reclaim_wave':'موج بازپس‌گیری',
                'color_virus':'ویروس رنگی','freeze_opponent':'انجماد حریف',
                'emp_storm':'طوفان الکترومغناطیسی','teleport_portal':'دروازهٔ انتقال',
                'meteor_shower':'شهاب‌باران رنگی','paint_drones':'پهپادهای رنگ‌پاش',
                'hologram_decoys':'بدل‌های هولوگرامی','giant_robot':'ربات غول‌پیکر',
                'double_score':'امتیاز دوبرابر خانه‌های ویژه'}
        for key,label in titles.items():
            v=tk.BooleanVar(value=current[key]);check[key]=v
            img=self._rtl_icon(label,PANEL,INK,size=16)
            c=tk.Checkbutton(inner,image=img,variable=v,bg=PANEL,selectcolor='#235072',
                             activebackground=PANEL,anchor=('w' if language() == 'en' else 'e'),bd=0)
            c.image=img;c.pack(fill='x',padx=18,pady=5)
        labels={'spray_range':'برد رنگ‌پاش (خانه)', 'shield_duration':'دوام سپر (ثانیه)',
                'speed_duration':'دوام سرعت (ثانیه)','speed_multiplier':'ضریب سرعت',
                'trap_duration':'دوام تله (ثانیه)',
                'trap_slow_duration':'مدت کندشدن در تله (ثانیه)',
                'chain_radius':'شعاع زنجیره‌ای (خانه)'}
        fields={}
        for key,label in labels.items():
            holder=tk.Frame(inner,bg=PANEL)
            holder.pack(fill='x',padx=22,pady=5)
            self._label(holder,label,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'))
            entry=tk.Entry(holder,bg='#0f1b30',fg=INK,insertbackground=ACCENT,
                           justify=('left' if language() == 'en' else 'right'),font=('Segoe UI',11))
            entry.pack(fill='x',ipady=5)
            entry.insert(0,str(current[key]));fields[key]=entry
        footer=tk.Frame(window,bg='#0b1428');footer.pack(fill='x')
        def apply():
            try:
                data={key:bool(v.get()) for key,v in check.items()}
                for key,entry in fields.items():
                    data[key]=int(entry.get()) if key in ('spray_range','chain_radius') else float(entry.get())
                configured=PowerSettings.from_dict(data)
                if self.doc.update_properties(powers=configured.to_dict()):
                    self.status.set('تنظیمات قدرت‌ها ذخیره شد؛ نقشه را ذخیره کنید.')
                window.destroy()
            except (ValueError,TypeError) as exc:
                messagebox.showerror(tr('تنظیمات قدرت‌ها'),tr(str(exc)),parent=window)
        self._button(footer,'اعمال تنظیمات قدرت‌ها',apply,color='#247c67').pack(side='right',padx=9,pady=10)
        self._button(footer,'انصراف',window.destroy).pack(side='right',padx=9,pady=10)

    def _sync_theme(self):
        key=self.doc.data.get('theme','sky_island')
        self.theme_selection.set(key)
        self.theme_combo.current(list(THEMES).index(key))
        self.water_variable.set(bool(self.doc.data.get('water_enabled',True)))
        self.particles_variable.set(bool(self.doc.data.get('particles_enabled',True)))
        self.bomb_variable.set(bool(self.doc.data.get('color_bomb_enabled',True)))

    def _theme_changed(self,event=None):
        if self.theme_combo.current()<0:return
        key=list(THEMES)[self.theme_combo.current()]
        try:
            if self.doc.update_properties(theme=key):
                self._draw()
                self.status.set('محیط سه‌بعدی تغییر کرد؛ برای پیش‌نمایش نقشه را ذخیره کنید.')
        except ValueError as exc:
            messagebox.showerror(tr('تنظیمات محیط'),tr(str(exc)),parent=self.root)

    def _select_tool(self,tool):
        self.tool.set(tool)
        for key,button in self.tool_buttons.items():
            shade='#174c70' if key==tool else PANEL2
            image=self._rtl_icon(LABELS[key],shade,INK,size=15,bold=True)
            button.configure(bg=shade,image=image)
            button.image=image
        self.status.set('ابزار انتخابی: '+LABELS[tool])

    def _draw(self):
        self.canvas.delete('all')
        doc=self.doc.data
        w,h=int(doc['width']),int(doc['height'])
        s=self.cell_px
        pad=30
        blocked={tuple(p) for p in doc['blocked']}
        bonus={tuple(p) for p in doc.get('bonus_cells',[])}
        interactives={(p['x'],p['y']):p['kind'] for p in doc.get('interactive_cells',[])}
        objects={(o['x'],o['y']):o['kind'] for o in doc.get('objects',[])}
        spawn_blue=tuple(doc['spawns'][0]);spawn_orange=tuple(doc['spawns'][1])
        for y in range(h):
            for x in range(w):
                x0=pad+x*s;y0=pad+y*s
                key=(x,y)
                is_neon=doc.get('theme')=='neon_city'
                col=('#423154' if (x+y)%2==0 else '#392b4d') if is_neon else ('#334666' if (x+y)%2==0 else '#30415f')
                if key in blocked:col='#101b2b'
                self.canvas.create_rectangle(x0,y0,x0+s-2,y0+s-2,fill=col,outline='#506c92',width=1)
                if key in blocked:
                    self.canvas.create_rectangle(x0+6,y0+6,x0+s-8,y0+s-8,fill='#162339',outline='#b77b48',width=2)
                    self.canvas.create_text(x0+s/2,y0+s/2,text='×',fill=ORANGE,font=('Segoe UI',int(s*.42),'bold'))
                if key in bonus:
                    self.canvas.create_text(x0+s/2,y0+s/2,text='×2',fill='#ffe169',font=('Segoe UI',max(10,int(s*.35)),'bold'))
                if key in interactives:
                    power=interactives[key]
                    color=COLORS[power]
                    self.canvas.create_oval(x0+5,y0+5,x0+s-7,y0+s-7,
                        outline=color,width=max(2,int(s*.07)))
                    self.canvas.create_text(x0+s/2,y0+s/2,
                        text='»' if power=='speed_pad' else '✦',fill=color,
                        font=('Segoe UI',max(11,int(s*.48)),'bold'))
                if key in objects:
                    glyph={'crystal':'◆','column':'▥','crate':'▣'}[objects[key]]
                    self.canvas.create_text(x0+s/2,y0+s/2,text=glyph,fill=COLORS[objects[key]],font=('Segoe UI',int(s*.52),'bold'))
                if key==spawn_blue or key==spawn_orange:
                    team='1' if key==spawn_blue else '2'
                    fill=COLORS['spawn_blue' if key==spawn_blue else 'spawn_orange']
                    self.canvas.create_oval(x0+4,y0+4,x0+s-6,y0+s-6,fill=fill,outline='white',width=2)
                    self.canvas.create_text(x0+s/2,y0+s/2,text=team,fill='#0a1525',font=('Segoe UI',int(s*.38),'bold'))
        for x in range(w):
            self.canvas.create_text(pad+x*s+s/2,16,text=str(x),fill=MUTED,font=('Segoe UI',9))
        for y in range(h):
            self.canvas.create_text(13,pad+y*s+s/2,text=str(y),fill=MUTED,font=('Segoe UI',9))
        if doc.get('water_enabled',True):
            self.canvas.create_rectangle(pad-6,pad-6,pad+w*s-2,pad+h*s-2,
                    outline='#17cfff',width=3)
            for i in range(7):
                px=pad+(i+.5)*w*s/7
                self.canvas.create_arc(px-19,pad+h*s+5,px+19,pad+h*s+16,
                    start=0,extent=180,outline='#10a9d4',width=2,style='arc')
        self.canvas.configure(scrollregion=(0,0,pad*2+w*s,pad*2+h*s+22))
        self._update_title()

    def _cell_from_event(self,event):
        x=int((self.canvas.canvasx(event.x)-30)//self.cell_px)
        y=int((self.canvas.canvasy(event.y)-30)//self.cell_px)
        if 0<=x<self.doc.data['width'] and 0<=y<self.doc.data['height']:
            return x,y
        return None

    def _paint(self,event):
        cell=self._cell_from_event(event)
        if cell is None:return
        try:
            changed=self.doc.paint(*cell,self.tool.get())
            if changed:self._draw()
            self.selection_text.set(f'ستون {cell[0]}  |  ردیف {cell[1]}\n{LABELS[self.tool.get()]}')
            self.status.set('تغییر اعمال شد؛ برای نگه‌داری پروژه ذخیره کنید.' if changed else 'بدون تغییر')
        except ValueError as exc:
            self.status.set(str(exc))

    def _hover(self,event):
        cell=self._cell_from_event(event)
        if cell is not None and cell != self.current_cell:
            self.current_cell=cell
            self.selection_text.set(f'ستون {cell[0]}  |  ردیف {cell[1]}')

    def _wheel(self,event):
        self._zoom(1.12 if event.delta>0 else 1/1.12)

    def _zoom(self,scale):
        self.cell_px=max(22,min(78,int(self.cell_px*scale)))
        self._draw()

    def _update_properties(self):
        self._sync_theme()
        for key,entry in self.fields.items():
            entry.delete(0,tk.END)
            entry.insert(0,str(self.doc.data.get(key,'')))

    def apply_properties(self):
        try:
            changes={'title':self.fields['title'].get().strip(),
                     'width':int(self.fields['width'].get()),
                     'height':int(self.fields['height'].get()),
                     'duration':float(self.fields['duration'].get()),
                     'tile_size':float(self.fields['tile_size'].get()),
                     'player_speed':float(self.fields['player_speed'].get()),
                     'water_enabled':bool(self.water_variable.get()),
                     'particles_enabled':bool(self.particles_variable.get()),
                     'color_bomb_enabled':bool(self.bomb_variable.get())}
            self.doc.update_properties(**changes)
            self._draw()
            self.status.set('تنظیمات نقشه اعمال شد.')
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('خطای تنظیمات'),tr(str(exc)),parent=self.root)

    def _update_title(self):
        flag=' *' if self.doc.dirty else ''
        self.root.title(tr(f'Behzad Color Studio 0.17.11.2 | {self.doc.data.get("title","")}{flag}'))

    def _confirm_discard(self):
        if not self.doc.dirty:return True
        decision=messagebox.askyesnocancel(tr('تغییرات ذخیره‌نشده'),tr('تغییرات ذخیره نشده‌اند. آیا ذخیره شوند؟'),parent=self.root)
        if decision is None:return False
        if decision:return bool(self.save())
        return True

    def new_level(self):
        if not self._confirm_discard():return
        title=simpledialog.askstring(tr('پروژهٔ جدید'),tr('نام پروژه را وارد کنید:'),parent=self.root,initialvalue='نقشه جدید')
        if title is None:return
        try:
            self.doc=LevelDocument.blank(title=title.strip() or 'نقشه جدید')
            self.doc.dirty=True
            self._update_properties();self._draw()
            self.status.set('نقشه جدید ساخته شد. برای آزمایش، ابتدا ذخیره کنید.')
        except ValueError as exc:messagebox.showerror(tr('خطا'),tr(str(exc)),parent=self.root)

    def open_level(self,path=None):
        if not self._confirm_discard():return
        if path is None:
            path=filedialog.askopenfilename(parent=self.root,title=tr('باز کردن نقشه'),
                   initialdir=str(PROJECTS),filetypes=[('JSON maps','*.json')])
        if not path:return
        try:
            doc=LevelDocument.load(path)
            if Path(path).resolve().parent==LEVELS.resolve():
                doc.path=None  # Open demo as template; Save As to a writable project.
            self.doc=doc
            self._update_properties();self._draw()
            self.status.set('نقشه باز شد: '+str(path))
        except (ValueError,KeyError,OSError,json.JSONDecodeError) as exc:
            messagebox.showerror(tr('خطای بازکردن نقشه'),tr(str(exc)),parent=self.root)

    def save(self):
        if self.doc.path is None:return self.save_as()
        try:
            path=self.doc.save()
            self._project_mtime=path.stat().st_mtime_ns
            self._refresh_project_list();self._update_title()
            self.status.set('نقشه ذخیره شد: '+str(path))
            return True
        except (OSError,ValueError) as exc:
            messagebox.showerror(tr('خطای ذخیره'),tr(str(exc)),parent=self.root)
            return False

    def save_as(self):
        PROJECTS.mkdir(parents=True,exist_ok=True)
        suggested=safe_project_name(str(self.doc.data.get('id','custom_level')))+'.json'
        path=filedialog.asksaveasfilename(parent=self.root,title=tr('ذخیره نقشه'),
                initialdir=str(PROJECTS),initialfile=suggested,defaultextension='.json',
                filetypes=[('JSON maps','*.json')])
        if not path:return False
        try:
            saved=self.doc.save(path)
            self._project_mtime=saved.stat().st_mtime_ns
            self._refresh_project_list();self._update_title()
            self.status.set('نقشه ذخیره شد: '+str(path))
            return True
        except (OSError,ValueError) as exc:
            messagebox.showerror(tr('خطای ذخیره'),tr(str(exc)),parent=self.root)
            return False

    def _undo(self):
        if self.doc.undo():self._update_properties();self._draw()
    def _redo(self):
        if self.doc.redo():self._update_properties();self._draw()

    def _refresh_project_list(self):
        PROJECTS.mkdir(parents=True,exist_ok=True)
        self.project_paths=sorted(PROJECTS.glob('*.json'))+sorted(LEVELS.glob('*.json'))
        self.project_list.delete(0,tk.END)
        for p in self.project_paths:self.project_list.insert(tk.END,p.stem)

    def _open_selected(self,event=None):
        cur=self.project_list.curselection()
        if cur:self.open_level(self.project_paths[cur[0]])

    def _run(self,mode):
        if not self.save():return
        if getattr(sys,'frozen',False):
            args=[sys.executable,'--game','--level',str(self.doc.path)]
        else:
            args=[sys.executable,str(ROOT/'main.py'),'--game','--level',str(self.doc.path)]
        if mode=='preview':args.append('--preview')
        try:
            self.game_children.start(args,cwd=str(ROOT))
            self.status.set('پنجرهٔ '+('پیش‌نمایش سه‌بعدی' if mode=='preview' else 'آزمایش بازی')+' باز شد.')
        except OSError as exc:
            messagebox.showerror(tr('خطای اجرا'),tr(str(exc)),parent=self.root)

    def export_windows_game(self):
        from editor.export_window import GameExportWindow
        GameExportWindow(self)

    def preview(self):self._run('preview')
    def play(self):self._run('play')

    def _close_games(self):
        # Exiting Studio also closes every Play and Preview it started.
        # Avoid orphaned streaming audio after the parent window disappears.
        self.game_children.close_all()

    def change_language(self,value):
        if value==language():return
        if not messagebox.askyesno(tr('تغییر زبان'),
                tr('ویرایشگر با زبان جدید باز می‌شود. نقشه و تاریخچه ویرایش حفظ می‌شوند؛ پیش‌نمایش‌های باز بسته خواهند شد. ادامه می‌دهید؟'),
                parent=self.root):
            return
        try:
            remember_language(value)
        except OSError:
            messagebox.showerror(tr('خطا'),tr('ذخیره زبان ممکن نیست.'),parent=self.root)
            return
        set_language(value)
        self.restart_language=True
        self._close_games()
        self.root.destroy()

    def _quit(self):
        if self._confirm_discard():
            self._close_games()
            self.root.destroy()


def main():
    initialize_language()
    document=None
    while True:
        root=tk.Tk()
        try:
            from pathlib import Path
            ico=ROOT/'assets'/'branding'/'icon.ico'
            if ico.exists():root.iconbitmap(str(ico))
        except (tk.TclError,OSError):pass
        import traceback
        def report_callback_exception(exc_type,exc_value,exc_tb):
            logdir=Path.home()/'BehzadColorStudio'
            logdir.mkdir(parents=True,exist_ok=True)
            message=''.join(traceback.format_exception(exc_type,exc_value,exc_tb))
            (logdir/'editor_error.log').write_text(message,encoding='utf-8')
            messagebox.showerror(tr('خطای ویرایشگر'),tr('خطا در editor_error.log ثبت شد.\n'+str(exc_value)),parent=root)
        root.report_callback_exception=report_callback_exception
        studio=Studio(root,document=document)
        try:
            root.mainloop()
        finally:
            # Covers root.quit(), unexpected Tk errors, and alternate exit paths.
            studio._close_games()

        if not studio.restart_language:return
        document=studio.doc

if __name__=='__main__':main()
