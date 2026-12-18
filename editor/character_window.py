"""Persian game-specific character / skeletal animation authoring window.

Image-rendered Persian UI uses Studio's existing safe RTL path.  Tk receives
logical-order text only in OS dialog titles and native fields are numeric/Latin.
This editor does NOT alter the mesh, UVs, textures or authored bone keyframes.
"""
from __future__ import annotations
from game.ui.language import tr, language

import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

from game.player.character_authoring import (
    CLIPS,DEFAULTS,NUMBERS,ORIGINAL_MODELS,TEAM_NAMES,TRANSITIONS,
    import_glb,imported_models,read_character,reset_character,save_character,
    validate_glb,
)

BG='#101a2f';PANEL='#1c2b45';INK='#eaf2ff';MUTED='#b1c7df'
FIELD='#243855'
FIELDS=(
 ('scale','مقیاس مدل'),('forward_offset','جهت روبه‌جلو (درجه)'),
 ('z_offset','ارتفاع نمایش'),('walk_cadence','سرعت اجرای راه‌رفتن'),
 ('walk_fade_in','ورود به انیمیشن راه‌رفتن (ثانیه)'),
 ('walk_fade_out','خروج از راه‌رفتن (ثانیه)'),
 ('hit_fade_in','ورود به واکنش ضربه (ثانیه)'),
 ('hit_fade_out','خروج از واکنش ضربه (ثانیه)'),
)
CLIP_TITLES={'idle':'Idle','run':'Walk','sprint':'Sprint','hit':'Hit',
             'knockback':'Knockback','victory':'Victory','defeat':'Defeat'}

class CharacterWindow:
    def __init__(self,studio):
        self.studio=studio
        from editor.studio import ROOT
        self.base=ROOT/'assets/models/robots' 
        # For PyInstaller ROOT is the unpacked resource directory.  It is
        # intentionally not mutated: projects with read-only bundled assets
        # are edited from RUN_EDITOR.bat (source tree) instead.
        self.team=1
        self.pending_model=None
        self.win=tk.Toplevel(studio.root)
        self.win.title(tr('ویرایشگر شخصیت و انیمیشن — Behzad Color Studio'))
        self.win.geometry('1000x710');self.win.minsize(940,690)
        self.win.configure(bg=BG);self.win.transient(studio.root)
        self.win.protocol('WM_DELETE_WINDOW',self.win.destroy)
        studio._label(self.win,'شخصیت‌ها و انیمیشن‌های اسکلت‌دار',size=16,bold=True).pack(pady=(9,3))
        studio._label(self.win,'تغییرات این قسمت مربوط به مدل بازی است؛ کلیپ‌های GLB و بافت‌های اصلی بازنویسی نمی‌شوند.',
                      size=9,color=MUTED).pack(pady=(0,7))
        footer=tk.Frame(self.win,bg=BG);footer.pack(side='bottom',fill='x',padx=15,pady=(2,9))
        self.state=tk.StringVar(master=self.win,value='')
        studio._variable_label(footer,self.state,size=10,color='#8ce7df',maxchars=110).pack(side='bottom',pady=(4,0))
        actions=tk.Frame(footer,bg=BG);actions.pack(side='top',fill='x')
        studio._button(actions,'ذخیره تنظیمات شخصیت',self.save,color='#27775e').pack(side='right',padx=4)
        studio._button(actions,'بازگردانی مدل اصلی',self.reset,color='#86505d').pack(side='right',padx=4)
        studio._button(actions,'بستن',self.win.destroy,color='#374962').pack(side='left',padx=4)
        body=tk.Frame(self.win,bg=BG);body.pack(fill='both',expand=True,padx=13,pady=4)
        sidebar=tk.Frame(body,bg=PANEL,width=300);sidebar.pack(side='left',fill='y',padx=(0,9));sidebar.pack_propagate(False)
        studio._label(sidebar,'انتخاب شخصیت',size=12,bold=True).pack(pady=(10,6))
        teams=tk.Frame(sidebar,bg=PANEL);teams.pack(fill='x',padx=10)
        self.team_buttons={}
        for team,title,color in ((1,'بازیکن آبی','#146e91'),(2,'دشمن نارنجی','#9b6032')):
            button=studio._button(teams,title,lambda t=team:self.select_team(t),color=color)
            button.pack(fill='x',pady=3)
            self.team_buttons[team]=button
        studio._label(sidebar,'مدل‌های GLB',size=11,bold=True).pack(pady=(13,5))
        self.model_list=tk.Listbox(sidebar,height=5,exportselection=False,bg='#13243c',fg=INK,
                                  selectbackground='#267c96',font=('Consolas',10),bd=0,
                                  activestyle='none')
        self.model_list.pack(fill='x',padx=10)
        self.model_list.bind('<<ListboxSelect>>',self._choose_model)
        studio._button(sidebar,'واردکردن مدل GLB',self.import_model,color='#315f77').pack(fill='x',padx=11,pady=(8,3))
        self.model_info=tk.StringVar(master=self.win,value='')
        studio._variable_label(sidebar,self.model_info,color=MUTED,size=9,maxchars=47).pack(padx=8,pady=(2,10))
        studio._label(sidebar,'کلیپ‌های موجود',size=11,bold=True).pack(pady=(8,6))
        self.clip_list=tk.Listbox(sidebar,exportselection=False,height=7,bg='#13243c',fg=INK,
                                  selectbackground='#267c96',font=('Consolas',10),bd=0)
        self.clip_list.pack(fill='x',padx=10)
        for role,name in CLIPS.items():self.clip_list.insert('end',CLIP_TITLES[role]+' | '+name)
        self.clip_list.selection_set(0)
        studio._button(sidebar,'پیش‌نمایش واقعی سه‌بعدی',self.preview,color='#35518a').pack(fill='x',padx=11,pady=(9,6))
        right=tk.Frame(body,bg=PANEL);right.pack(side='left',fill='both',expand=True)
        studio._label(right,'تنظیم حرکت و انتقال بین انیمیشن‌ها',size=12,bold=True).pack(pady=(11,6))
        form=tk.Frame(right,bg=PANEL);form.pack(fill='x',padx=13,pady=4)
        self.entries={}
        for i,(key,label) in enumerate(FIELDS):
            studio._label(form,label,size=10).grid(row=i,column=1,sticky='e',padx=9,pady=4)
            variable=tk.StringVar(master=self.win)
            entry=tk.Entry(form,textvariable=variable,justify='center',bg=FIELD,fg=INK,
                           insertbackground=INK,bd=0,font=('Consolas',11),width=12)
            entry.grid(row=i,column=0,sticky='ew',padx=8,pady=4,ipady=4)
            self.entries[key]=variable
        form.columnconfigure(0,weight=1)
        studio._label(right,'انتقال‌ها فقط روی ترکیب انیمیشن‌ها اثر دارند؛ سرعت حرکت، برخورد، امتیاز و LAN ثابت می‌مانند.',
                      size=9,color=MUTED,wraplength=570,justify=('left' if language() == 'en' else 'right')).pack(padx=12,pady=(3,5))
        self.preview_info=tk.StringVar(master=self.win,value='')
        studio._variable_label(right,self.preview_info,color='#9adbef',size=9,maxchars=76).pack(padx=12,pady=(1,4))
        studio._label(right,'برای پیش‌نمایش: 1 بیکار، 2 راه‌رفتن، 3 ضربه، 4 عقب‌رفتن، 7 پیروزی، 8 شکست، 9 دویدن، ← → چرخش',
                      size=9,color=MUTED,wraplength=570,justify=('left' if language() == 'en' else 'right')).pack(padx=12,pady=(0,5))
        self.select_team(1)

    def _allowed_to_write(self):
        if getattr(sys,'frozen',False):
            messagebox.showerror(tr('ویرایش منابع'),
                tr('برای واردکردن یا ذخیرهٔ مدل، نسخهٔ سورس را با RUN_EDITOR.bat اجرا کنید. فایل‌های EXE بسته‌بندی‌شده تغییر نمی‌کنند.'),
                parent=self.win)
            return False
        return True

    def select_team(self,team):
        self.team=team
        record,info=read_character(self.base,team)
        self.pending_model=record['model']
        for key,var in self.entries.items():var.set(str(round(record.get(key,TRANSITIONS[key][2] if key in TRANSITIONS else DEFAULTS[team][key]),5)))
        self.refresh_models()
        self.refresh_info()
        self.state.set('مشخصات شخصیت '+('آبی' if team==1 else 'نارنجی')+' بارگذاری شد.')

    def refresh_models(self):
        self.model_list.delete(0,'end')
        self.models=[ORIGINAL_MODELS[self.team]]+['custom/'+p.name for p in imported_models(self.base)]
        for model in self.models:self.model_list.insert('end',model)
        if self.pending_model in self.models:
            ix=self.models.index(self.pending_model)
            self.model_list.selection_set(ix);self.model_list.see(ix)

    def _choose_model(self,_event=None):
        selected=self.model_list.curselection()
        if not selected:return
        self.pending_model=self.models[selected[0]]
        try:self.refresh_info()
        except (ValueError,OSError) as exc:self.state.set('مدل انتخاب‌شده نامعتبر است: '+str(exc))

    def refresh_info(self):
        info=validate_glb(self.base/self.pending_model)
        self.model_info.set(f'GLB | {info["joints"]} joints | {info["materials"]} materials')
        self.preview_info.set('۷ کلیپ ضروری موجود | '+str(info['embedded_images'])+' تصویر داخلی | مدل: '+self.pending_model)

    def import_model(self):
        if not self._allowed_to_write():return
        filename=filedialog.askopenfilename(parent=self.win,title=tr('انتخاب مدل GLB'),filetypes=[('GLB 2.0','*.glb')])
        if not filename:return
        try:
            stored=import_glb(self.base,Path(filename))
            self.pending_model='custom/'+stored.name
            self.refresh_models();self.refresh_info()
            self.state.set('مدل با موفقیت وارد کتابخانه شد؛ برای فعال‌سازی دکمهٔ ذخیره را بزنید.')
        except (OSError,ValueError,KeyError,TypeError) as exc:
            messagebox.showerror(tr('مدل GLB نامعتبر است'),tr(str(exc)),parent=self.win)

    def _settings(self):
        settings={}
        for key,variable in self.entries.items():
            try:settings[key]=float(variable.get().strip())
            except ValueError as exc:raise ValueError('مقدار عددی نامعتبر: '+key) from exc
        return settings

    def save(self):
        if not self._allowed_to_write():return False
        try:
            save_character(self.base,self.team,model=self.pending_model,settings=self._settings())
            self.studio.status.set('تنظیمات شخصیت ذخیره شد. برای مشاهده نتیجه بازی یا نمای سه‌بعدی را دوباره اجرا کنید.')
            self.state.set('تنظیمات شخصیت فعال شد؛ اجرای بعدی بازی و خروجی ویندوز از آن استفاده می‌کند.')
            return True
        except (ValueError,OSError,KeyError,TypeError) as exc:
            messagebox.showerror(tr('خطای ذخیره شخصیت'),tr(str(exc)),parent=self.win)
            return False

    def reset(self):
        if not self._allowed_to_write():return False
        try:
            reset_character(self.base,self.team)
            self.select_team(self.team)
            self.studio.status.set('مدل و تنظیمات اصلی شخصیت بازگردانده شدند.')
            self.state.set('مدل اصلی، کلیپ‌ها و زمان‌های پیش‌فرض بازی بازگردانده شدند.')
            return True
        except (ValueError,OSError) as exc:
            messagebox.showerror(tr('خطای بازگردانی'),tr(str(exc)),parent=self.win)
            return False

    def preview(self):
        """Start the real, independently owned Panda3D Actor preview process."""
        role=list(CLIPS)[self.clip_list.curselection()[0]] if self.clip_list.curselection() else 'idle'
        args=([sys.executable,'--character-preview'] if getattr(sys,'frozen',False) else
              [sys.executable,str(self.base.parents[2]/'main.py'),'--character-preview'])
        args+=['--character-team',str(self.team),'--character-model',str(self.base/self.pending_model),'--character-clip',role]
        try:
            self.studio.game_children.start(args,cwd=str(self.base.parents[2]))
            self.state.set('نمای سه‌بعدی مدل باز شد؛ کلیدهای 1 تا 9 کلیپ‌ها را نمایش می‌دهند.')
        except OSError as exc:
            messagebox.showerror(tr('پیش‌نمایش سه‌بعدی'),tr(str(exc)),parent=self.win)
