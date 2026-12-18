"""Game-specific lighting and cinematic design; Persian raster-labelled Tk UI.

The right-hand painter is a stylized CPU palette preview (not Panda3D/GPU proof).
The actual game/F7 scene uses the validated runtime settings.
"""
from __future__ import annotations
from game.ui.language import tr, language
import math
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, messagebox
from game.territory.cinematic_settings import (CinematicSettings, cinematic_frame,
       LIMITS, PRESETS, PRESET_NAMES, HAZE_STYLES, HAZE_NAMES)
from game.territory.themes import get_theme

BG='#11192e';PANEL='#1a2942';PANEL2='#223958';INK='#ebf6ff';MUTED='#aec4db';CYAN='#26d2eb'


def hex_rgb(values):
    return '#'+''.join(f'{min(255,max(0,round(float(n)*255))):02x}' for n in values[:3])


class CinematicWindow:
    def __init__(self,studio):
        self.studio=studio;self.doc=studio.doc
        self.data=CinematicSettings.from_dict(self.doc.data.get('cinematic_settings')).to_dict()
        self.window=tk.Toplevel(studio.root)
        self.window.title(tr('نورپردازی و جلوه‌های سینمایی | جنگ قلمرو رنگی بهزاد'))
        self.window.geometry('1050x735');self.window.minsize(850,640)
        self.window.configure(bg=BG);self.window.transient(studio.root)
        self.enabled=tk.BooleanVar(value=self.data['enabled'])
        self.cycle=tk.BooleanVar(value=self.data['cycle_enabled'])
        self.bloom=tk.BooleanVar(value=self.data['bloom_enabled'])
        self.haze=tk.StringVar(value=self.data['haze_style'])
        self.info=tk.StringVar(value='پیش‌نمایش تصویریِ تقریبی است؛ نتیجهٔ نهایی را با F7 بررسی کنید.')
        header=tk.Frame(self.window,bg='#101d33');header.pack(fill='x')
        studio._label(header,'نورپردازی و جلوه‌های سینمایی',size=16,bold=True,color=CYAN).pack(side='right',padx=20,pady=11)
        studio._label(header,'ویژهٔ جنگ قلمرو رنگی بهزاد',color=MUTED,size=10).pack(side='left',padx=16)
        footer=tk.Frame(self.window,bg=PANEL2);footer.pack(side='bottom',fill='x')
        studio._button(footer,'اعمال به نقشه',self.apply,color='#277866').pack(side='right',padx=5,pady=7)
        studio._button(footer,'ذخیره نقشه',self.save,color='#266e96').pack(side='right',padx=5,pady=7)
        studio._button(footer,'پیش‌فرض',self.reset,color='#84565a').pack(side='right',padx=5,pady=7)
        studio._variable_label(footer,self.info,color=MUTED,size=9,maxchars=78).pack(side='left',padx=9)
        body=tk.PanedWindow(self.window,bg=BG,bd=0,sashwidth=6,orient='horizontal')
        body.pack(fill='both',expand=True,padx=12,pady=9)
        left=tk.Frame(body,bg=PANEL);body.add(left,minsize=400,stretch='always')
        right=tk.Frame(body,bg=PANEL,width=390);body.add(right,minsize=350)
        studio._label(left,'پیش‌نمایش تغییر ساعت، آسمان و نور',color=CYAN,size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=13,pady=(12,8))
        self.canvas=tk.Canvas(left,bg='#132339',highlightthickness=0,bd=0)
        self.canvas.pack(fill='both',expand=True,padx=11,pady=(0,9))
        timebar=tk.Frame(left,bg=PANEL);timebar.pack(fill='x',padx=13,pady=3)
        studio._label(timebar,'ساعت صحنه',color=INK).pack(side='right')
        self.clock=tk.StringVar()
        tk.Label(timebar,textvariable=self.clock,bg=PANEL,fg=CYAN,font=('Consolas',13,'bold')).pack(side='left')
        self.time=tk.Scale(left,from_=0,to=24,resolution=.1,orient='horizontal',showvalue=False,
                           bg=PANEL,fg=INK,troughcolor='#315678',activebackground=CYAN,
                           highlightthickness=0,bd=0,command=self.change_time)
        self.time.pack(fill='x',padx=15,pady=(0,10))
        studio._label(left,'پیش‌نمایش رنگی: شبیه‌سازی دوبعدی، نه تصویر GPU',size=9,color=MUTED).pack(pady=(0,10))
        scroll=tk.Canvas(right,bg=PANEL,highlightthickness=0,bd=0)
        scrollbar=ttk.Scrollbar(right,orient='vertical',command=scroll.yview)
        scrollbar.pack(side='right',fill='y');scroll.pack(side='left',fill='both',expand=True)
        scroll.configure(yscrollcommand=scrollbar.set)
        controls=tk.Frame(scroll,bg=PANEL)
        win=scroll.create_window((0,0),window=controls,anchor='nw')
        controls.bind('<Configure>',lambda e:scroll.configure(scrollregion=scroll.bbox('all')))
        scroll.bind('<Configure>',lambda e:scroll.itemconfigure(win,width=e.width))
        studio._label(controls,'حالت‌های آماده',color=CYAN,size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(12,5))
        for row_keys in (('day','sunset'),('night','cycle')):
            row=tk.Frame(controls,bg=PANEL);row.pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=3)
            for key in row_keys:
                studio._button(row,PRESET_NAMES[key],lambda p=key:self.preset(p),color=PANEL2).pack(side='right',padx=3)
        self._check(controls,'فعال‌سازی نورپردازی سینمایی',self.enabled).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(12,3))
        self._check(controls,'چرخش خودکار شب و روز',self.cycle).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=3)
        studio._label(controls,'رنگ مه و افق',color=CYAN,size=11,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(12,3))
        hue_row=tk.Frame(controls,bg=PANEL);hue_row.pack(anchor=('w' if language() == 'en' else 'e'),padx=9,pady=3)
        for key in HAZE_STYLES:
            studio._button(hue_row,HAZE_NAMES[key],lambda v=key:self.pick_haze(v),color=PANEL2).pack(side='right',padx=2)
        self.selected_haze=tk.Label(controls,bg=PANEL)
        self.selected_haze.pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=3)
        self.fields={}
        labels={
            'cycle_seconds':'مدت چرخهٔ کامل (ثانیه: ۴۵ تا ۲۴۰۰)',
            'sun_rotation':'چرخش افقی خورشید (درجه)',
            'haze_strength':'شدت مه (۰ تا ۲)',
            'bloom_intensity':'شدت Bloom (۰ تا ۱٫۷۵)',
            'camera_fov':'زاویهٔ دید دوربین (۴۲ تا ۸۵)',
            'impact_shake':'لرزش دوربین هنگام انفجار (۰ تا ۱)',
        }
        for key,label in labels.items():
            studio._label(controls,label,color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(7,2))
            value=tk.Entry(controls,bg='#0f2037',fg=INK,insertbackground=CYAN,bd=0,
                           font=('Segoe UI',11),justify=('left' if language() == 'en' else 'right'))
            value.pack(fill='x',padx=14,ipady=4)
            self.fields[key]=value
        self._check(controls,'Bloom (فقط کیفیت High و GPU سازگار)',self.bloom).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(11,4))
        studio._label(controls,'در حالت Balanced، Bloom برای حفظ FPS فعال نمی‌شود.',color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(0,17))
        self.canvas.bind('<Configure>',lambda _:self.draw_preview())
        self.time.set(self.data['time_hour'])
        self._load()
        self.window.bind('<Control-s>',lambda _:self.save())
        self.window.bind('<Escape>',lambda _:self.window.destroy())

    def _check(self,parent,text,variable):
        image=self.studio._rtl_icon(text,PANEL,INK,size=14)
        widget=tk.Checkbutton(parent,image=image,variable=variable,bg=PANEL,
                        selectcolor=PANEL2,activebackground=PANEL,bd=0)
        widget.image=image
        return widget

    def _load(self):
        self.enabled.set(self.data['enabled']);self.cycle.set(self.data['cycle_enabled'])
        self.bloom.set(self.data['bloom_enabled']);self.haze.set(self.data['haze_style'])
        self.time.set(self.data['time_hour'])
        for key,entry in self.fields.items():
            entry.delete(0,'end');entry.insert(0,str(self.data[key]))
        self._haze_title();self.draw_preview()

    def _haze_title(self):
        image=self.studio._rtl_icon('رنگ انتخاب‌شده: '+HAZE_NAMES[self.haze.get()],PANEL,CYAN,size=14)
        self.selected_haze.configure(image=image);self.selected_haze.image=image

    def change_time(self,_=None):
        h=self.time.get();self.clock.set(f'{int(h)%24:02d}:{int((h%1)*60):02d}')
        self.draw_preview()

    def pick_haze(self,which):
        self.haze.set(which);self._haze_title();self.draw_preview()

    def preset(self,key):
        data=deepcopy(self.data)
        data.update(PRESETS[key]);data['enabled']=True
        self.data=CinematicSettings.from_dict(data).to_dict()
        self._load();self.info.set('حالت آماده انتخاب شد؛ برای ثبت، اعمال به نقشه را بزنید.')

    def _candidate(self):
        data=deepcopy(self.data)
        data.update(enabled=bool(self.enabled.get()),cycle_enabled=bool(self.cycle.get()),
                    bloom_enabled=bool(self.bloom.get()),haze_style=self.haze.get(),
                    time_hour=float(self.time.get()))
        for key in self.fields:
            data[key]=float(self.fields[key].get().strip())
        return CinematicSettings.from_dict(data).to_dict()

    def draw_preview(self):
        if not self.canvas.winfo_exists():return
        c=self.canvas;c.delete('all')
        w=max(360,c.winfo_width());h=max(280,c.winfo_height())
        try:
            raw=self._candidate()
        except (ValueError,TypeError):
            raw={**self.data,'time_hour':float(self.time.get()),'haze_style':self.haze.get()}
        settings=CinematicSettings.from_dict(raw)
        theme=get_theme(self.doc.data.get('theme','sky_island'))
        frame=cinematic_frame(settings,settings.time_hour,theme.haze[:3])
        horizon=h*.65
        top=tuple(min(1.,a*b) for a,b in zip(theme.sky[0],frame['sky']))
        mid=tuple(min(1.,a*b) for a,b in zip(theme.sky[2],frame['sky']))
        for k in range(35):
            frac=k/34;mix=min(1.,frac*1.5)
            color=tuple(top[i]*(1-mix)+mid[i]*mix for i in range(3))
            c.create_rectangle(0,frac*h,w,(k+1)/34*h+2,fill=hex_rgb(color),outline='')
        intensity=frame['daylight']
        if intensity<.4:
            for i in range(24):
                x=(i*97+21)%(int(w)-8);y=(i*53+13)%max(20,int(horizon*.75))
                c.create_oval(x,y,x+2,y+2,fill='#a3c4eb',outline='')
        sx=w*(.19+.61*(settings.time_hour%24)/24.)
        sy=horizon-15-frame['daylight']*h*.48
        c.create_oval(sx-24,sy-24,sx+24,sy+24,fill='#ffe4a1' if intensity>.4 else '#c7d6f5',outline='')
        c.create_polygon(0,horizon,w*.22,horizon-45,w*.51,horizon-17,w*.73,horizon-68,w,horizon-34,w,h,0,h,
                         fill=hex_rgb(tuple(v*.55 for v in frame['haze'])),outline='')
        c.create_polygon(0,horizon+28,w*.32,horizon-5,w*.55,horizon+20,w*.8,horizon-20,w,horizon+15,w,h,0,h,
                         fill='#122137',outline='')
        for x in range(4):
            x0=(x+.5)*w/4.;y0=h*.75
            c.create_rectangle(x0-18,y0,x0+18,h,fill='#173049',outline='#326180')
            c.create_rectangle(x0-12,y0+7,x0+12,y0+11,fill='#2eafc1' if x%2 else '#f4a25b',outline='')
        c.create_line(0,h*.83,w,h*.83,fill='#56a8ba',width=3)

    def apply(self):
        try:
            data=self._candidate()
            changed=self.doc.set_cinematic_settings(data)
            self.data=deepcopy(data)
            self.studio._draw();self.studio._update_title()
            self.info.set('تنظیمات سینمایی اعمال شدند؛ با F7 بررسی کنید.' if changed else 'تغییر تازه‌ای ثبت نشد.')
            return changed
        except (TypeError,ValueError) as exc:
            messagebox.showerror(tr('تنظیمات نورپردازی'),tr(str(exc)),parent=self.window)
            return False

    def save(self):
        try:
            self._candidate()  # Invalid draft must never be written.
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('تنظیمات نورپردازی'),tr(str(exc)),parent=self.window)
            return False
        self.apply()
        return self.studio.save()

    def reset(self):
        self.data=CinematicSettings().to_dict()
        self._load()
        self.info.set('مقادیر پیش‌فرض آماده شد؛ برای ثبت، اعمال به نقشه را بزنید.')
