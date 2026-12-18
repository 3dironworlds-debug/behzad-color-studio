"""Persian, map-specific opponent authoring: strategies and patrol routes.

A bounded native Tk panel with Studio's proven image-rendered Persian labels.
The canvas is an editor only. It never changes player/AI physics or the network
session directly; all changes go through LevelDocument's atomic validation.
"""
from __future__ import annotations
from game.ui.language import tr, language
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, messagebox
from game.ai.settings import AISettings, BEHAVIORS, BEHAVIOR_NAMES, MAX_WAYPOINTS
from game.ai.opponent import TerritoryBot
from game.core.state import ArenaSpec, Match

BG='#111a30'; PANEL='#1b2a45'; PANEL2='#223956'; INK='#eaf5ff'
MUTED='#a7c0d8'; CYAN='#36d4ef'; ORANGE='#ffad51'

class AIWindow:
    """Per-map strategy tuning without replacing the existing bot engine."""
    def __init__(self,studio):
        self.studio=studio
        self.doc=studio.doc
        self.data=deepcopy(self.doc.data.get('ai_settings',AISettings().to_dict()))
        self.window=tk.Toplevel(studio.root)
        self.window.title(tr('ویرایشگر هوش مصنوعی | جنگ قلمرو رنگی بهزاد'))
        self.window.geometry('1000x720')
        self.window.minsize(825,630)
        self.window.configure(bg=BG)
        self.window.transient(studio.root)
        self.enabled=tk.BooleanVar(value=self.data['enabled'])
        self.powers=tk.BooleanVar(value=self.data['use_powers'])
        self.behavior=tk.StringVar(value=self.data['behavior'])
        self.info=tk.StringVar(value='مسیر گشت را با کلیک روی خانه‌های آزاد به‌ترتیب تعیین کنید.')
        header=tk.Frame(self.window,bg='#0d1b32');header.pack(fill='x')
        studio._label(header,'ویرایشگر هوش مصنوعی حریف',color=CYAN,size=16,bold=True).pack(side='right',padx=19,pady=13)
        studio._label(header,'فقط مسابقه با رایانه | بدون تغییر LAN',color=MUTED,size=10).pack(side='left',padx=16)
        footer=tk.Frame(self.window,bg=PANEL2);footer.pack(side='bottom',fill='x')
        studio._button(footer,'اعمال به نقشه',self.apply,color='#277b67').pack(side='right',padx=5,pady=7)
        studio._button(footer,'ذخیره نقشه',self.save,color='#266891').pack(side='right',padx=5,pady=7)
        studio._button(footer,'پیش‌فرض',self.reset,color='#735051').pack(side='right',padx=5,pady=7)
        studio._variable_label(footer,self.info,color=MUTED,size=9,maxchars=72).pack(side='left',padx=10)
        body=tk.PanedWindow(self.window,orient='horizontal',bg=BG,bd=0,sashwidth=5)
        body.pack(fill='both',expand=True,padx=11,pady=9)
        visual=tk.Frame(body,bg=PANEL);body.add(visual,minsize=380,stretch='always')
        tools=tk.Frame(body,bg=PANEL,width=360);body.add(tools,minsize=328)
        studio._label(visual,'نقشهٔ مسیر‌یابی و نقاط گشت',color=INK,size=12,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=(12,5))
        self.canvas=tk.Canvas(visual,bg='#0c172a',highlightthickness=0,bd=0,cursor='crosshair')
        self.canvas.pack(fill='both',expand=True,padx=11,pady=8)
        studio._label(visual,'آبی: بازیکن | نارنجی: هوش مصنوعی | اعداد: ترتیب گشت',color=MUTED,size=9).pack(pady=(1,9))
        scroll=tk.Canvas(tools,bg=PANEL,highlightthickness=0,bd=0)
        scrollbar=ttk.Scrollbar(tools,orient='vertical',command=scroll.yview)
        scrollbar.pack(side='right',fill='y')
        scroll.pack(side='left',fill='both',expand=True)
        scroll.configure(yscrollcommand=scrollbar.set)
        controls=tk.Frame(scroll,bg=PANEL)
        win=scroll.create_window((0,0),window=controls,anchor='nw')
        controls.bind('<Configure>',lambda e:scroll.configure(scrollregion=scroll.bbox('all')))
        scroll.bind('<Configure>',lambda e:scroll.itemconfigure(win,width=e.width))
        studio._label(controls,'رفتار رقیب',color=CYAN,size=13,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(12,4))
        self._check(controls,'فعال‌سازی تنظیمات ویژهٔ این نقشه',self.enabled).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=3)
        studio._label(controls,'انتخاب راهبرد',color=MUTED).pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(8,2))
        styles=tk.Frame(controls,bg=PANEL);styles.pack(fill='x',padx=12)
        for mode in BEHAVIORS:
            # Latin-free option labels, drawn by the same verified Persian rasterizer.
            button=studio._button(styles,BEHAVIOR_NAMES[mode],lambda key=mode:self.choose(key),color=PANEL2)
            button.pack(side='right',padx=2,pady=3)
        self.current_style=tk.Label(controls,bg=PANEL)
        self.current_style.pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=4)
        self._fields={}
        for key,caption in (
            ('replan_seconds','فاصلهٔ تصمیم‌گیری (ثانیه، ۰٫۱ تا ۳)'),
            ('chase_factor','تمایل به تعقیب (۰ تا ۳)'),
            ('prefer_special','تمایل به قدرت‌ها و خانه‌های ویژه (۰ تا ۴)'),
            ('retreat_health','آستانهٔ عقب‌نشینی با جان کم (۰ تا ۱۰۰)')):
            studio._label(controls,caption,color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=(6,1))
            entry=tk.Entry(controls,bg='#101d34',fg=INK,insertbackground=CYAN,bd=0,
                           justify=('left' if language() == 'en' else 'right'),font=('Segoe UI',11))
            entry.pack(fill='x',padx=15,ipady=5)
            self._fields[key]=entry
        self._check(controls,'استفاده از بمب و قدرت‌های ویژه',self.powers).pack(anchor=('w' if language() == 'en' else 'e'),padx=15,pady=(8,3))
        studio._label(controls,'نقاط گشت (حداکثر ۱۶ نقطه)',color=CYAN,size=11,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=14,pady=(11,3))
        self.points=tk.Listbox(controls,height=5,bg='#102039',fg=INK,
                               selectbackground='#27678b',bd=0,highlightthickness=0,
                               font=('Segoe UI',10))
        self.points.pack(fill='x',padx=15,pady=3)
        row=tk.Frame(controls,bg=PANEL);row.pack(fill='x',padx=10,pady=3)
        studio._button(row,'حذف نقطه',self.remove_point,color='#86524e').pack(side='right',padx=2)
        studio._button(row,'بالا',lambda:self.move_point(-1),color=PANEL2).pack(side='right',padx=2)
        studio._button(row,'پایین',lambda:self.move_point(1),color=PANEL2).pack(side='right',padx=2)
        row2=tk.Frame(controls,bg=PANEL);row2.pack(fill='x',padx=10,pady=4)
        studio._button(row2,'پاک‌کردن مسیر',self.clear_points,color='#875149').pack(side='right',padx=2)
        studio._button(row2,'بررسی مسیر',self.check_route,color='#266584').pack(side='right',padx=2)
        studio._label(controls,'دشواری کلی (آسان، معمولی، سخت) همچنان در لابی انتخاب می‌شود.',
                      color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(8,18))
        self.canvas.bind('<Button-1>',self.on_canvas_click)
        self.canvas.bind('<Configure>',lambda e:self.redraw())
        self._load()
        self.window.bind('<Control-s>',lambda e:self.save())
        self.window.bind('<Escape>',lambda e:self.window.destroy())

    def _check(self,parent,title,variable):
        image=self.studio._rtl_icon(title,PANEL,INK,size=14)
        widget=tk.Checkbutton(parent,image=image,variable=variable,bg=PANEL,
                               selectcolor=PANEL2,activebackground=PANEL,bd=0)
        widget.image=image
        return widget

    def _load(self):
        for key,entry in self._fields.items():
            entry.delete(0,'end');entry.insert(0,str(self.data[key]))
        self.enabled.set(self.data['enabled']);self.powers.set(self.data['use_powers'])
        self.behavior.set(self.data['behavior']);self._update_mode()
        self.refresh_points();self.redraw()

    def _update_mode(self):
        # Image label is updated by creating a fresh image (avoid relying on Tk shaping).
        text='راهبرد انتخاب‌شده: '+BEHAVIOR_NAMES[self.behavior.get()]
        icon=self.studio._rtl_icon(text,PANEL,CYAN,size=15)
        self.current_style.configure(image=icon);self.current_style.image=icon

    def choose(self,mode):
        self.behavior.set(mode);self._update_mode()
        self.info.set('راهبرد انتخاب شد؛ برای ذخیره دکمهٔ اعمال را بزنید.')

    def _scale(self):
        width,height=self.doc.data['width'],self.doc.data['height']
        cw,ch=max(320,self.canvas.winfo_width()),max(280,self.canvas.winfo_height())
        size=min((cw-35)/width,(ch-35)/height,35)
        ox=(cw-size*width)/2;oy=(ch-size*height)/2
        return ox,oy,size

    def on_canvas_click(self,event):
        ox,oy,size=self._scale()
        x=int((event.x-ox)//size);y=int((event.y-oy)//size)
        width,height=self.doc.data['width'],self.doc.data['height']
        if not(0<=x<width and 0<=y<height):return
        if (x,y) in set(map(tuple,self.doc.data['blocked'])):
            self.info.set('نقطهٔ گشت روی مانع قابل ثبت نیست.');return
        points=self.data['waypoints']
        if [x,y] in points:
            self.info.set('این نقطه قبلاً به مسیر اضافه شده است.');return
        if len(points)>=MAX_WAYPOINTS:
            self.info.set('حداکثر شانزده نقطه مجاز است.');return
        points.append([x,y]);self.refresh_points();self.redraw()
        self.info.set('نقطهٔ جدید به انتهای مسیر گشت اضافه شد.')

    def refresh_points(self):
        self.points.delete(0,'end')
        for idx,(x,y) in enumerate(self.data['waypoints'],1):
            self.points.insert('end',f'{idx:02d}   X={x}   Y={y}')

    def remove_point(self):
        selected=self.points.curselection()
        if not selected:return
        self.data['waypoints'].pop(selected[0]);self.refresh_points();self.redraw()

    def move_point(self,direction):
        chosen=self.points.curselection()
        if not chosen:return
        current=chosen[0];target=current+direction
        if 0<=target<len(self.data['waypoints']):
            points=self.data['waypoints']
            points[current],points[target]=points[target],points[current]
            self.refresh_points();self.points.selection_set(target);self.redraw()

    def clear_points(self):
        self.data['waypoints']=[];self.refresh_points();self.redraw()

    def _route(self):
        """Preview traversable shortest paths, not simulated game outcomes."""
        spec=ArenaSpec.from_dict({**self.doc.data,'ai_settings':AISettings().to_dict()})
        match=Match(spec)
        bot=TerritoryBot('normal',player=2)
        waypoints=[tuple(p) for p in self.data['waypoints']]
        if not waypoints:return []
        locations=[spec.spawns[1]]+waypoints
        if len(waypoints)>1:locations.append(waypoints[0])
        routes=[]
        for a,b in zip(locations,locations[1:]):
            candidates=bot._paths(match,a)
            if b not in candidates:return []
            routes.extend(candidates[b][1:])
        return routes

    def check_route(self):
        try:
            route=self._route()
            if self.data['waypoints'] and not route:
                self.info.set('مسیر میان برخی نقاط با موانع قطع شده است.')
            else:
                self.info.set('مسیر کوتاه از خانه‌های قابل عبور بررسی شد؛ '+str(len(route))+' گام.')
            self.redraw()
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('خطای مسیر'),tr(str(exc)),parent=self.window)

    def redraw(self):
        if not self.canvas.winfo_exists():return
        c=self.canvas;c.delete('all')
        ox,oy,size=self._scale();w=self.doc.data['width'];h=self.doc.data['height']
        blocked=set(map(tuple,self.doc.data['blocked']))
        for y in range(h):
            for x in range(w):
                left=ox+x*size;top=oy+y*size
                fill='#34425c' if (x,y) in blocked else ('#263a52' if (x+y)%2 else '#20314b')
                c.create_rectangle(left,top,left+size-1,top+size-1,fill=fill,outline='#36506d')
        def center(x,y):return ox+(x+.5)*size,oy+(y+.5)*size
        for color,pos in (('#38c9ff',self.doc.data['spawns'][0]),
                          (ORANGE,self.doc.data['spawns'][1])):
            x,y=center(*pos);r=max(5,size*.26)
            c.create_oval(x-r,y-r,x+r,y+r,fill=color,outline='#f1f8ff',width=1)
        points=[tuple(pt) for pt in self.data['waypoints']]
        if points:
            origin=tuple(self.doc.data['spawns'][1]);line=[origin]+points
            if len(points)>1:line.append(points[0])
            try:
                spec=ArenaSpec.from_dict({**self.doc.data,'ai_settings':AISettings().to_dict()})
                match=Match(spec);bot=TerritoryBot('normal',2)
                for first,last in zip(line,line[1:]):
                    route=bot._paths(match,first).get(last)
                    if route:
                        xy=[v for cell in route for v in center(*cell)]
                        c.create_line(*xy,fill='#63dfb2',width=2,dash=(5,3))
                    else:
                        c.create_line(*center(*first),*center(*last),fill='#ed6969',width=2,dash=(3,2))
            except (ValueError,TypeError):pass
        for index,(x,y) in enumerate(points,1):
            cx,cy=center(x,y);r=max(7,size*.29)
            c.create_oval(cx-r,cy-r,cx+r,cy+r,fill='#5c3c91',outline=CYAN,width=2)
            c.create_text(cx,cy,text=str(index),font=('Segoe UI',max(9,int(size*.34)),'bold'),fill='white')

    def _candidate(self):
        data=deepcopy(self.data)
        data['enabled']=self.enabled.get();data['use_powers']=self.powers.get()
        data['behavior']=self.behavior.get()
        for key in ('replan_seconds','chase_factor','prefer_special'):
            data[key]=float(self._fields[key].get().strip())
        health=self._fields['retreat_health'].get().strip()
        if not health or not health.isdecimal():raise ValueError('Invalid retreat health')
        data['retreat_health']=int(health)
        return AISettings.from_dict(data,self.doc.data['width'],self.doc.data['height'],
                                   self.doc.data['blocked']).to_dict()

    def _commit(self):
        data=self._candidate()
        changed=self.doc.set_ai_settings(data)
        self.data=deepcopy(data)
        self.studio._draw();self.studio._update_title()
        self.info.set('تنظیمات هوش مصنوعی اعمال شدند.' if changed else 'بدون تغییر جدید.')
        return changed

    def apply(self):
        try:self._commit()
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('خطای تنظیمات هوش مصنوعی'),tr(str(exc)),parent=self.window)

    def save(self):
        try:
            self._commit();self.studio.save()
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('خطای تنظیمات هوش مصنوعی'),tr(str(exc)),parent=self.window)

    def reset(self):
        self.data=AISettings().to_dict();self._load()
        self.info.set('تنظیمات اولیه بازگردانده شدند؛ برای ثبت، اعمال را بزنید.')
