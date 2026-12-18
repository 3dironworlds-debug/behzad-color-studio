"""Persian Particle Editor: safe per-map authoring and bounded animated 2D preview.

The Tk canvas is an illustrative realtime preview. F7 renders the same saved
profiles using real Panda3D emitters; this preview is never represented as GPU.
"""
from __future__ import annotations
from game.ui.language import tr, language
import math
import random
import tkinter as tk
from tkinter import ttk, colorchooser, messagebox
from game.effects.particle_settings import (ParticleLibrary, ParticleStyle,
                                            SLOTS, LABELS, RANGES, color_rgb)

BG='#101a2e'; PANEL='#1b2b46'; INK='#e6f3ff'; MUTED='#a8c2dc'
SWATCH={'claim':'#23CEFF','blast':'#FF9C42','grenade':'#F8BA42',
        'flame':'#FF672E','smoke':'#9CA8BE','spark':'#FFDF7D','rain':'#85C7FF'}
PRESETS={
    'آرام و نرم':dict(density=.5,speed=.55,lifetime=1.65,size=1.35,gravity=.4),
    'فوران سریع':dict(density=1.75,speed=2.,lifetime=.68,size=.75,gravity=1.5),
    'درشت و درخشان':dict(density=.9,speed=.8,lifetime=1.4,size=2.0,opacity=1.),
    'سبک و پراکنده':dict(density=1.2,speed=1.15,lifetime=1.3,spread=1.9,gravity=.2),
}


def preview_color(base_hex, tint, opacity, fraction):
    """Blend particle color into canvas backdrop; no alpha support in Tk Canvas."""
    factor=max(0.,min(1.,float(opacity)*float(fraction)))
    base=tuple(int(base_hex[j:j+2],16)/255. for j in (1,3,5))
    mul=color_rgb(tint)
    bg=(13/255.,26/255.,49/255.)
    out=[max(0,min(255,round(255*(bg[i]*(1-factor)+base[i]*mul[i]*factor)))) for i in range(3)]
    return '#'+''.join(f'{v:02X}' for v in out)


class ParticleWindow:
    def __init__(self,studio):
        self.studio=studio
        self.win=tk.Toplevel(studio.root)
        self.win.title(tr('ویرایشگر سیستم ذرات — Behzad Color Studio'))
        self.win.configure(bg=BG)
        self.win.geometry('1010x740');self.win.minsize(910,720)
        self.win.transient(studio.root)
        self._timer_id=None
        self.win.bind('<Destroy>',self._cleanup_timer,add='+')
        self.slot='claim';self._lock=False
        self._rng=random.Random(1660)
        self._dots=[];self._sequence=0;self._paused=False
        self.vars={name:tk.DoubleVar(master=self.win,value=1.) for name in RANGES}
        self.vars['tint']=tk.StringVar(master=self.win,value='#FFFFFF')
        studio._label(self.win,'ویرایشگر ذرات اختصاصی جنگ قلمرو رنگی',size=15,bold=True).pack(pady=(9,3))
        studio._label(self.win,'پیش‌نمایش این پنجره دوبعدی و تقریبی است؛ در F7 از کلیدهای K / J / F / R برای آزمون سه‌بعدی استفاده کنید.',
                      size=9,color=MUTED).pack(pady=(0,8))
        footer=tk.Frame(self.win,bg=BG);footer.pack(side='bottom',fill='x',padx=16,pady=(4,10))
        self.footer=footer
        self.state=tk.StringVar(master=self.win,value='')
        studio._variable_label(footer,self.state,color='#89DFED',size=10,maxchars=92).pack(side='bottom',pady=(5,0))
        actions=tk.Frame(footer,bg=BG);actions.pack(side='top',fill='x')
        studio._button(actions,'اعمال و ذخیره در نقشه',self.apply,color='#247b67').pack(side='right',padx=4)
        studio._button(actions,'بازگشت به پیش‌فرض',self.reset,color='#71475b').pack(side='right',padx=4)
        studio._button(actions,'بستن',self.win.destroy,color='#38495e').pack(side='left',padx=4)
        body=tk.Frame(self.win,bg=BG);body.pack(fill='both',expand=True,padx=12,pady=3)
        left=tk.Frame(body,bg=PANEL,width=242);left.pack(side='left',fill='y',padx=(0,9));left.pack_propagate(False)
        studio._label(left,'نوع افکت',size=12,bold=True).pack(pady=(12,8))
        self._slot_buttons={}
        for slot in SLOTS:
            button=studio._button(left,LABELS[slot],lambda s=slot:self.pick(s),color='#273f5c')
            button.pack(fill='x',padx=11,pady=4)
            self._slot_buttons[slot]=button
        studio._label(left,'الگوهای سریع',size=11,bold=True).pack(pady=(22,8))
        for name in PRESETS:
            studio._button(left,name,lambda n=name:self.preset(n),color='#34516e').pack(fill='x',padx=11,pady=4)
        right=tk.Frame(body,bg=PANEL);right.pack(side='left',fill='both',expand=True)
        studio._label(right,'پیش‌نمایش زندهٔ افکت (شبیه‌سازی دوبعدی)',size=11,bold=True).pack(pady=(8,5))
        self.canvas=tk.Canvas(right,bg='#0d1a31',width=570,height=164,bd=0,highlightthickness=1,
                              highlightbackground='#315471')
        self.canvas.pack(fill='x',padx=14)
        studio._button(right,'اجرای دوبارهٔ افکت',self.restart,color='#325a73').pack(pady=(6,3))
        form=tk.Frame(right,bg=PANEL);form.pack(fill='both',expand=True,padx=16,pady=(3,0))
        labels={
            'density':'تعداد / نرخ انتشار', 'speed':'سرعت حرکت', 'lifetime':'طول عمر',
            'size':'اندازه ذرات','gravity':'گرانش','opacity':'شفافیت','spread':'پراکندگی افکت',
        }
        self._numbers={}
        for index,name in enumerate(RANGES):
            low,high=RANGES[name]
            studio._label(form,labels[name],size=10).grid(row=index,column=2,sticky='e',padx=5,pady=2)
            slider=ttk.Scale(form,variable=self.vars[name],from_=low,to=high,
                             command=lambda _v:self._changed())
            slider.grid(row=index,column=0,sticky='ew',padx=6,pady=2)
            number=tk.Label(form,bg=PANEL,fg=INK,width=6,font=('Consolas',10))
            number.grid(row=index,column=1,padx=4)
            self._numbers[name]=number
            self.vars[name].trace_add('write',lambda *_:self._changed())
        form.grid_columnconfigure(0,weight=1)
        studio._label(form,'رنگ ذرات (Hex)',size=10).grid(row=7,column=2,sticky='e',padx=5,pady=(5,0))
        self.color_entry=tk.Entry(form,textvariable=self.vars['tint'],bg='#13243c',fg=INK,
                 insertbackground=INK,width=17,justify='center',relief='flat')
        self.color_entry.grid(row=7,column=0,sticky='ew',padx=8,pady=6)
        studio._button(form,'انتخاب رنگ',self.choose_color,color='#345b75').grid(row=7,column=1,sticky='ew',padx=2)
        self.vars['tint'].trace_add('write',lambda *_:self._changed())
        self.pick('claim')
        self._timer_id=self.win.after(70,self._tick)

    def pick(self,slot):
        self.slot=slot
        for name,button in self._slot_buttons.items():
            button.configure(bg='#187991' if name==slot else '#273f5c')
        saved=ParticleLibrary.from_dict(self.studio.doc.data.get('particle_profiles'))
        self.load(saved.get(slot))
        self.state.set('افکت انتخاب‌شده: '+LABELS[slot]+(' | سفارشی' if slot in dict(saved.slots) else ' | پیش‌فرض'))

    def load(self,style):
        self._lock=True
        for key,var in self.vars.items():var.set(getattr(style,key))
        self._lock=False
        self._changed()
        self.restart()

    def style(self):
        return ParticleStyle.from_dict({key:v.get() for key,v in self.vars.items()})

    def _changed(self):
        if self._lock:return
        for name,widget in self._numbers.items():
            try:widget.configure(text=f'{self.vars[name].get():.2f}')
            except tk.TclError:widget.configure(text='--')
        try:self.style()
        except (ValueError,tk.TclError):self.state.set('مقدار رنگ باید مانند #FFAA33 باشد.')

    def choose_color(self):
        color=colorchooser.askcolor(color=self.vars['tint'].get(),parent=self.win)[1]
        if color:self.vars['tint'].set(color.upper())

    def preset(self,name):
        style=self.style().to_dict()
        style.update(PRESETS[name])
        self.load(ParticleStyle.from_dict(style))
        self.state.set('الگوی نمایشی انتخاب شد؛ برای ثبت آن دکمهٔ اعمال را بزنید.')

    def apply(self):
        try:
            changed=self.studio.doc.set_particle_profile(self.slot,self.style().to_dict())
        except (ValueError,tk.TclError) as exc:
            messagebox.showerror(tr('خطای تنظیمات ذرات'),tr(str(exc)),parent=self.win)
            return False
        self.studio.status.set('تنظیمات ذرات ذخیرهٔ موقت شد؛ برای ثبت در فایل، ذخیرهٔ نقشه را بزنید.')
        self.state.set('تغییرات اعمال شد؛ نقشه را ذخیره کنید و در F7 نتیجه را ببینید.' if changed else 'تنظیمات بدون تغییر است.')
        return changed

    def reset(self):
        self.studio.doc.set_particle_profile(self.slot,None)
        self.load(ParticleStyle())
        self.studio.status.set('افکت به تنظیمات اصلی بازگشت؛ نقشه را ذخیره کنید.')
        self.state.set('تنظیمات پیش‌فرض بازگردانده شد؛ نقشه را ذخیره کنید.')

    def restart(self):
        self._dots.clear()
        self._sequence=0
        self.canvas.delete('preview')

    def _cleanup_timer(self,event):
        if event.widget is self.win and self._timer_id is not None:
            try:self.win.after_cancel(self._timer_id)
            except tk.TclError:pass
            self._timer_id=None

    def _tick(self):
        if not self.win.winfo_exists():return
        try:
            style=self.style()
        except (ValueError,tk.TclError):
            self._timer_id=self.win.after(90,self._tick);return
        width=max(300,self.canvas.winfo_width());height=max(130,self.canvas.winfo_height())
        self.canvas.delete('preview')
        self.canvas.create_line(4,height-15,width-4,height-15,fill='#263b55',tags='preview')
        dt=.075
        active=[]
        for x,y,vx,vy,life,age,radius in self._dots:
            age+=dt
            if age>=life:continue
            if self.slot=='rain':
                x+=vx*dt;y+=vy*dt
            else:
                vy+=16*style.gravity*dt
                x+=vx*dt;y+=vy*dt
            fade=max(0.,1-age/life)
            if -25<x<width+25 and -25<y<height+25:
                color=preview_color(SWATCH[self.slot],style.tint,style.opacity,fade)
                r=max(.75,radius*(.45+.55*fade))
                if self.slot=='rain':
                    self.canvas.create_line(x,y,x-vx*.04,y-vy*.06,fill=color,width=max(1,round(r*.65)),tags='preview')
                else:
                    self.canvas.create_oval(x-r,y-r,x+r,y+r,fill=color,outline='',tags='preview')
                active.append([x,y,vx,vy,life,age,radius])
        self._dots=active
        self._sequence+=1
        cap=min(100,round(65*style.density))
        number=min(max(0,cap-len(self._dots)),max(0,round((7 if self.slot=='rain' else 4)*style.density)))
        for _ in range(number):
            if self.slot=='rain':
                x=self._rng.uniform(6,width-8);y=self._rng.uniform(-25,0)
                vx=self._rng.uniform(-10,10)*style.spread
                vy=self._rng.uniform(100,205)*style.speed
            else:
                x=width*.5+self._rng.uniform(-10,10);y=height*.70
                angle=self._rng.random()*math.tau
                energy=self._rng.uniform(30,130)*style.speed
                vx=math.cos(angle)*energy*style.spread
                vy=(math.sin(angle)*energy*.75 if self.slot not in ('flame','smoke') else -abs(energy))
            self._dots.append([x,y,vx,vy,self._rng.uniform(.45,1.2)*style.lifetime,0.,
                               self._rng.uniform(2,5)*style.size])
        self._timer_id=self.win.after(75,self._tick)
