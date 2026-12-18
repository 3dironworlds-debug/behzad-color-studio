"""Regenerate all branding and Persian UI texture labels (Pillow, RAQM for RTL).

Generation-only utility. Bundled PNGs let the runtime work without external font files.
Pass --source path to a replacement background; original game art is included.
"""
from __future__ import annotations
import argparse
import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE = Path(__file__).resolve().parents[1]
BRANDING = BASE / 'assets' / 'branding'
UI = BASE / 'assets' / 'ui'
FONT_CANDIDATES = [
    Path('C:/Windows/Fonts/tahoma.ttf'),
    Path('C:/Windows/Fonts/arial.ttf'),
    Path('/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf'),
    Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
]
LATIN_CANDIDATES = [
    Path('C:/Windows/Fonts/arialbd.ttf'),
    Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
]

def font(size: int, *, latin: bool = False) -> ImageFont.FreeTypeFont:
    for candidate in LATIN_CANDIDATES if latin else FONT_CANDIDATES:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()

def fit_cover(im: Image.Image, wh: tuple[int,int]) -> Image.Image:
    w,h=wh
    k=max(w/im.width,h/im.height)
    new=(math.ceil(im.width*k), math.ceil(im.height*k))
    img=im.resize(new,Image.Resampling.LANCZOS)
    x=(new[0]-w)//2
    y=(new[1]-h)//2
    return img.crop((x,y,x+w,y+h))

def text_center(d: ImageDraw.ImageDraw, xy:tuple[int,int], label:str, ft, fill, *, stroke=0, stroke_fill=None, anchor='mm'):
    d.text(xy,label,font=ft,fill=fill,anchor=anchor,stroke_width=stroke,stroke_fill=stroke_fill, direction='rtl' if any('\u0600'<=c<='\u06ff' for c in label) else 'ltr')

def gradient_art(source:Path):
    im=Image.open(source).convert('RGB')
    im=fit_cover(im,(1600,900)).convert('RGBA')
    # darken upper strip, left button region while preserving center spectacle
    veil=Image.new('RGBA',im.size,(0,0,0,0))
    p=veil.load()
    for y in range(900):
        for x in range(1600):
            top=int(155*max(0,1-y/380)**1.6)
            left=int(107*max(0,1-x/570)**1.5)
            p[x,y]=(5,8,30,min(210,top+left))
    im=Image.alpha_composite(im,veil)
    d=ImageDraw.Draw(im)
    text_center(d,(800,112),'جنگ قلمرو رنگی بهزاد',font(83), '#ffffff',stroke=3,stroke_fill='#14325e')
    text_center(d,(800,190),'BEHZAD COLOR TERRITORY',font(28,latin=True),'#bff9ff',stroke=1,stroke_fill='#182d4d')
    im.convert('RGB').save(BRANDING/'splash.jpg',quality=91,optimize=True)


def icon_and_logo():
    sz=512
    icon=Image.new('RGBA',(sz,sz),(0,0,0,0))
    d=ImageDraw.Draw(icon)
    d.ellipse((20,20,492,492),fill='#111a3b',outline='#94f7ff',width=16)
    d.pieslice((45,45,467,467),90,270,fill='#0aa9f9')
    d.pieslice((45,45,467,467),270,450,fill='#ff881f')
    d.ellipse((141,141,371,371),fill='#171b43',outline='#ffffff',width=13)
    d.regular_polygon((256,256,96),6,rotation=30,fill='#ffffff')
    d.regular_polygon((256,256,64),6,rotation=30,fill='#221d54')
    d.ellipse((228,228,284,284),fill='#8affff')
    icon.save(BRANDING/'icon.png')
    icon.save(BRANDING/'icon.ico',format='ICO',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    logo=Image.new('RGBA',(1450,360),(0,0,0,0))
    logo.alpha_composite(icon.resize((270,270),Image.Resampling.LANCZOS),(30,48))
    draw=ImageDraw.Draw(logo)
    text_center(draw,(890,138),'جنگ قلمرو رنگی بهزاد',font(80),'white',stroke=4,stroke_fill='#0b204b')
    text_center(draw,(890,224),'BEHZAD COLOR TERRITORY',font(32,latin=True),'#90ecff')
    logo.save(BRANDING/'logo.png')


def rr(draw,box,radius,fill,outline=None,width=1):
    draw.rounded_rectangle(box,radius=radius,fill=fill,outline=outline,width=width)

def button(label:str, name:str, *, hover=False, press=False):
    W,H=680,160
    im=Image.new('RGBA',(W,H),(0,0,0,0))
    shadow=Image.new('RGBA',(W,H))
    sd=ImageDraw.Draw(shadow)
    rr(sd,(20,15,W-20,H-8),45,(1,5,24,155))
    shadow=shadow.filter(ImageFilter.GaussianBlur(10))
    im.alpha_composite(shadow)
    d=ImageDraw.Draw(im)
    palette=('#13aef4','#295fd0') if not hover else ('#63e8ff','#225ee6')
    if press:palette=('#138bd0','#243eac')
    rr(d,(22,13,W-22,H-18),40, '#15234b', '#6be9ff' if hover else '#427ada',4)
    rr(d,(30,22,W-30,H-28),33,palette[0],palette[1],6)
    rr(d,(48,29,W-48,50),11,(255,255,255,100))
    text_center(d,(W//2,H//2-3),label,font(57),'#ffffff',stroke=1,stroke_fill='#235582')
    im.save(UI/f'btn_{name}_{"hover" if hover else "pressed" if press else "normal"}.png')


def panel(label:str,name:str,color):
    W,H=650,160
    im=Image.new('RGBA',(W,H),(0,0,0,0))
    d=ImageDraw.Draw(im)
    rr(d,(4,5,W-4,H-5),37,(10,18,46,220),color,5)
    rr(d,(20,15,W-20,37),10,(255,255,255,45))
    text_center(d,(W//2,62),label,font(46),'#ffffff')
    im.save(UI/f'panel_{name}.png')


def message(label,name,color='#ffffff'):
    W,H=1080,170
    im=Image.new('RGBA',(W,H),(0,0,0,0));d=ImageDraw.Draw(im)
    text_center(d,(W//2,H//2),label,font(75),color,stroke=3,stroke_fill='#0b1741')
    im.save(UI/f'text_{name}.png')


def help_screen():
    im=Image.new('RGBA',(1200,750),(5,10,28,237));d=ImageDraw.Draw(im)
    rr(d,(10,10,1190,740),45,(13,20,52,244),'#45c9ff',7)
    text_center(d,(600,90),'راهنمای مسابقه',font(71),'#ffffff')
    for y,txt in [
        (230,'بازیکن آبی: کلیدهای W A S D'),
        (325,'بازیکن نارنجی: کلیدهای جهت‌دار'),
        (420,'روی خانه‌ها حرکت کنید و قلمرو را تصرف کنید.'),
        (515,'هر خانه یک امتیاز دارد؛ رنگ حریف را بازپس بگیرید.'),
        (610,'توقف: P     دوربین: C     بازگشت: ESC'),
    ]:
        text_center(d,(600,y),txt,font(43),'#d7faff')
    im.save(UI/'help.png')


def about_screen():
    im=Image.new('RGBA',(1200,750),(5,10,28,237));d=ImageDraw.Draw(im)
    rr(d,(10,10,1190,740),45,(13,20,52,244),'#45c9ff',7)
    text_center(d,(600,95),'دربارهٔ بازی',font(74),'#ffffff')
    text_center(d,(600,255),'جنگ قلمرو رنگی بهزاد',font(60),'#baf5ff')
    text_center(d,(600,362),'طراحی و توسعه: بهزاد',font(51),'#ffffff')
    text_center(d,(600,457),'نسخهٔ ۰.۱.۰ — ویندوز',font(49),'#baf5ff')
    text_center(d,(600,563),'بازی سه‌بعدی تصرف قلمرو',font(49),'#ffffff')
    im.save(UI/'about.png')


def make_beam_texture():
    im=Image.new('RGBA',(128,128),(255,255,255,0))
    p=im.load()
    for y in range(128):
        for x in range(128):
            r=((x-64)**2+(y-64)**2)**0.5
            alpha=int(max(0,1-r/64)**2.5*220)
            p[x,y]=(255,255,255,alpha)
    im.save(BASE/'assets'/'textures'/'spark.png')


def main():
    par=argparse.ArgumentParser();par.add_argument('--source',default=str(BRANDING/'splash_art_original.png'))
    a=par.parse_args()
    BRANDING.mkdir(parents=True,exist_ok=True);UI.mkdir(parents=True,exist_ok=True)
    gradient_art(Path(a.source));icon_and_logo()
    for key,txt in {'start':'شروع مسابقه','help':'راهنمای بازی','about':'دربارهٔ سازنده','exit':'خروج','again':'مسابقهٔ دوباره','menu':'منوی اصلی','back':'بازگشت','continue':'ادامهٔ مسابقه'}.items():
        button(txt,key)
        button(txt,key,hover=True)
        button(txt,key,press=True)
    for name,txt,color in [('blue','بازیکن آبی','#00c5f8'),('orange','بازیکن نارنجی','#ff9922'),('time','زمان مسابقه','#e9fdff')]:
        panel(txt,name,color)
    for name,txt in [('ended','پایان مسابقه'),('paused','بازی متوقف شد'),('blue_wins','بازیکن آبی پیروز شد'),('orange_wins','بازیکن نارنجی پیروز شد'),('draw','نتیجه مساوی شد')]:
        message(txt,name)
    help_screen();about_screen();make_beam_texture()
    print('Generated Persian UI textures and branding.')

if __name__=='__main__':main()
