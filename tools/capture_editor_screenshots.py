"""Capture actual Tk editor windows from bundled examples; no game rendering or save.
Run from repository root: python -m tools.capture_editor_screenshots en
On Linux use Xvfb, and on Windows use an unobstructed desktop at 1600x1000 or larger.
"""
import os,sys,time
from pathlib import Path
from PIL import ImageGrab
import tkinter as tk
from game.ui.language import set_language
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
def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ('fa','en'):
     raise SystemExit('Usage: python -m tools.capture_editor_screenshots fa|en')
    root=tk.Tk();set_language(sys.argv[1]);studio=Studio(root);root.geometry('1440x900+0+0')
    if sys.argv[1]=='en':
     # An English sample map title in the unsaved working copy, not a translation of user data.
     from game.ui.language import tr
     studio.doc.data['title']=tr(studio.doc.data['title']);studio._update_properties();studio._update_title()
    base=Path('assets/screenshots');base.mkdir(exist_ok=True)
    def snap(w,name):
     root.update_idletasks();root.update();w.lift();w.update_idletasks();w.update();time.sleep(.18);root.update();x,y=w.winfo_rootx(),w.winfo_rooty();im=ImageGrab.grab(bbox=(x,y,x+w.winfo_width(),y+w.winfo_height()));im.save(base/f'{name}-{sys.argv[1]}.png')
    snap(root,'studio')
    for cls,level,name in [(AIWindow,'ai_showcase.json','ai'),(LogicWindow,'logic_showcase.json','logic'),(TerrainWindow,'terrain_showcase.json','terrain'),(CinematicWindow,'cinematic_showcase.json','cinematic'),(MaterialWindow,'material_showcase.json','material'),(PhysicsWindow,'physics_showcase.json','physics'),(ParticleWindow,'particle_showcase.json','particles'),(PerformanceWindow,'optimization_showcase.json','performance'),(CharacterWindow,'island01.json','character'),(GameExportWindow,'island01.json','export')]:
     studio.doc=LevelDocument.load(Path('levels')/level);studio.doc.path=None
     w=cls(studio);win=getattr(w,'window',None) or w.win
     if cls is GameExportWindow and sys.argv[1]=='en':w.title.set('Behzad Color Territory')
     win.geometry(f'{max(win.winfo_reqwidth(),1180)}x{max(win.winfo_reqheight(),790)}+70+50');snap(win,name);win.destroy();root.update()
    root.destroy()

if __name__ == "__main__":
    main()
