"""Persian, game-specific rigid-prop authoring. No generic engine or shader editor."""
from __future__ import annotations
from game.ui.language import tr, language
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, messagebox
from game.physics.world import PhysicsSettings, MAX_BODIES

BG='#11192e';PANEL='#192640';INK='#eaf4ff';MUTED='#a8bddb';ACCENT='#19c9f3'

class PhysicsWindow:
    CELL=37
    def __init__(self,studio):
        self.studio=studio
        self.doc=studio.doc
        self.data=PhysicsSettings.from_dict(self.doc.data.get('physics'),
            self.doc.data['width'],self.doc.data['height'],
            tuple(map(tuple,self.doc.data.get('blocked',[]))),
            tuple(map(tuple,self.doc.data['spawns']))).to_dict()
        self.index=None
        self.window=tk.Toplevel(studio.root)
        self.window.title(tr('فیزیک اجسام سه‌بعدی — Behzad Color Studio'))
        self.window.configure(bg=BG)
        self.window.geometry('1020x720')
        self.window.minsize(860,650)
        self.window.transient(studio.root)
        top=tk.Frame(self.window,bg='#22314f');top.pack(fill='x')
        studio._label(top,'فیزیک سه‌بعدی اجسام محیط',size=16,bold=True).pack(side='right',padx=18,pady=11)
        studio._label(top,'جاذبه، برخورد، جهش و تخریب کنترل‌شده',color=MUTED).pack(side='left',padx=16)
        row=tk.Frame(self.window,bg=BG);row.pack(fill='both',expand=True,padx=12,pady=9)
        main=tk.Frame(row,bg='#111d33');main.pack(side='left',fill='both',expand=True,padx=(0,10))
        self.canvas=tk.Canvas(main,bg='#0e192c',highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Button-1>',self._click)
        controls=tk.Frame(row,bg=PANEL,width=315);controls.pack(side='right',fill='y')
        controls.pack_propagate(False)
        studio._label(controls,'پارامترهای جهان',color=ACCENT,size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=13,pady=(11,5))
        self.enabled=tk.BooleanVar(value=self.data['enabled'])
        self._check(controls,'فعال‌سازی اجسام فیزیکی',self.enabled).pack(anchor=('w' if language() == 'en' else 'e'),padx=14)
        self.gravity=self._field(controls,'جاذبه (1 تا 25)',self.data['gravity'])
        self.drag=self._field(controls,'مقاومت هوا (0 تا 3)',self.data['drag'])
        studio._label(controls,'نوع جسم جدید',color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'),padx=13,pady=(9,2))
        self.kind=tk.StringVar(value='crate')
        combo=ttk.Combobox(controls,values=['crate','sphere'],textvariable=self.kind,state='readonly',width=18)
        combo.pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(0,7))
        studio._label(controls,'جسم انتخاب‌شده',color=ACCENT,size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=13,pady=(5,1))
        self.height=self._field(controls,'ارتفاع رهاسازی (0.8 تا 6)',2.4)
        self.mass=self._field(controls,'جرم جسم (0.2 تا 12)',1.)
        self.bounce=self._field(controls,'ضریب جهش (0 تا 0.9)',.38)
        rowvel=tk.Frame(controls,bg=PANEL);rowvel.pack(fill='x',padx=10)
        self.vx=self._field(rowvel,'سرعت X',0.,side='left')
        self.vy=self._field(rowvel,'سرعت Y',0.,side='right')
        self.destructible=tk.BooleanVar(value=True)
        self._check(controls,'شکستنی در انفجار بمب',self.destructible).pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(5,1))
        button_row=tk.Frame(controls,bg=PANEL);button_row.pack(fill='x',padx=9,pady=(8,5))
        studio._button(button_row,'ثبت تنظیم جسم',self._update_body,color='#345e83').pack(side='right',padx=2)
        studio._button(button_row,'حذف جسم',self._remove_body,color='#925044').pack(side='left',padx=2)
        footer=tk.Frame(self.window,bg='#182741');footer.pack(fill='x',side='bottom')
        studio._button(footer,'اعمال به نقشه',self.apply,color='#247c67').pack(side='right',padx=9,pady=8)
        studio._button(footer,'ذخیره نقشه',self.save,color='#246789').pack(side='right',padx=4,pady=8)
        studio._button(footer,'بازنشانی',self.reset,color='#694a4a').pack(side='right',padx=4,pady=8)
        self.info=tk.StringVar(value='برای ساخت جسم، خانهٔ خالی را انتخاب کنید. برای ویرایش، روی جسم کلیک کنید.')
        studio._variable_label(footer,self.info,color=MUTED,maxchars=88,size=9).pack(side='left',padx=12)
        self.canvas.bind('<Configure>',lambda e:self.redraw())
        self.window.bind('<Control-s>',lambda e:self.save())
        self.redraw()

    def _check(self,parent,label,var):
        img=self.studio._rtl_icon(label,PANEL,INK,size=14)
        b=tk.Checkbutton(parent,variable=var,image=img,bg=PANEL,activebackground=PANEL,
                         selectcolor='#294761',highlightthickness=0,bd=0)
        b.image=img
        return b

    def _field(self,parent,label,value,side=None):
        group=tk.Frame(parent,bg=PANEL)
        group.pack(side=side,fill='x',expand=True,padx=13,pady=2) if side else group.pack(fill='x',padx=13,pady=2)
        self.studio._label(group,label,color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'))
        entry=tk.Entry(group,bg='#102039',fg=INK,insertbackground=ACCENT,bd=0,
                       justify=('left' if language() == 'en' else 'right'),font=('Segoe UI',11),width=11)
        entry.insert(0,str(value));entry.pack(fill='x',ipady=3)
        return entry

    def _set(self,entry,value):
        entry.delete(0,'end');entry.insert(0,str(value))

    def _selected_body(self):
        return self.data['bodies'][self.index] if self.index is not None else None

    def _load_body(self):
        b=self._selected_body()
        if b is None:return
        self.kind.set(b['kind'])
        for name in ('height','mass','bounce','vx','vy'):
            self._set(getattr(self,name),b[name])
        self.destructible.set(b['destructible'])
        self.info.set(f"جسم در ستون {b['x']+1}، ردیف {b['y']+1} انتخاب شد")

    def _click(self,event):
        w,h=self.doc.data['width'],self.doc.data['height']
        sz=self.CELL
        ox=(self.canvas.winfo_width()-w*sz)/2
        oy=(self.canvas.winfo_height()-h*sz)/2
        x=int((event.x-ox)//sz);y=int((event.y-oy)//sz)
        if not (0<=x<w and 0<=y<h):return
        for i,b in enumerate(self.data['bodies']):
            if b['x']==x and b['y']==y:
                self.index=i;self._load_body();self.redraw();return
        if (x,y) in tuple(map(tuple,self.doc.data['blocked'])) or (x,y) in tuple(map(tuple,self.doc.data['spawns'])):
            self.info.set('اینجا مانع یا محل شروع بازیکن است.');return
        if len(self.data['bodies'])>=MAX_BODIES:
            self.info.set('حداکثر تعداد اجسام فیزیکی ۱۶ است.');return
        self.data['bodies'].append(dict(x=x,y=y,kind=self.kind.get(),height=2.4,
                        mass=1.,bounce=.38,destructible=True,vx=0.,vy=0.))
        self.index=len(self.data['bodies'])-1
        self._load_body();self.redraw()

    def _update_body(self):
        if self.index is None:
            self.info.set('ابتدا یک جسم از میدان انتخاب کنید.');return
        try:
            b=dict(self.data['bodies'][self.index])
            for name in ('height','mass','bounce','vx','vy'):
                b[name]=float(getattr(self,name).get().strip())
            b['destructible']=self.destructible.get();b['kind']=self.kind.get()
            candidate=deepcopy(self.data)
            candidate['bodies'][self.index]=b
            PhysicsSettings.from_dict(candidate,self.doc.data['width'],self.doc.data['height'],
                tuple(map(tuple,self.doc.data['blocked'])),tuple(map(tuple,self.doc.data['spawns'])))
            self.data=candidate
            self.info.set('ویژگی جسم ثبت شد؛ برای اعمال به نقشه دکمهٔ پایین را بزنید.')
            self.redraw()
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('خطای پارامترهای فیزیک'),tr(str(exc)),parent=self.window)

    def _remove_body(self):
        if self.index is None:return
        self.data['bodies'].pop(self.index);self.index=None;self.redraw()
        self.info.set('جسم حذف شد؛ برای ذخیره به نقشه اعمال کنید.')

    def _commit(self):
        candidate=deepcopy(self.data)
        candidate['enabled']=self.enabled.get()
        candidate['gravity']=float(self.gravity.get().strip())
        candidate['drag']=float(self.drag.get().strip())
        result=self.doc.set_physics(candidate)
        self.data=candidate
        self.studio._draw()
        self.studio._update_title()
        self.info.set('تنظیمات فیزیک به نقشه اعمال شدند.' if result else 'بدون تغییر جدید.')
        return True

    def apply(self):
        try:self._commit()
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('خطای فیزیک'),tr(str(exc)),parent=self.window)

    def save(self):
        try:
            self._commit()
            self.studio.save()
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('خطای فیزیک'),tr(str(exc)),parent=self.window)

    def reset(self):
        self.data=PhysicsSettings().to_dict()
        self.index=None
        self.enabled.set(False);self._set(self.gravity,9.8);self._set(self.drag,.16)
        self.info.set('تنظیمات اولیه بازیابی شدند؛ برای اعمال به نقشه ذخیره کنید.')
        self.redraw()

    def redraw(self):
        c=self.canvas
        if not c.winfo_exists():return
        c.delete('all')
        w,h=self.doc.data['width'],self.doc.data['height'];sz=self.CELL
        ox=(c.winfo_width()-w*sz)/2;oy=(c.winfo_height()-h*sz)/2
        obstacles=set(map(tuple,self.doc.data.get('blocked',[])))
        spawns=set(map(tuple,self.doc.data['spawns']))
        for row in range(h):
            for col in range(w):
                x=ox+col*sz;y=oy+row*sz
                fill='#303d54' if (col,row) in obstacles else '#152c46'
                if (col,row) in spawns:fill='#227a8e'
                c.create_rectangle(x,y,x+sz-2,y+sz-2,fill=fill,outline='#3a526c')
        for i,b in enumerate(self.data['bodies']):
            x=ox+(b['x']+.5)*sz;y=oy+(b['y']+.5)*sz
            color='#f8b34a' if i==self.index else '#65c8ed'
            if b['kind']=='sphere':
                c.create_oval(x-13,y-13,x+13,y+13,fill=color,outline='#ffffff',width=2)
            else:
                c.create_rectangle(x-13,y-13,x+13,y+13,fill=color,outline='#ffffff',width=2)
            c.create_text(x,y,text=str(i+1),fill='#132137',font=('Segoe UI',10,'bold'))
        c.create_text(c.winfo_width()/2,21,text='PHYSICS  •  CLICK A CELL TO PLACE OR SELECT',
                      fill='#9bcadd',font=('Segoe UI',10,'bold'))
