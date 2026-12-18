"""Create Unicode-safe Persian textures for Panda3D dynamic lobby labels."""
from __future__ import annotations
from game.ui.language import tr
from functools import lru_cache
from pathlib import Path
import sys
from editor.persian_text import display_text


def system_font():
    fonts=([Path('C:/Windows/Fonts/tahomabd.ttf'), Path('C:/Windows/Fonts/tahoma.ttf')]
           if sys.platform=='win32' else
           [Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
            Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')])
    for path in fonts:
        if path.exists():return str(path)
    return None


@lru_cache(maxsize=40)
def label_image(text:str, color=(236,247,255,255), height=64):
    """RGBA pixels in visual RTL order; Pillow BASIC on every platform."""
    from PIL import Image,ImageDraw,ImageFont
    font_path=system_font()
    font=ImageFont.truetype(font_path,int(height*.56),layout_engine=ImageFont.Layout.BASIC) if font_path else ImageFont.load_default()
    text=display_text(str(text))
    canvas=Image.new('RGBA',(1024,height),(0,0,0,0))
    draw=ImageDraw.Draw(canvas)
    bounds=draw.textbbox((0,0),text,font=font)
    w=max(1,bounds[2]-bounds[0]);h=bounds[3]-bounds[1]
    draw.text(((1024-w)/2-bounds[0],(height-h)/2-bounds[1]),text,font=font,fill=color,
              stroke_width=1,stroke_fill=(8,14,32,180))
    return canvas


def label_texture(text,color=(236,247,255,255),height=64):
    from panda3d.core import Texture
    im=label_image(tr(text),color,height)
    tex=Texture('rtl_dynamic')
    tex.setup2dTexture(im.width,im.height,Texture.T_unsigned_byte,Texture.F_rgba)
    tex.setRamImage(im.tobytes('raw','BGRA',0,-1))
    tex.setMinfilter(Texture.FTLinear)
    tex.setMagfilter(Texture.FTLinear)
    return tex
