"""Persian Tk dialog for producing a *game-only* Windows build.

The long-running build is a separately owned subprocess. Tk widgets are only
modified by the GUI thread via after() queue polling.
"""
from __future__ import annotations
from game.ui.language import tr, language

from datetime import datetime
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from tools.game_export import ExportRequest, checked_exe_name, validate_request


def find_source_root(editor_root: Path | None = None) -> Path | None:
    """A frozen editor needs the adjacent full source tree to build a new EXE."""
    candidates = [editor_root] if editor_root is not None else []
    candidates += [Path.cwd(), Path(sys.executable).resolve().parent]
    for item in list(candidates):
        if item is not None:
            candidates.extend(list(Path(item).parents)[:5])
    for candidate in candidates:
        if candidate is None:
            continue
        base = Path(candidate)
        if (base / 'BUILD_GAME_WINDOWS.bat').is_file() and (base / 'release_game.py').is_file():
            return base.resolve()
    return None


def available_maps(root: Path, current: Path | None = None) -> list[Path]:
    from editor.studio import PROJECTS
    files = list((root / 'levels').glob('*.json')) + list(PROJECTS.glob('*.json'))
    if current is not None and current.is_file():
        files.insert(0, current)
    return sorted(set(p.resolve() for p in files if p.is_file()), key=lambda p:(p.parent != root / 'levels', p.name.lower()))


class GameExportWindow:
    def __init__(self, studio):
        self.studio = studio
        self.root = studio.root
        self.source_root = find_source_root()
        if self.source_root is None:
            messagebox.showerror(tr('ساخت بازی ویندوز'),
                tr('برای ساخت EXE باید پوشهٔ کامل سورس کنار ویرایشگر در دسترس باشد. '
                'نسخهٔ آمادهٔ Studio بدون فایل‌های Python پروژه نمی‌تواند بازی جدید بسازد.'),
                parent=self.root)
            return
        self.window = tk.Toplevel(self.root, bg='#11192e')
        self.window.title(tr('خروجی مستقل بازی برای ویندوز — Behzad Color Studio'))
        self.window.geometry('910x750')
        self.window.minsize(780,660)
        self.window.transient(self.root)
        self.window.protocol('WM_DELETE_WINDOW', self._close)
        self._build_running = False
        self.process = None
        self.output_folder = None
        self.events = queue.Queue()
        self.title = tk.StringVar(value='جنگ قلمرو رنگی بهزاد')
        self.exe_name = tk.StringVar(value='BehzadColorTerritory')
        self.icon = tk.StringVar(value='')
        self.splash = tk.StringVar(value='')
        self.auto_open = tk.BooleanVar(value=True)
        self.local_mode = tk.BooleanVar(value=True)
        self.ai_mode = tk.BooleanVar(value=True)
        self.lan_mode = tk.BooleanVar(value=True)
        self._build_ui()

    def _label(self, parent, value, **kwargs):
        """Use the same Pillow BASIC raster text pipeline as the main editor.

        Native Tk text control bidi reordering varies by Windows version. Passing
        display_text() (already in visual order) into Tk caused double bidi and
        broken Persian. Images hold precisely the glyph order that Studio uses.
        """
        return self.studio._label(parent, value, color='#eaf4ff', size=kwargs.pop('size',10), **kwargs)

    def _button(self, parent, value, command, *, color, **kwargs):
        return self.studio._button(parent, value, command, color=color, **kwargs)

    def _check(self, parent, value, variable, *, side=None, **kwargs):
        bg = parent.cget('bg')
        image = self.studio._rtl_icon(value, bg, '#eaf4ff', size=16)
        widget = tk.Checkbutton(parent, image=image, variable=variable,
                                bg=bg, selectcolor='#22314f',
                                activebackground=bg, highlightthickness=0,
                                bd=0, cursor='hand2', **kwargs)
        widget.image = image  # Keep the raster alive for the entire window.
        if side:
            widget.pack(side=side, padx=8)
        return widget

    def _build_ui(self):
        # The desktop editor already rasterizes Persian; mirror that strategy
        # here. A two-column layout keeps progress/logs visible on 768px-high
        # Windows desktops instead of letting the settings push them offscreen.
        page = tk.Frame(self.window, bg='#11192e')
        page.pack(fill='both', expand=True, padx=16, pady=10)
        self.studio._label(page, 'خروجی مستقیم بازی — بدون ویرایشگر',
                           color='#19c9f3', size=15, bold=True).pack(anchor=('w' if language() == 'en' else 'e'), pady=(0,8))

        content = tk.Frame(page, bg=page['bg'])
        content.pack(fill='both', expand=True)
        settings = tk.Frame(content, bg=page['bg'])
        settings.pack(side='right', fill='both', expand=True, padx=(12,0))
        maps_panel = tk.Frame(content, bg='#18253d', width=315)
        maps_panel.pack(side='left', fill='both', expand=True)
        maps_panel.pack_propagate(False)

        for title, variable in [('عنوان نمایشی بازی', self.title),
                                ('نام فایل اجرایی (انگلیسی؛ بدون فاصله)', self.exe_name)]:
            self._label(settings,title).pack(anchor=('w' if language() == 'en' else 'e'),pady=(5,3))
            entry = tk.Entry(settings,textvariable=variable,font=('Segoe UI',11),
                     bg='#22314f',fg='white',insertbackground='white',relief='flat',
                     justify='right' if variable is self.title else 'left')
            if language() == 'en':
                entry.configure(justify='left')
            entry.pack(fill='x',ipady=4)
            if variable is self.title:
                self.title_preview = self.studio._variable_label(
                    settings, self.title, color='#b5d5ed', size=10, maxchars=110)
                self.title_preview.pack(anchor=('w' if language() == 'en' else 'e'), pady=(3,0))

        for label, variable, formats in [
                ('آیکون دلخواه (ICO یا PNG، اختیاری)',self.icon,[('Icon files','*.ico *.png')]),
                ('تصویر Splash دلخواه (اختیاری)',self.splash,[('Images','*.png *.jpg *.jpeg')])]:
            self._label(settings,label).pack(anchor=('w' if language() == 'en' else 'e'),pady=(9,3))
            row=tk.Frame(settings,bg=settings['bg'])
            row.pack(fill='x')
            tk.Entry(row,textvariable=variable,font=('Segoe UI',10),bg='#22314f',fg='white',
                     insertbackground='white',relief='flat',justify='left').pack(
                         side='left',fill='x',expand=True,ipady=4)
            self._button(row,'انتخاب',lambda v=variable,t=formats:self._choose(v,t),
                         color='#3d547c').pack(side='right',padx=(8,0))

        self._label(settings,'حالت‌های قابل اجرا در بازی خروجی').pack(anchor=('w' if language() == 'en' else 'e'),pady=(12,4))
        for label,variable in [('دو نفره محلی',self.local_mode),
                               ('تک‌نفره با هوش مصنوعی',self.ai_mode),
                               ('شبکهٔ LAN',self.lan_mode)]:
            self._check(settings,label,variable).pack(anchor=('w' if language() == 'en' else 'e'),pady=1)

        self._label(maps_panel,'نقشه‌های بازی',size=11).pack(anchor=('w' if language() == 'en' else 'e'),padx=9,pady=(9,3))
        self._label(maps_panel,'Ctrl / Shift: انتخاب چند نقشه').pack(anchor=('w' if language() == 'en' else 'e'),padx=9,pady=(0,7))
        list_frame=tk.Frame(maps_panel,bg=maps_panel['bg'])
        list_frame.pack(fill='both',expand=True,padx=7,pady=(0,7))
        scrollbar=tk.Scrollbar(list_frame)
        scrollbar.pack(side='right',fill='y')
        self.map_list=tk.Listbox(list_frame,selectmode='extended',height=12,exportselection=False,
                     bg='#192640',fg='white',selectbackground='#247c67',selectforeground='white',
                     font=('Segoe UI',10),yscrollcommand=scrollbar.set,relief='flat')
        scrollbar.configure(command=self.map_list.yview)
        self.map_list.pack(side='left',fill='both',expand=True)
        self.maps=available_maps(self.source_root,self.studio.doc.path)
        for i,p in enumerate(self.maps):
            # Filename identifiers are deliberately ASCII, never visual-shape
            # the filenames (even next to the Persian map selection label).
            self.map_list.insert('end',p.name + (' [project]' if p.parent != self.source_root/'levels' else ''))
            if p == self.studio.doc.path or (self.studio.doc.path is None and p.name=='island01.json'):
                self.map_list.selection_set(i)
        if not self.map_list.curselection() and self.maps:
            self.map_list.selection_set(0)

        footer=tk.Frame(page,bg=page['bg'])
        footer.pack(fill='x',pady=(8,0))
        actions=tk.Frame(footer,bg=footer['bg'])
        actions.pack(fill='x')
        self.build_button=self._button(actions,'ساخت خروجی مستقل بازی',self.start_build,color='#247c67')
        self.build_button.pack(side='right',ipady=2,ipadx=8)
        self.folder_button=self._button(actions,'بازکردن خروجی',self.open_folder,color='#244b71')
        self.folder_button.configure(state='disabled')
        self.folder_button.pack(side='right',padx=8,ipady=2)
        self._check(actions,'پس از موفقیت پوشهٔ خروجی باز شود',self.auto_open).pack(side='left')
        self.status=tk.StringVar(value='برای ساخت، نقشه‌ها و تنظیمات را انتخاب کنید.')
        self.status_label=self.studio._variable_label(
            footer,self.status,color='#a8bddb',size=10,maxchars=115)
        self.status_label.pack(anchor=('w' if language() == 'en' else 'e'),pady=5)
        self.progress=ttk.Progressbar(footer,mode='indeterminate',length=240)
        self.progress.pack(fill='x',pady=(0,5))
        self.log=tk.Text(footer,height=5,wrap='word',bg='#091225',fg='#b7e0e8',
                         insertbackground='white',font=('Consolas',9),state='disabled')
        self.log.pack(fill='x')

    def _choose(self, variable, types):
        file = filedialog.askopenfilename(parent=self.window,filetypes=types)
        if file:variable.set(file)

    def _append(self, message):
        self.log.configure(state='normal')
        self.log.insert('end',message + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def start_build(self):
        if self._build_running:
            return
        if self.studio.doc.dirty:
            if not self.studio.save():
                return
            saved = self.studio.doc.path
            if saved and saved not in self.maps:
                self.maps.append(saved)
                self.map_list.insert('end',saved.name)
                self.map_list.selection_set(len(self.maps)-1)
        selected = [self.maps[i] for i in self.map_list.curselection()]
        try:
            request=ExportRequest(self.title.get().strip(),checked_exe_name(self.exe_name.get().strip()),
                tuple(selected),Path(self.icon.get()) if self.icon.get().strip() else None,
                Path(self.splash.get()) if self.splash.get().strip() else None,
                tuple(mode for mode,checked in [('local_two_players',self.local_mode.get()),
                                                ('solo_ai',self.ai_mode.get()),('lan',self.lan_mode.get())] if checked))
            validate_request(request)
        except (ValueError, OSError, KeyError) as exc:
            messagebox.showerror(tr('تنظیمات خروجی نامعتبر'),tr(str(exc)),parent=self.window)
            return
        requests_dir=self.source_root/'build'/'export_requests'
        requests_dir.mkdir(parents=True,exist_ok=True)
        request_path=requests_dir/('game_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f') + '.json')
        request_path.write_text(json.dumps({'title':request.title,'exe_name':request.exe_name,
                          'levels':[str(p) for p in request.levels],
                          'icon':str(request.icon) if request.icon else None,
                          'splash':str(request.splash) if request.splash else None,
                          'modes':list(request.modes)},ensure_ascii=False,indent=2),encoding='utf-8')
        self._build_running=True
        self._current_exe_name=request.exe_name
        self.output_folder=None
        self.progress.start(15)
        self.build_button.configure(state='disabled')
        self.folder_button.configure(state='disabled')
        self.status.set('ساخت در حال اجراست؛ نتیجه در همین پنجره نمایش داده می‌شود.')
        self._append('BUILD STARTED: ' + str(request_path))
        threading.Thread(target=self._worker,args=(request_path,),daemon=True).start()
        self.window.after(100,self._poll)

    def _worker(self, request_path):
        # A native command-line string avoids Python argv re-quoting the CMD /S /C
        # nested quotes, especially when the Windows project directory has spaces.
        cmd='cmd.exe /d /s /c ""' + str(self.source_root/'BUILD_GAME_WINDOWS.bat') + '" "' + str(request_path) + '""'
        try:
            environment=os.environ.copy()
            environment['PYTHONIOENCODING']='utf-8:backslashreplace'
            environment['PYTHONUTF8']='1'
            self.process=subprocess.Popen(cmd,cwd=self.source_root,
                 stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                 text=True,encoding='utf-8',errors='replace',bufsize=1,
                 env=environment,
                 creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            for line in self.process.stdout:
                self.events.put(('line',line.rstrip()))
            self.events.put(('done',self.process.wait()))
        except OSError as exc:
            self.events.put(('error',str(exc)))
        finally:
            try:request_path.unlink(missing_ok=True)
            except OSError:pass

    def _poll(self):
        try:
            while True:
                kind,value=self.events.get_nowait()
                if kind=='line':
                    self._append(value)
                    if value.startswith('[SUCCESS] Game ready: '):
                        self.output_folder=Path(value.split('[SUCCESS] Game ready: ',1)[1]).parent
                elif kind in ('done','error'):
                    self._build_running=False
                    self.progress.stop()
                    self.build_button.configure(state='normal')
                    if kind=='done' and value==0 and (self.output_folder is None or not self.output_folder.is_dir()):
                        # Windows console decoding may replace Unicode characters
                        # in a path; locate the newly published release by name.
                        root=self.source_root/'dist'/'Games'
                        candidates=sorted(root.glob(self._current_exe_name+'_*'),
                                           key=lambda p:p.stat().st_mtime,reverse=True) if root.is_dir() else []
                        self.output_folder=next((p for p in candidates if
                              (p/(self._current_exe_name+'.exe')).is_file()),None)
                    if kind=='done' and value==0 and self.output_folder and self.output_folder.is_dir():
                        self.folder_button.configure(state='normal')
                        self.status.set('خروجی بازی با موفقیت ساخته و روی GPU آزمایش شد.')
                        if self.auto_open.get():self.open_folder()
                    else:
                        self.status.set('ساخت موفق نشد؛ خروجی‌های سالم قبلی محفوظ هستند. گزارش: build/game_export.log')
                        if kind=='error':self._append(value)
        except queue.Empty:
            pass
        if self._build_running and self.window.winfo_exists():
            self.window.after(120,self._poll)

    def open_folder(self):
        if self.output_folder and self.output_folder.is_dir() and sys.platform == 'win32':
            os.startfile(str(self.output_folder))

    def _close(self):
        if self._build_running:
            messagebox.showinfo(tr('ساخت بازی'), tr('ساخت هنوز در حال انجام است. برای مشاهدهٔ نتیجه پنجره را باز نگه دارید.'), parent=self.window)
            return
        self.window.destroy()
