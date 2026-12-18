"""Node-graph authoring for the specific Color Territory match rules.

No free-form Python or shaders: typed built-in events, conditions and actions.
Persian UI labels use Studio's rasterized RTL widgets (not native reversed text).
"""
from __future__ import annotations
from game.ui.language import tr, language
from copy import deepcopy
import tkinter as tk
from tkinter import ttk, messagebox
from game.logic.graph import (VisualGraph, GraphNode, EVENTS, CONDITIONS,
                              ACTIONS, NAMES, MAX_NODES, MAX_LINKS)

BG='#101a2f'; PANEL='#1b2c48'; CANVAS='#0c172b'; INK='#e6f5ff'
MUTED='#9eb9d1'; CYAN='#31d2ee'; GOLD='#e1a94b'
CATEGORIES=(('رویدادها',EVENTS,'#247e9c'),('شرط‌ها',CONDITIONS,'#9b7331'),
            ('عمل‌ها',ACTIONS,'#277c62'))
KIND_TAGS={
 'on_start':'START','on_capture':'CAPTURE','on_grenade':'BLAST','on_time':'TIMER',
 'team_blue':'BLUE?','team_orange':'ORANGE?','health_below':'HP <?',
 'score_at_least':'SCORE >=?', 'time_after':'TIME >=?',
 'heal':'+ HP','shield':'SHIELD','speed':'BOOST','claim_neighbors':'PAINT 4'}

class LogicWindow:
    WIDTH=175; HEIGHT=68
    def __init__(self, studio):
        self.studio=studio
        self.doc=studio.doc
        self.data=VisualGraph.from_dict(self.doc.data.get('visual_logic')).to_dict()
        self.selected=None
        self.link_source=None
        self.drag=None
        self._label_cache={}  # cached ImageTk glyphs; no redraw-time font work
        self.win=tk.Toplevel(studio.root)
        self.win.title(tr('ویرایشگر بصری منطق بازی — Behzad Color Studio'))
        self.win.configure(bg=BG)
        self.win.geometry('1170x760');self.win.minsize(1000,650)
        self.win.transient(studio.root)
        head=tk.Frame(self.win,bg='#263957');head.pack(fill='x')
        studio._label(head,'منطق بصری جنگ قلمرو رنگی',size=15,bold=True,color=CYAN).pack(side='right',padx=15,pady=10)
        studio._label(head,'رویداد ← شرط ← عمل | بدون کدنویسی',color=MUTED).pack(side='left',padx=12)
        main=tk.Frame(self.win,bg=BG);main.pack(fill='both',expand=True,padx=10,pady=8)
        palette=tk.Frame(main,bg=PANEL,width=230);palette.pack(side='left',fill='y',padx=(0,8))
        palette.pack_propagate(False)
        self.enabled=tk.BooleanVar(value=self.data['enabled'])
        enable_img=studio._rtl_icon('فعال‌سازی منطق نقشه',PANEL,INK,size=15)
        active=tk.Checkbutton(palette,image=enable_img,variable=self.enabled,bg=PANEL,
                              activebackground=PANEL,selectcolor='#316683',bd=0)
        active.image=enable_img
        active.pack(anchor=('w' if language() == 'en' else 'e'),padx=10,pady=(13,3))
        for name,kinds,color in CATEGORIES:
            studio._label(palette,name,size=11,bold=True,color=CYAN).pack(anchor=('w' if language() == 'en' else 'e'),padx=12,pady=(8,3))
            for kind in kinds:
                studio._button(palette,NAMES[kind],lambda k=kind:self.add(k),color=color).pack(fill='x',padx=11,pady=2)
        workspace=tk.Frame(main,bg=BG);workspace.pack(side='left',fill='both',expand=True,padx=(0,8))
        self.canvas=tk.Canvas(workspace,bg=CANVAS,highlightthickness=1,highlightbackground='#34506a',
                              width=670,height=550,scrollregion=(0,0,2350,1920))
        xbar=ttk.Scrollbar(workspace,orient='horizontal',command=self.canvas.xview)
        ybar=ttk.Scrollbar(workspace,orient='vertical',command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xbar.set,yscrollcommand=ybar.set)
        ybar.pack(side='right',fill='y');xbar.pack(side='bottom',fill='x')
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Button-1>',self.on_click)
        self.canvas.bind('<B1-Motion>',self.on_drag)
        self.canvas.bind('<ButtonRelease-1>',self.end_drag)
        self.canvas.bind('<MouseWheel>',self.on_wheel)
        control=tk.Frame(main,bg=PANEL,width=213);control.pack(side='right',fill='y')
        control.pack_propagate(False)
        studio._label(control,'تنظیم نود انتخاب‌شده',color=CYAN,size=11,bold=True).pack(anchor=('w' if language() == 'en' else 'e'),padx=11,pady=(12,6))
        self.node_name=tk.StringVar(value='برای ویرایش روی نود کلیک کنید')
        studio._variable_label(control,self.node_name,color=INK,maxchars=36,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=10,pady=5)
        studio._label(control,'مقدار / آستانه / مدت',color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=10,pady=(8,3))
        self.value=tk.Entry(control,bg='#0c1b31',fg=INK,insertbackground=CYAN,
                            justify=('left' if language() == 'en' else 'right'),bd=0,font=('Segoe UI',11))
        self.value.pack(fill='x',padx=10,ipady=5)
        studio._label(control,'تیم دریافت‌کنندهٔ عمل',color=MUTED,size=9).pack(anchor=('w' if language() == 'en' else 'e'),padx=10,pady=(10,3))
        self.team=tk.StringVar(value='Event')
        ttk.Combobox(control,textvariable=self.team,values=('Event','Blue','Orange'),state='readonly').pack(fill='x',padx=10)
        studio._button(control,'ثبت ویژگی نود',self.update_node,color='#336080').pack(fill='x',padx=10,pady=(14,5))
        studio._button(control,'حذف نود',self.delete_node,color='#8c514c').pack(fill='x',padx=10,pady=4)
        studio._button(control,'حذف اتصال‌ها',self.disconnect,color='#825a37').pack(fill='x',padx=10,pady=4)
        studio._button(control,'لغو اتصال',self.cancel_link,color='#3f5878').pack(fill='x',padx=10,pady=4)
        studio._label(control,'خروجی سمت راست را بزنید.\nسپس ورودی سمت چپ نود مقصد\nرا انتخاب کنید.',
                      color=MUTED,size=9).pack(side='bottom',padx=11,pady=15)
        foot=tk.Frame(self.win,bg='#223650');foot.pack(fill='x')
        studio._button(foot,'اعمال به نقشه',self.apply,color='#237d66').pack(side='right',padx=7,pady=7)
        studio._button(foot,'ذخیرهٔ نقشه',self.save,color='#276a90').pack(side='right',padx=4,pady=7)
        studio._button(foot,'بازخوانی',self.reload,color='#584c75').pack(side='right',padx=4,pady=7)
        self.info=tk.StringVar(value='یک نود اضافه کنید؛ خروجی نود را به ورودی نود بعدی متصل کنید.')
        studio._variable_label(foot,self.info,color=MUTED,size=9,maxchars=90).pack(side='left',padx=12)
        self.win.bind('<Delete>',lambda _e:self.delete_node())
        self.win.bind('<Escape>',lambda _e:self.cancel_link())
        self.win.bind('<Control-s>',lambda _e:self.save())
        self.redraw()

    def _node(self,ident):
        return next((n for n in self.data['nodes'] if n['id']==ident),None)

    def _validate(self):
        candidate=deepcopy(self.data)
        candidate['enabled']=bool(self.enabled.get())
        return VisualGraph.from_dict(candidate).to_dict()

    def add(self,kind):
        if len(self.data['nodes'])>=MAX_NODES:
            self.info.set('حداکثر تعداد نودها ۳۲ است.');return
        used={n['id'] for n in self.data['nodes']}
        ident=next(f'n{i}' for i in range(1,1000) if f'n{i}' not in used)
        count=len(self.data['nodes'])
        item=GraphNode(ident,kind,75+180*(count%3),65+105*(count//3),
                       {'on_time':20,'time_after':30,'health_below':50,
                        'score_at_least':10,'heal':15,'shield':4.,'speed':4.,
                        'claim_neighbors':1}.get(kind,0)).to_dict()
        self.data['nodes'].append(item)
        self.selected=ident
        self._select();self.redraw()
        self.info.set('نود افزوده شد؛ با ماوس جابه‌جا کنید و اتصال بسازید.')

    def _select(self):
        node=self._node(self.selected)
        self.node_name.set(NAMES[node['kind']] if node else 'نودی انتخاب نشده است')
        self.value.delete(0,'end')
        if node:
            self.value.insert(0,str(node['value']))
            self.team.set(('Event','Blue','Orange')[node['team']])
        else:self.team.set('Event')

    def update_node(self):
        node=self._node(self.selected)
        if node is None:return
        try:
            candidate=deepcopy(self.data)
            changed=next(item for item in candidate['nodes'] if item['id']==self.selected)
            changed['value']=float(self.value.get().strip())
            changed['team']={'Event':0,'Blue':1,'Orange':2}[self.team.get()]
            VisualGraph.from_dict(candidate)
            self.data=candidate
            self.info.set('ویژگی نود ثبت شد؛ برای ثبت در نقشه «اعمال» را بزنید.')
            self.redraw()
        except (KeyError,ValueError,TypeError) as exc:
            messagebox.showerror(tr('ویژگی نامعتبر نود'),tr(str(exc)),parent=self.win)

    def delete_node(self):
        if not self.selected:return
        self.data['nodes']=[n for n in self.data['nodes'] if n['id']!=self.selected]
        self.data['links']=[edge for edge in self.data['links']
                            if self.selected not in (edge['from'],edge['to'])]
        self.selected=None;self.link_source=None;self._select();self.redraw()

    def disconnect(self):
        if not self.selected:return
        self.data['links']=[edge for edge in self.data['links']
                            if self.selected not in (edge['from'],edge['to'])]
        self.redraw()

    def cancel_link(self):
        self.link_source=None;self.info.set('ساخت اتصال لغو شد.');self.redraw()

    def _connect(self,source,target):
        if source==target:return
        if len(self.data['links'])>=MAX_LINKS:
            self.info.set('حداکثر ۴۸ اتصال مجاز است.');return
        candidate=deepcopy(self.data)
        candidate['links'].append({'from':source,'to':target})
        try:
            VisualGraph.from_dict(candidate)
            self.data=candidate
            self.info.set('اتصال ثبت شد؛ برای اعمال تغییرات به نقشه ذخیره کنید.')
        except ValueError as exc:
            messagebox.showerror(tr('اتصال نامعتبر'),tr(str(exc)),parent=self.win)

    def on_click(self,event):
        x=self.canvas.canvasx(event.x);y=self.canvas.canvasy(event.y)
        tags=self.canvas.gettags('current')
        id_tag=next((tag for tag in tags if tag.startswith('id:')),None)
        port=next((tag for tag in tags if tag in ('port:in','port:out')),None)
        if id_tag:
            ident=id_tag[3:]
            self.selected=ident;self._select()
            if port=='port:out':
                self.link_source=ident
                self.info.set('اکنون ورودی سمت چپ نود مقصد را انتخاب کنید.')
            elif port=='port:in' and self.link_source is not None:
                self._connect(self.link_source,ident);self.link_source=None
            elif not port:
                n=self._node(ident)
                self.drag=(ident,x-n['x'],y-n['y'])
            self.redraw()
        else:
            self.drag=None;self.selected=None;self._select();self.redraw()

    def on_drag(self,event):
        if self.drag is None:return
        ident,ox,oy=self.drag
        node=self._node(ident)
        if node is None:return
        node['x']=max(0,min(2200,int(self.canvas.canvasx(event.x)-ox)))
        node['y']=max(0,min(1800,int(self.canvas.canvasy(event.y)-oy)))
        self.redraw()

    def end_drag(self,_event):self.drag=None
    def on_wheel(self,event):self.canvas.yview_scroll(-1 if event.delta>0 else 1,'units')

    def redraw(self):
        c=self.canvas
        if not c.winfo_exists():return
        c.delete('all')
        for x in range(0,2350,40):c.create_line(x,0,x,1920,fill='#182b43')
        for y in range(0,1920,40):c.create_line(0,y,2350,y,fill='#182b43')
        lookup={item['id']:item for item in self.data['nodes']}
        for edge in self.data['links']:
            a=lookup[edge['from']];b=lookup[edge['to']]
            sx=a['x']+self.WIDTH;sy=a['y']+self.HEIGHT//2
            ex=b['x'];ey=b['y']+self.HEIGHT//2
            mid=(sx+ex)/2
            c.create_line(sx,sy,mid,sy,mid,ey,ex,ey,fill=CYAN,width=2,
                          smooth=True,arrow='last',arrowshape=(9,10,4))
        for item in self.data['nodes']:
            ident=item['id'];kind=item['kind'];x=item['x'];y=item['y']
            fill='#175c72' if kind in EVENTS else '#755522' if kind in CONDITIONS else '#1c6255'
            outline=GOLD if ident==self.selected else '#547b9b'
            tags=(f'id:{ident}',)
            c.create_rectangle(x,y,x+self.WIDTH,y+self.HEIGHT,fill=fill,
                               outline=outline,width=3 if ident==self.selected else 1,tags=tags)
            key=(kind,fill)
            if key not in self._label_cache:
                self._label_cache[key]=self.studio._rtl_icon(NAMES[kind],fill,INK,size=14,bold=True)
            c.create_image(x+self.WIDTH//2,y+18,image=self._label_cache[key],tags=tags)
            c.create_text(x+self.WIDTH//2,y+47,text=f'{ident}   |   {item["value"]:g}',
                          font=('Consolas',10),fill='#d5e6f9',tags=tags)
            if kind not in EVENTS:
                c.create_oval(x-9,y+26,x+9,y+44,fill=GOLD,outline=INK,width=1,
                             tags=(f'id:{ident}','port:in'))
            c.create_oval(x+self.WIDTH-9,y+26,x+self.WIDTH+9,y+44,
                          fill=CYAN if ident!=self.link_source else '#ffffff',outline=INK,
                          width=1,tags=(f'id:{ident}','port:out'))

    def apply(self):
        try:
            candidate=self._validate()
            changed=self.doc.set_visual_logic(candidate)
            self.data=candidate
            self.studio._update_title()
            self.info.set('گراف به نقشه اعمال شد؛ برای ثبت در فایل «ذخیره نقشه» را بزنید.'
                          if changed else 'تغییر جدیدی وجود ندارد.')
            return True
        except (ValueError,TypeError) as exc:
            messagebox.showerror(tr('گراف نامعتبر'),tr(str(exc)),parent=self.win)
            return False

    def save(self):
        if self.apply():self.studio.save()

    def reload(self):
        self.data=VisualGraph.from_dict(self.doc.data.get('visual_logic')).to_dict()
        self.enabled.set(self.data['enabled'])
        self.selected=None;self.link_source=None;self._select();self.redraw()
        self.info.set('گراف ذخیره‌شده از نقشه بازخوانی شد.')
