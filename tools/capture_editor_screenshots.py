"""Actual Tk editor screenshots using bundled example maps; no saves or GPU claims.

Run from repository root: python -m tools.capture_editor_screenshots en
Use a dedicated unobstructed desktop (1600x1000 or larger) or Linux X display.
"""
from pathlib import Path
import inspect
import os
import sys
import tempfile
import time
from PIL import Image, ImageGrab, ImageStat
import tkinter as tk
from game.ui.language import set_language, tr
from editor.studio import Studio
from editor.model import LevelDocument
from editor.ai_window import AIWindow
from editor.logic_window import LogicWindow
from editor.terrain_window import TerrainWindow
from editor.cinematic_window import CinematicWindow
from editor.material_window import MaterialWindow
from editor.physics_window import PhysicsWindow
from editor.particle_window import ParticleWindow
from editor.performance_window import PerformanceWindow
from editor.character_window import CharacterWindow
from editor.export_window import GameExportWindow

ROOT=Path(__file__).resolve().parents[1]
DIALOGS=(
    (AIWindow,'ai_showcase.json','ai'),(LogicWindow,'logic_showcase.json','logic'),
    (TerrainWindow,'terrain_showcase.json','terrain'),
    (CinematicWindow,'cinematic_showcase.json','cinematic'),
    (MaterialWindow,'material_showcase.json','material'),
    (PhysicsWindow,'physics_showcase.json','physics'),
    (ParticleWindow,'particle_showcase.json','particles'),
    (PerformanceWindow,'optimization_showcase.json','performance'),
    (CharacterWindow,'island01.json','character'),(GameExportWindow,'island01.json','export'),
)


def capture_window(root,window,path):
    root.update_idletasks();root.update()
    window.lift()
    if os.name=='nt':window.wm_attributes('-topmost',True)
    window.update_idletasks();window.update()
    time.sleep(.25);root.update()
    x,y=window.winfo_rootx(),window.winfo_rooty()
    w,h=window.winfo_width(),window.winfo_height()
    if x<0 or y<0 or x+w>root.winfo_screenwidth() or y+h>root.winfo_screenheight():
        raise RuntimeError(f'Window outside the display: {path.name}. Use a larger unobstructed desktop.')
    if os.name=='nt' and 'window' in inspect.signature(ImageGrab.grab).parameters:
        # Pillow 11.2.1+ on Windows: capture the window itself, not other apps.
        import ctypes
        from ctypes import wintypes
        fn=ctypes.windll.user32.GetAncestor
        fn.argtypes=(wintypes.HWND,wintypes.UINT)
        fn.restype=wintypes.HWND
        hwnd=fn(window.winfo_id(),2) or window.winfo_id()
        im=ImageGrab.grab(window=hwnd)
    else:
        kwargs={'xdisplay':os.environ.get('DISPLAY')} if os.name!='nt' else {}
        im=ImageGrab.grab(bbox=(x,y,x+w,y+h),**kwargs)
    if im.width<400 or im.height<300 or max(ImageStat.Stat(im.convert('RGB')).stddev)<8:
        raise RuntimeError(f'Blank or invalid screenshot: {path.name}')
    im.save(path)


def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ('fa','en'):
        raise SystemExit('Usage: python -m tools.capture_editor_screenshots fa|en')
    lang=sys.argv[1]
    set_language(lang)
    with tempfile.TemporaryDirectory(prefix='bct-capture-') as tmp:
        work=Path(tmp)
        root=tk.Tk()
        try:
            if root.winfo_screenwidth()<1500 or root.winfo_screenheight()<950:
                raise RuntimeError('Use a display of at least 1500x950 (1600x1000 recommended).')
            studio=Studio(root);root.geometry('1440x880+5+5')
            if lang=='en':
                # Translate only a temporary example title; never write a map file.
                studio.doc.data['title']=tr(studio.doc.data['title'])
                studio._update_properties();studio._update_title()
            capture_window(root,root,work/f'studio-{lang}.png')
            for cls,level,name in DIALOGS:
                studio.doc=LevelDocument.load(ROOT/'levels'/level);studio.doc.path=None
                dialog=cls(studio);window=getattr(dialog,'window',None) or dialog.win
                if cls is GameExportWindow and lang=='en':dialog.title.set('Behzad Color Territory')
                window.update_idletasks()
                width=min(root.winfo_screenwidth()-100,max(window.winfo_reqwidth(),1180))
                height=min(root.winfo_screenheight()-100,max(window.winfo_reqheight(),790))
                window.geometry(f'{width}x{height}+50+35')
                capture_window(root,window,work/f'{name}-{lang}.png')
                window.destroy();root.update()
        finally:root.destroy()
        base=ROOT/'assets'/'screenshots';base.mkdir(exist_ok=True)
        for file in work.glob('*.png'):
            with Image.open(file) as im:im.verify()
            (base/file.name).write_bytes(file.read_bytes())
        print(f'Captured 11 actual {lang} editor windows from bundled examples.')


if __name__=='__main__':main()
