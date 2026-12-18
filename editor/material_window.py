"""Persian raster-label material authoring. Keeps live preview independent of Panda3D.

The 3D scene uses the exact validated JSON after Apply; water retains its own
existing GPU shader and validated advanced editor. No user-authored GLSL runs.
"""
from __future__ import annotations
from game.ui.language import tr, language
import math
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser
from PIL import Image, ImageDraw, ImageTk
from game.territory.material_settings import (MaterialLibrary, MaterialStyle,
                SLOTS,SLOT_LABELS,TEXTURES,SHADERS,rgb)
from game.territory.water_settings import WaterSettings,PALETTES

BG='#101a2e';PANEL='#1b2b46';INK='#e6f3ff';MUTED='#a5c2dd'
PRESETS={
    'پلاستیک مات':dict(metallic=.03,roughness=.85,glow=0,shader='lit'),
    'فلز براق':dict(metallic=.86,roughness=.14,glow=0,shader='lit'),
    'سنگ طبیعی':dict(texture='stone',metallic=.04,roughness=.9,glow=0,shader='lit'),
    'نئون رنگی':dict(metallic=.24,roughness=.24,glow=1.35,shader='emissive'),
    'شیشهٔ رنگی':dict(opacity=.58,metallic=.05,roughness=.09,glow=0,shader='lit'),
}


def preview_art(style:MaterialStyle, texture_id: str, width=350,height=145):
    """Fast diagrammatic preview of appearance; *not* a GPU/PBR render."""
    im=Image.new('RGB',(width,height),(16,26,47))
    pix=im.load()
    base=rgb(style.tint)
    glow=rgb(style.glow_color)
    cx,cy,r=width//2,height//2+2,min(75,(height-23)//2)
    for y in range(height):
        for x in range(width):
            dx=(x-cx)/r;dy=(y-cy)/r
            rr=dx*dx+dy*dy
            if rr>1:
                # soft shadow and halo preview
                halo=max(0,1-math.sqrt(rr)/1.45)*style.glow*.12
                pix[x,y]=tuple(min(255,round(pix[x,y][j]+glow[j]*halo*150)) for j in range(3))
                continue
            nz=math.sqrt(max(0,1-rr))
            ndotl=max(0,.35*dx-.52*dy+.76*nz)
            shine=(max(0,.20*dx-.61*dy+.77*nz)**(3+55*(1-style.roughness)))
            shade=(.85 if style.shader=='unlit' else .30+.57*ndotl)
            if style.shader!='unlit':shade+=shine*(.12+.75*style.metallic)
            pattern=1.
            if texture_id!='none':
                u=int((dx+1)*50);v=int((dy+1)*50)
                if texture_id=='checker':pattern=.7 if (u//13+v//13)%2 else 1.
                elif texture_id=='stone':pattern=.70+(.3*((u*113+v*67)%17)/16)
                elif texture_id=='grid':pattern=.63 if u%16<2 or v%16<2 else 1.
                elif texture_id=='brushed':pattern=.77+.23*((v*7)%17)/16
                elif texture_id=='stripes':pattern=.67 if (u+v)//12%2 else 1.
            emission=max(style.glow,.18 if style.shader=='emissive' else 0.)
            col=[min(255,base[j]*shade*pattern*255+glow[j]*emission*43) for j in range(3)]
            alpha=style.opacity
            pix[x,y]=tuple(int(col[j]*alpha+pix[x,y][j]*(1-alpha)) for j in range(3))
    dr=ImageDraw.Draw(im)
    dr.rounded_rectangle((10,10,width-10,height-10),radius=12,outline=(54,89,130),width=2)
    dr.text((16,height-22),'Preview (approx.)',fill=(180,200,230))
    return im


class MaterialWindow:
    def __init__(self,studio):
        self.studio=studio
        self.win=tk.Toplevel(studio.root)
        self.win.title(tr('ویرایشگر متریال و شیدر — Behzad Color Studio'))
        self.win.configure(bg=BG)
        self.win.geometry('950x755');self.win.minsize(870,685)
        self.win.transient(studio.root)
        self.slot='deck'
        self._lock=False
        self._image=None
        studio._label(self.win,'ویرایش متریال محیط و شیدرهای آماده',size=15,bold=True).pack(pady=(10,5))
        studio._label(self.win,'این تنظیمات فقط روی محیط بازی اثر دارند؛ متریال و انیمیشن شخصیت‌ها تغییر نمی‌کنند.',
                      size=9,color=MUTED).pack(pady=(0,8))
        # Actions remain visible even when the user has a modest-height desktop.
        footer=tk.Frame(self.win,bg=BG)
        footer.pack(side='bottom',fill='x',padx=18,pady=(2,8))
        self.state=tk.StringVar(value='')
        studio._variable_label(footer,self.state,color='#8fe0ed',size=10,maxchars=95).pack(side='bottom',pady=(3,0))
        actions=tk.Frame(footer,bg=BG)
        actions.pack(side='top',fill='x')
        studio._button(actions,'اعمال و ذخیره',self.apply,color='#237964').pack(side='right',padx=5)
        studio._button(actions,'بازگشت به پیش‌فرض',self.reset,color='#704355').pack(side='right',padx=5)
        studio._button(actions,'بستن',self.win.destroy,color='#374961').pack(side='left',padx=5)
        body=tk.Frame(self.win,bg=BG);body.pack(fill='both',expand=True,padx=14,pady=4)
        left=tk.Frame(body,bg=PANEL,width=245);left.pack(side='left',fill='y',padx=(0,10))
        left.pack_propagate(False)
        studio._label(left,'بخش موردنظر',bold=True,size=12).pack(pady=(12,8))
        self._slots={}
        for slot in SLOTS:
            button=studio._button(left,SLOT_LABELS[slot],lambda s=slot:self.pick(s),color='#263c5d')
            button.pack(fill='x',padx=12,pady=3)
            self._slots[slot]=button
        studio._label(left,'کنترل پیشرفتهٔ آب',size=10,bold=True).pack(pady=(24,8))
        studio._button(left,'تنظیمات امواج و شیدر آب',studio.open_water_settings,color='#205b76').pack(fill='x',padx=12,pady=4)
        right=tk.Frame(body,bg=PANEL);right.pack(side='left',fill='both',expand=True)
        preview_box=tk.Frame(right,bg=PANEL);preview_box.pack(fill='x',pady=(8,6))
        self.preview=tk.Label(preview_box,bg=PANEL,bd=0)
        self.preview.pack()
        studio._label(right,'این تصویر نمای تقریبی است؛ نتیجهٔ واقعی را در F7 بررسی کنید.',size=9,color=MUTED).pack()
        self.vars={
            'tint':tk.StringVar(), 'glow_color':tk.StringVar(),
            'texture':tk.StringVar(), 'shader':tk.StringVar(),
            **{k:tk.DoubleVar() for k in ('metallic','roughness','opacity','glow')},
        }
        form=tk.Frame(right,bg=PANEL);form.pack(fill='x',padx=16,pady=(5,3))
        for row,(key,label) in enumerate((('tint','رنگ پایه (Hex)'),('glow_color','رنگ درخشش (Hex)'))):
            studio._label(form,label,size=10).grid(row=row,column=3,sticky='e',pady=3,padx=4)
            tk.Entry(form,textvariable=self.vars[key],bg='#122037',fg=INK,insertbackground=INK,width=15,
                     relief='flat',justify='center').grid(row=row,column=1,sticky='ew',pady=4)
            studio._button(form,'انتخاب رنگ',lambda k=key:self.choose_color(k),color='#355275').grid(row=row,column=0,padx=5)
        for row,(key,label,limits) in enumerate((
            ('metallic','فلزی‌بودن',(0,1)),('roughness','زبری',(.04,1)),
            ('opacity','شفافیت',(.45,1)),('glow','شدت درخشش',(0,2))),start=2):
            studio._label(form,label,size=10).grid(row=row,column=3,sticky='e',padx=4,pady=2)
            scale=ttk.Scale(form,from_=limits[0],to=limits[1],variable=self.vars[key],
                            command=lambda _v:self.refresh_preview())
            scale.grid(row=row,column=0,columnspan=2,sticky='ew',padx=7)
            number=tk.Label(form,text='',bg=PANEL,fg=INK,width=6,font=('Consolas',10))
            number.grid(row=row,column=2)
            self.vars[key].trace_add('write',lambda *_args,k=key,n=number:self._value_text(k,n))
        form.grid_columnconfigure(1,weight=1)
        pick=tk.Frame(right,bg=PANEL);pick.pack(fill='x',padx=18,pady=8)
        studio._label(pick,'بافت آماده',size=10).grid(row=0,column=3,sticky='e',padx=5)
        ttk.Combobox(pick,textvariable=self.vars['texture'],values=TEXTURES,state='readonly',width=16).grid(row=0,column=2,sticky='ew')
        studio._label(pick,'حالت شیدر',size=10).grid(row=1,column=3,sticky='e',padx=5,pady=6)
        ttk.Combobox(pick,textvariable=self.vars['shader'],values=SHADERS,state='readonly',width=16).grid(row=1,column=2,sticky='ew')
        pick.columnconfigure(2,weight=1)
        presets=tk.Frame(right,bg=PANEL);presets.pack(fill='x',padx=14,pady=4)
        for name in PRESETS:
            studio._button(presets,name,lambda n=name:self.use_preset(n),color='#324b6a').grid(row=list(PRESETS).index(name)//3,column=list(PRESETS).index(name)%3,padx=4,pady=4,sticky='ew')

        for k in ('tint','glow_color','texture','shader'):
            self.vars[k].trace_add('write',lambda *_:self.refresh_preview())
        self.pick('deck')

    def _value_text(self,key,widget):
        try:widget.config(text=f'{self.vars[key].get():.2f}')
        except tk.TclError:widget.config(text='--')
        self.refresh_preview()

    def pick(self,slot):
        self.slot=slot
        for key,button in self._slots.items():
            button.configure(bg='#1d7490' if key==slot else '#263c5d')
        saved=MaterialLibrary.from_dict(self.studio.doc.data.get('materials')).get(slot)
        self.load(saved or MaterialStyle())
        self.state.set('بخش انتخاب‌شده: '+SLOT_LABELS[slot]+(' | تنظیم اختصاصی' if saved else ' | متریال پیش‌فرض'))

    def load(self,style):
        self._lock=True
        for key,variable in self.vars.items():
            variable.set(getattr(style,key))
        self._lock=False
        self.refresh_preview()

    def style(self):
        return MaterialStyle.from_dict({key:variable.get() for key,variable in self.vars.items()})

    def refresh_preview(self):
        if self._lock:return
        try:style=self.style()
        except (ValueError,tk.TclError):return
        img=preview_art(style,style.texture)
        self._image=ImageTk.PhotoImage(img,master=self.win)
        self.preview.configure(image=self._image)

    def choose_color(self,name):
        color=colorchooser.askcolor(color=self.vars[name].get(),parent=self.win,title=tr('انتخاب رنگ'))
        if color[1]:self.vars[name].set(color[1].upper())

    def use_preset(self,name):
        values=self.style().to_dict()
        values.update(PRESETS[name])
        self.load(MaterialStyle.from_dict(values))
        self.state.set('پیش‌تنظیم انتخاب شد؛ برای ثبت در نقشه «اعمال و ذخیره» را بزنید.')

    def _store(self,style):
        try:
            changed=self.studio.doc.set_material(self.slot,style)
            if changed:
                self.studio._draw()
                if not self.studio.save():
                    self.state.set('ذخیره لغو شد؛ تغییر در حافظهٔ ویرایشگر باقی است.')
                    return
            self.state.set('متریال ذخیره شد؛ در F7 و بازی از همین تنظیمات استفاده می‌شود.')
        except (ValueError,OSError,tk.TclError) as exc:
            messagebox.showerror(tr('خطای متریال'),tr(str(exc)),parent=self.win)

    def apply(self):
        try:self._store(self.style().to_dict())
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror(tr('متریال نامعتبر'),tr(str(exc)),parent=self.win)

    def reset(self):
        self._store(None)
        self.load(MaterialStyle())
