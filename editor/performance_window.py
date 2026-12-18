"""Persian performance / LOD panel for this game, not a general engine.

Displays *recorded* application timings and renderer identity. It deliberately
never invents GPU utilization or FPS measured on the user's computer.
"""
from __future__ import annotations
from game.ui.language import tr, language

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from game.core.fps_comparison import compare_reports
from game.core.optimization import (OptimizationSettings, read_performance_report,
                                    save_optimization)
from game.core.resources import read_config, resource

BG='#11192e';PANEL='#1b2b46';PANEL2='#233957';INK='#eaf5ff';CYAN='#31d0f0';MUTED='#a8c0d6'


class PerformanceWindow:
    def __init__(self,studio):
        self.studio=studio
        self.config_path=Path(resource('config','game.json'))
        self.config=read_config()
        self.settings=OptimizationSettings.from_dict(self.config.get('optimization',{}))
        self.report=None
        self.report_path=None
        self.window=tk.Toplevel(studio.root,bg=BG)
        self.window.title(tr('بهینه‌سازی و تحلیل عملکرد | جنگ قلمرو رنگی بهزاد'))
        self.window.geometry('1010x745')
        self.window.minsize(840,660)
        self.window.transient(studio.root)
        self.lod_enabled=tk.BooleanVar(value=self.settings.lod_enabled)
        self.profile_cpu=tk.BooleanVar(value=self.settings.profile_cpu)
        self.near_distance=tk.StringVar(value=str(self.settings.lod_near_distance))
        self.info=tk.StringVar(value='گزارش واقعی بازی را از F9 و F10 تهیه و سپس در این پنجره باز کنید.')
        self._build()
        self._redraw()
        self.window.bind('<Escape>',lambda _:self.window.destroy())

    def _label(self,parent,text,**kw):
        return self.studio._label(parent,text,**kw)

    def _button(self,parent,text,action,color=PANEL2):
        return self.studio._button(parent,text,action,color=color)

    def _check(self,parent,text,variable):
        image=self.studio._rtl_icon(text,parent.cget('bg'),INK,size=15)
        box=tk.Checkbutton(parent,image=image,variable=variable,bg=parent.cget('bg'),
                          selectcolor=PANEL2,activebackground=parent.cget('bg'),bd=0)
        box.image=image
        return box

    def _build(self):
        header=tk.Frame(self.window,bg='#102039');header.pack(fill='x')
        self._label(header,'بهینه‌سازی، سطح جزئیات و تحلیل عملکرد',size=15,color=CYAN,bold=True).pack(side='right',padx=15,pady=12)
        self._label(header,'ویژهٔ جنگ قلمرو رنگی',size=10,color=MUTED).pack(side='left',padx=12)
        footer=tk.Frame(self.window,bg=PANEL2);footer.pack(side='bottom',fill='x')
        self._button(footer,'ذخیرهٔ تنظیمات',self.save_settings,color='#287e6d').pack(side='right',padx=8,pady=8)
        self._button(footer,'مقادیر پیش‌فرض',self.reset,color='#795a55').pack(side='right',padx=5,pady=8)
        self.studio._variable_label(footer,self.info,color=MUTED,size=9,maxchars=98).pack(side='left',padx=8,pady=6)
        main=tk.PanedWindow(self.window,orient='horizontal',bg=BG,sashwidth=6,bd=0)
        main.pack(fill='both',expand=True,padx=12,pady=12)
        left=tk.Frame(main,bg=PANEL);main.add(left,minsize=430,stretch='always')
        right=tk.Frame(main,bg=PANEL,width=355);main.add(right,minsize=335)
        self._label(left,'نتایج ثبت‌شده از اجرای بازی',size=12,color=CYAN,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(12,6))
        row=tk.Frame(left,bg=PANEL);row.pack(fill='x',padx=9,pady=4)
        self._button(row,'بازکردن گزارش FPS',self.open_report).pack(side='right',padx=3)
        self._button(row,'مقایسهٔ دو گزارش',self.compare).pack(side='right',padx=3)
        self.report_label=tk.StringVar(value='هنوز گزارشی بارگذاری نشده است.')
        self.studio._variable_label(left,self.report_label,size=10,color=MUTED,maxchars=83).pack(anchor=('w' if language() == 'en' else 'e'),padx=13,pady=8)
        self.canvas=tk.Canvas(left,bg='#102037',highlightthickness=0,bd=0,height=310)
        self.canvas.pack(fill='both',expand=True,padx=12,pady=(0,8))
        self.metrics=tk.StringVar(value='F9: شروع/توقف ثبت فریم    |    F10: ذخیرهٔ گزارش')
        self.studio._variable_label(left,self.metrics,color=CYAN,size=10,maxchars=77).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(1,7))
        self._label(left,'FPS زمان کل فریم است، نه زمان رندر GPU.',color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=3)
        self._label(left,'میزان استفاده از GPU و حافظهٔ گرافیکی بدون ابزار درایور قابل اندازه‌گیری نیست.',color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(2,14))
        self._label(right,'تنظیمات گرافیک محلی',size=12,color=CYAN,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=13,pady=(16,11))
        self._check(right,'فعال‌سازی LOD اشیای تزئینی نقشه',self.lod_enabled).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=7)
        self._label(right,'فاصلهٔ نمایش مدل کامل (۲۰ تا ۲۲۰)',size=10,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(6,3))
        tk.Entry(right,textvariable=self.near_distance,justify=('left' if language() == 'en' else 'right'),font=('Consolas',12),
                 bg='#102037',fg=INK,insertbackground=CYAN,bd=0).pack(fill='x',padx=14,ipady=7)
        self._check(right,'ثبت زمان پردازش حلقهٔ بازی همراه FPS',self.profile_cpu).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=11)
        self._label(right,'مدیریت LOD فقط روی کریستال، ستون و جعبهٔ تزئینی اثر دارد.',size=9,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=4)
        self._label(right,'کاشی‌ها، شخصیت‌ها، برخوردها و منطق LAN تغییر نمی‌کنند.',size=9,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=4)
        tk.Frame(right,bg='#355573',height=1).pack(fill='x',padx=12,pady=(15,13))
        self._label(right,'اطلاعات واقعی پردازندهٔ گرافیکی',size=11,color=CYAN,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=13,pady=5)
        self.renderer=tk.StringVar(value='گزارش GPU هنوز موجود نیست.')
        self.vendor=tk.StringVar(value='')
        self.cpu_summary=tk.StringVar(value='')
        for var in (self.renderer,self.vendor,self.cpu_summary):
            self.studio._variable_label(right,var,size=9,color=MUTED,maxchars=46).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=4)
        self._label(right,'اطلاعات GPU از درایور حین اجرای بازی دریافت می‌شوند؛',size=9,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(13,1))
        self._label(right,'زمان واقعی GPU و مصرف VRAM هنوز ابزار اندازه‌گیری مستقل ندارند.',size=9,color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(1,6))
        self._label(right,'برای اعمال LOD جدید، بازی یا نمای F7 را دوباره باز کنید.',size=9,color=CYAN).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(12,6))
        self.canvas.bind('<Configure>',lambda _:self._redraw())

    def _redraw(self):
        if not hasattr(self,'canvas') or not self.canvas.winfo_exists():return
        c=self.canvas;c.delete('all')
        w=max(400,c.winfo_width());h=max(280,c.winfo_height())
        c.create_text(w/2,36,text='REAL RECORDED FPS / FRAME TIME',font=('Consolas',14,'bold'),fill='#64d9ee')
        if self.report is None:
            c.create_text(w/2,h/2,text='F9 → F10 → OPEN REPORT',font=('Consolas',15),fill='#a2bad1')
            return
        values=[('AVG FPS',self.report.get('avg_fps'),90.,'#39c5e8'),
                ('1% LOW',self.report.get('low_1pct_fps'),90.,'#64d8ad'),
                ('P95 MS',self.report.get('p95_frame_ms'),60.,'#eda85c'),
                ('MAX MS',self.report.get('max_frame_ms'),100.,'#e77c7e')]
        y=80
        for title,value,cap,color in values:
            if value is None:continue
            c.create_text(18,y,text=title,anchor='w',fill='#d9e9ff',font=('Consolas',11,'bold'))
            length=max(0.,min(1.,value/cap))*(w-180)
            c.create_rectangle(110,y-8,w-65,y+11,fill='#203551',outline='')
            c.create_rectangle(110,y-8,110+length,y+11,fill=color,outline='')
            c.create_text(w-9,y,text=f'{value:.2f}',anchor=('w' if language() == 'en' else 'e'),fill='#ffffff',font=('Consolas',11))
            y+=52
        c.create_text(w/2,h-25,text='Actual application timings — no estimated GPU use',fill='#9fb4d3',font=('Consolas',9))

    def open_report(self):
        filename=filedialog.askopenfilename(parent=self.window,title=tr('انتخاب گزارش FPS'),filetypes=[('JSON','*.json')])
        if not filename:return False
        try:
            report=read_performance_report(filename)
        except (OSError,ValueError,TypeError) as exc:
            messagebox.showerror(tr('گزارش نامعتبر'),tr(str(exc)),parent=self.window)
            return False
        self.report=report;self.report_path=Path(filename)
        self.report_label.set('گزارش: '+self.report_path.name+' | '+str(report.get('frames'))+' فریم')
        self.metrics.set('میانگین: '+str(report['avg_fps'])+' FPS | یک درصد پایین: '+str(report['low_1pct_fps'])+' FPS')
        gpu=(report.get('diagnostics') or {}).get('gpu') or {}
        self.renderer.set('رندرکننده: '+str(gpu.get('renderer') or 'ثبت نشده'))
        self.vendor.set('سازندهٔ درایور: '+str(gpu.get('vendor') or 'ثبت نشده'))
        cpu=((report.get('diagnostics') or {}).get('cpu_game_loop') or {})
        self.cpu_summary.set('میانگین حلقهٔ بازی: '+str(cpu.get('mean_ms') if cpu.get('mean_ms') is not None else 'اندازه‌گیری نشده')+' ms')
        self._redraw()
        return True

    def compare(self):
        before=filedialog.askopenfilename(parent=self.window,title=tr('گزارش قبل از بهینه‌سازی'),filetypes=[('JSON','*.json')])
        if not before:return False
        after=filedialog.askopenfilename(parent=self.window,title=tr('گزارش بعد از بهینه‌سازی'),filetypes=[('JSON','*.json')])
        if not after:return False
        try:
            result=compare_reports(before,after)
        except (OSError,ValueError,KeyError,TypeError) as exc:
            messagebox.showerror(tr('مقایسه نامعتبر'),tr(str(exc)),parent=self.window)
            return False
        messagebox.showinfo(tr('مقایسهٔ واقعی عملکرد'),
            tr(f"میانگین قبل: {result['before_fps']} FPS\nمیانگین بعد: {result['after_fps']} FPS\n"
            f"تغییر FPS: {result['avg_fps_change_percent']:+.2f}%\n"
            f"تغییر یک درصد پایین: {result['low_1pct_change_percent']:+.2f}%\n"
            f"تغییر زمان فریم P95: {result['p95_frame_ms_change_percent']:+.2f}%\n"
            'هر دو گزارش از یک نقشه، کیفیت و وضوح ثبت شده‌اند.'),parent=self.window)
        return True

    def _candidate(self):
        return OptimizationSettings.from_dict({'lod_enabled':bool(self.lod_enabled.get()),
                  'lod_near_distance':float(self.near_distance.get().strip()),
                  'profile_cpu':bool(self.profile_cpu.get())})

    def save_settings(self):
        try:
            chosen=self._candidate()
            # Only the source config is updated; do not try to rewrite frozen _MEIPASS.
            save_optimization(self.config_path,self.config,chosen)
        except (ValueError,TypeError,OSError) as exc:
            messagebox.showerror(tr('ذخیرهٔ تنظیمات'),tr(str(exc)),parent=self.window)
            return False
        self.settings=chosen
        self.config=dict(self.config,optimization=chosen.to_dict())
        self.info.set('تنظیمات ذخیره شدند. بازی/F7 بعدی تغییر را می‌خواند؛ خروجی EXE تازه نیز آن را دارد.')
        return True

    def reset(self):
        default=OptimizationSettings()
        self.lod_enabled.set(default.lod_enabled)
        self.near_distance.set(str(default.lod_near_distance))
        self.profile_cpu.set(default.profile_cpu)
        self.info.set('مقادیر اولیه انتخاب شدند. برای ثبت، ذخیرهٔ تنظیمات را بزنید.')
