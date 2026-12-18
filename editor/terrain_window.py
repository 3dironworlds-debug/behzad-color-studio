"""Persian Tk terrain painter for the game's decorative exterior terrain.

Uses LevelDocument's validated undoable brush operations. No Panda3D dependency.
"""
from __future__ import annotations
from game.ui.language import tr, language
import tkinter as tk
from tkinter import messagebox
from game.territory.terrain import (BORDER, ALL_TOOLS, SURFACE_COLORS,
                                    TerrainSettings, exterior_cell)

TOOLS_FA = {
    'raise': 'بالابردن', 'lower': 'پایین‌بردن', 'smooth': 'هموارسازی',
    'flatten': 'صاف‌کردن', 'reset': 'بازنشانی', 'grass': 'چمن',
    'rock': 'سنگ', 'sand': 'شن', 'road': 'جاده', 'water': 'آب / رود',
}


def _shade(rgb, h):
    base = tuple(int(rgb[i:i+2],16) for i in (1,3,5))
    factor = max(.66,min(1.25,1.+h*.09))
    return '#%02x%02x%02x' % tuple(min(255,round(a*factor)) for a in base)


class TerrainWindow:
    CELL = 24

    def __init__(self, studio):
        self.studio=studio
        self.doc=studio.doc
        self.win=tk.Toplevel(studio.root)
        self.win.title(tr('زمین‌سازی اختصاصی — Behzad Color Studio'))
        self.win.configure(bg='#11192e')
        self.win.geometry('1110x745')
        self.win.minsize(870,600)
        self.win.transient(studio.root)
        self.tool='raise'
        self.radius=tk.IntVar(value=1)
        self.strength=tk.DoubleVar(value=.65)
        self.enabled=tk.BooleanVar(value=TerrainSettings.from_dict(
            self.doc.data.get('terrain'),self.doc.data['width'],self.doc.data['height']).enabled)
        self.info=tk.StringVar(value='برای طراحی روی خانه‌های اطراف میدان کلیک کنید.')
        self.last=None
        title=tk.Frame(self.win,bg='#22314f')
        title.pack(fill='x')
        studio._label(title,'ویرایش زمین‌های پیرامونی — بدون تغییر میدان بازی',size=15,bold=True).pack(side='right',padx=17,pady=12)
        studio._label(title,'ارتفاع، ساحل، تپه، جاده و رود',color='#b5d5ed').pack(side='left',padx=15)
        area=tk.Frame(self.win,bg='#11192e')
        area.pack(fill='both',expand=True,padx=10,pady=8)
        panel=tk.Frame(area,bg='#192640',width=240)
        panel.pack(side='right',fill='y',padx=(8,0))
        panel.pack_propagate(False)
        studio._label(panel,'ابزار زمین',color='#19c9f3',size=12,bold=True).pack(pady=(16,10))
        self.buttons={}
        for i in range(0,len(ALL_TOOLS),2):
            row=tk.Frame(panel,bg='#192640');row.pack(fill='x',padx=8,pady=4)
            for tool in ALL_TOOLS[i:i+2]:
                widget=studio._button(row,TOOLS_FA[tool],lambda t=tool:self.select_tool(t),
                                      width=11,color='#22314f')
                widget.pack(side='right',padx=3)
                self.buttons[tool]=widget
        studio._label(panel,'شعاع قلم‌مو (۰ تا ۳ خانه)',color='#a8bddb').pack(pady=(23,4))
        tk.Scale(panel,from_=0,to=3,variable=self.radius,orient='horizontal',resolution=1,
                 bg='#192640',fg='#eaf4ff',troughcolor='#304a65',highlightthickness=0,
                 length=195).pack()
        studio._label(panel,'قدرت قلم‌مو',color='#a8bddb').pack(pady=(16,4))
        tk.Scale(panel,from_=.05,to=1.5,variable=self.strength,orient='horizontal',
                 resolution=.05,bg='#192640',fg='#eaf4ff',troughcolor='#304a65',
                 highlightthickness=0,length=195).pack()
        studio._button(panel,'فعال / غیرفعال کردن زمین',self.toggle_enabled,
                       color='#3c526c').pack(fill='x',padx=13,pady=(16,8))
        studio._button(panel,'ذخیره نقشه',self.save,color='#247c67').pack(fill='x',padx=13,pady=5)
        studio._button(panel,'بازگشت یک تغییر',self.undo).pack(fill='x',padx=13,pady=5)
        studio._button(panel,'انجام مجدد',self.redo).pack(fill='x',padx=13,pady=5)
        studio._label(panel,'زمین فقط بیرون از محدودهٔ کاشی‌های\nقابل تصرف و مستقل از برخوردهاست.',
                      color='#a8bddb',wraplength=210,justify=('left' if language() == 'en' else 'right')).pack(padx=12,pady=12)
        wrapper=tk.Frame(area,bg='#111a30')
        wrapper.pack(side='left',fill='both',expand=True)
        self.canvas=tk.Canvas(wrapper,background='#10192d',highlightthickness=0)
        xs=tk.Scrollbar(wrapper,orient='horizontal',command=self.canvas.xview)
        ys=tk.Scrollbar(wrapper,orient='vertical',command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set,yscrollcommand=ys.set)
        ys.pack(side='right',fill='y');xs.pack(side='bottom',fill='x')
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Button-1>',self._mouse)
        self.canvas.bind('<B1-Motion>',self._mouse)
        self.canvas.bind('<ButtonRelease-1>',lambda e:setattr(self,'last',None))
        studio._variable_label(self.win,self.info,color='#f5d49d',maxchars=115).pack(pady=8)
        self.select_tool('raise')
        self.redraw()
        self.win.bind('<Control-s>',lambda event:self.save())
        self.win.bind('<Control-z>',lambda event:self.undo())
        self.win.bind('<Control-y>',lambda event:self.redo())

    def select_tool(self,tool):
        self.tool=tool
        for key,widget in self.buttons.items():
            widget.configure(bg='#196b81' if key==tool else '#22314f')
        self.info.set('ابزار انتخابی: '+TOOLS_FA[tool])

    def _mouse(self,event):
        x=int(self.canvas.canvasx(event.x)//self.CELL)-BORDER
        y=int(self.canvas.canvasy(event.y)//self.CELL)-BORDER
        if (x,y)==self.last:return
        self.last=(x,y)
        if not exterior_cell(x,y,self.doc.data['width'],self.doc.data['height']):return
        try:
            if self.doc.terrain_brush(x,y,self.tool,self.radius.get(),self.strength.get()):
                self.enabled.set(True)
                self.redraw()
                self.studio.status.set('تغییرات زمین ثبت شد؛ نقشه را ذخیره کنید.')
                self.info.set(f'زمین: X={x}, Y={y} | {TOOLS_FA[self.tool]}')
        except (ValueError,OSError) as exc:
            self.info.set('خطا: '+str(exc))

    def redraw(self):
        self.canvas.delete('all')
        w,h=self.doc.data['width'],self.doc.data['height']
        c=self.CELL
        full_w,full_h=(w+2*BORDER)*c,(h+2*BORDER)*c
        self.canvas.configure(scrollregion=(0,0,full_w+2,full_h+2))
        lookup=TerrainSettings.from_dict(self.doc.data.get('terrain'),w,h).lookup()
        self.canvas.create_rectangle(BORDER*c,BORDER*c,(BORDER+w)*c,(BORDER+h)*c,
                                     fill='#1d3751',outline='#59b5cd',width=2)
        for row in range(-BORDER,h+BORDER):
            for col in range(-BORDER,w+BORDER):
                if not exterior_cell(col,row,w,h):continue
                from game.territory.terrain import TerrainCell
                terrain=lookup.get((col,row),TerrainCell(col,row))
                rgb=SURFACE_COLORS[terrain.surface]
                x0,y0=(col+BORDER)*c,(row+BORDER)*c
                self.canvas.create_rectangle(x0,y0,x0+c,y0+c,
                    fill=_shade(rgb,terrain.height),outline='#294258',width=1)
                if abs(terrain.height)>.02:
                    self.canvas.create_text(x0+c/2,y0+c/2,text=f'{terrain.height:+.1f}',
                                            fill='#fff5ce',font=('Segoe UI',8,'bold'))
        self.canvas.create_text((BORDER+w/2)*c,(BORDER+h/2)*c,
                                text='PLAYABLE ARENA',fill='#74c6e1',font=('Segoe UI',14,'bold'))

    def toggle_enabled(self):
        try:
            enabled=not TerrainSettings.from_dict(self.doc.data.get('terrain'),
                       self.doc.data['width'],self.doc.data['height']).enabled
            self.doc.set_terrain_enabled(enabled)
            self.enabled.set(enabled)
            self.info.set('زمین سه‌بعدی '+('فعال شد' if enabled else 'غیرفعال شد'))
            self.studio.status.set('تنظیمات نمایش زمین تغییر کرد؛ نقشه را ذخیره کنید.')
        except ValueError as exc:messagebox.showerror(tr('زمین‌سازی'),tr(str(exc)),parent=self.win)

    def undo(self):
        if self.doc.undo():self.redraw();self.info.set('تغییر قبلی بازگردانده شد')

    def redo(self):
        if self.doc.redo():self.redraw();self.info.set('تغییر مجدداً اعمال شد')

    def save(self):
        try:
            if self.studio.save():
                self.info.set('زمین و سایر تغییرات نقشه ذخیره شدند.')
        except (OSError,ValueError) as exc:
            messagebox.showerror(tr('ذخیرهٔ زمین'),tr(str(exc)),parent=self.win)
