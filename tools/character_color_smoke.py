"""Real GPU screenshot colour regression check for the orange Enemy Actor.

The player provided a 0.15.4 screenshot with nearly black Enemy despite
plausible GLB metadata. JSON/atlas validation alone must not permit shipping.
This check is called only on a LIVE Panda3D character-preview screenshot.
"""
from __future__ import annotations
from pathlib import Path
from PIL import Image

class DarkCharacterError(RuntimeError):pass


def check_enemy_colour(screenshot:Path, *, minimum_orange_pixels:int=100):
    with Image.open(screenshot) as image:
        image=image.convert('RGB')
        w,h=image.size
        if w<700 or h<450:
            raise DarkCharacterError('Preview screenshot is too small for reliable colour verification')
        # The preview places Enemy on LEFT and Player on RIGHT. Intentionally
        # exclude HUD and the Player's red/blue outfit from the test area.
        box=(int(w*.12),int(h*.18),int(w*.49),int(h*.94))
        region=image.crop(box)
        samples=region.get_flattened_data() if hasattr(region,"get_flattened_data") else region.getdata()
        count=sum(1 for r,g,b in samples
                  if r>=120 and r>=g*1.38 and g>=b*1.18 and g>=52)
        if count<minimum_orange_pixels:
            raise DarkCharacterError(
                f'Enemy remains black/desaturated in REAL Panda3D screenshot: '
                f'{count} orange pixels (need {minimum_orange_pixels}). '
                'Do NOT publish this EXE; inspect the atlas, GPU lighting and PBR pipeline.')
        return {'screenshot':str(screenshot),'orange_pixels':count,'minimum':minimum_orange_pixels}
