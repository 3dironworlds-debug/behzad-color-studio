"""Optional graphical runtime smoke test. Requires Panda3D and a working 3D display.
Windows: .venv\\Scripts\\python.exe tools\\render_smoke.py
"""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from game.app import BehzadColorTerritory

app=BehzadColorTerritory()
app.begin_match()
assert len(app.world._tiles)==app.match.playable_tiles
assert app.match.score[1]==1 and app.match.score[2]==1
for frame in range(8):
    app.taskMgr.step()
assert app.ui.mode=='playing'
app.destroy()
print('GRAPHICS_SMOKE_PASS')
