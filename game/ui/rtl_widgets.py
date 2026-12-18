"""Deterministic, packaged-safe Persian labels for the dedicated Panda3D editors.

Text is kept as logical Unicode in the map. Pillow's BASIC rasterization uses
our existing shaping routine, avoiding missing FriBidi/RAQM in Windows builds.
Panda3D is only imported by UI factory functions, allowing headless tests.
"""
from __future__ import annotations
from game.ui.language import tr
from functools import lru_cache
from game.ui.labels import system_font
from editor.persian_text import display_text


@lru_cache(maxsize=64)
def compact_label_image(text, color=(236, 247, 255, 255), height=72):
    """Draw an uncropped, full-width Persian phrase in a tight RGBA image.

    Older label_image drew into a fixed 1024px bitmap and clipped long help
    strings; the 3D editor can display long Persian instructions safely now.
    """
    from PIL import Image, ImageDraw, ImageFont
    source=system_font()
    font=(ImageFont.truetype(source,max(12,int(height*.56)),
            layout_engine=ImageFont.Layout.BASIC) if source else ImageFont.load_default())
    glyphs=display_text(str(text) or ' ')
    canvas=Image.new('RGBA',(1,1))
    bounds=ImageDraw.Draw(canvas).textbbox((0,0),glyphs,font=font)
    width=max(2,bounds[2]-bounds[0]+18)
    tall=max(2,bounds[3]-bounds[1]+12)
    image=Image.new('RGBA',(width,tall),(0,0,0,0))
    painter=ImageDraw.Draw(image)
    painter.text((9-bounds[0],6-bounds[1]),glyphs,font=font,fill=color,
                 stroke_width=1,stroke_fill=(6,14,34,195))
    return image


def half_extents(text, max_half_width, max_half_height, color=(236,247,255,255), height=72):
    """Fit label in a box preserving aspect ratio, even for long phrases."""
    image = compact_label_image(text, color, height)
    ratio = image.width / max(1, image.height)
    z = min(max_half_height, max_half_width / max(0.001, ratio))
    return z * ratio, z


@lru_cache(maxsize=64)
def compact_label_texture(text, color=(236,247,255,255), height=72):
    from panda3d.core import Texture
    image = compact_label_image(text, color, height)
    texture = Texture('rtl_'+str(abs(hash((text,color,height)))))
    texture.setup2dTexture(image.width, image.height, Texture.T_unsigned_byte, Texture.F_rgba)
    texture.setRamImage(image.tobytes('raw', 'BGRA', 0, -1))
    texture.setMinfilter(Texture.FTLinear)
    texture.setMagfilter(Texture.FTLinear)
    return texture


def rtl_image(parent, text, x, z, max_half_width, max_half_height,
              color=(236,247,255,255)):
    from direct.gui.OnscreenImage import OnscreenImage
    from panda3d.core import TransparencyAttrib
    text = tr(text)
    half_x, half_z = half_extents(text, max_half_width, max_half_height, color)
    image = OnscreenImage(parent=parent,
                          image=compact_label_texture(text, color),
                          pos=(x,0,z), scale=(half_x,1,half_z))
    image.setTransparency(TransparencyAttrib.MAlpha)
    image.setLightOff()
    return image


def rtl_button(parent, text, x, z, action, width=.50, height=.105,
               selected=False, color=(238,249,255,255)):
    """Clickable accessible-width surface with a proper Persian texture child."""
    from direct.gui.DirectGui import DirectButton
    from direct.gui import DirectGuiGlobals as DGG
    button = DirectButton(parent=parent, text='',
                          frameSize=(-width/2,width/2,-height/2,height/2),
                          frameColor=(.045,.46,.60,.97) if selected else (.095,.20,.35,.94),
                          relief=DGG.RAISED, borderWidth=(.006,.006),
                          pos=(x,0,z), command=action, pressEffect=True)
    rtl_image(button, text, 0, 0, width*.46, height*.34, color)
    return button
