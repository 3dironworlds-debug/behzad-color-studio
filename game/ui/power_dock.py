"""HUD power dock presentation: categories and aspect-safe geometry.

Pure Python, no Panda3D imports. Combat and LAN remain in Match/app.
The dock never renames powers or alters their activation semantics.
"""
from __future__ import annotations
from dataclasses import dataclass
from math import ceil, isfinite

POWER_GROUPS = (
    ('core', 'اصلی', ('spray', 'shield', 'speed', 'trap', 'chain', 'color_bomb', 'grenade')),
    ('air', 'هوایی', ('airstrike', 'missile', 'meteor_shower', 'orbital_laser', 'paint_drones')),
    ('territory', 'قلمرو', ('allies', 'tornado', 'dome', 'reclaim_wave', 'color_virus', 'giant_robot')),
    ('tactics', 'تاکتیکی', ('freeze_opponent', 'emp_storm', 'teleport_portal', 'hologram_decoys')),
)
POWER_LOOKUP = {key: group for group, _label, keys in POWER_GROUPS for key in keys}
POWER_TITLES = {group: title for group, title, _keys in POWER_GROUPS}
POWER_KINDS = tuple(key for _group, _title, keys in POWER_GROUPS for key in keys)
POWER_DESCRIPTIONS = {
    'spray': 'پاشش مستقیم رنگ', 'shield': 'محافظت موقت بازیکن',
    'speed': 'افزایش سرعت حرکت', 'trap': 'قرار دادن تلهٔ رنگی',
    'chain': 'انفجار زنجیره‌ای رنگ', 'color_bomb': 'بمب رنگی فوری',
    'grenade': 'بمب انفجاری زمان‌دار', 'airstrike': 'باران رنگ از هواپیماها',
    'missile': 'موشک هدف‌گیر خودکار', 'meteor_shower': 'سقوط پیاپی شهاب‌های رنگی',
    'orbital_laser': 'پرتوی ماهواره‌ای رنگ', 'paint_drones': 'پهپادهای رنگ‌پاش',
    'allies': 'احضار نیروهای کمکی', 'tornado': 'گردباد متحرک رنگ',
    'dome': 'حفاظت از قلمرو', 'reclaim_wave': 'موج بازپس‌گیری خانه‌ها',
    'color_virus': 'گسترش زنجیره‌ای رنگ', 'giant_robot': 'ربات سنگین قلمرو',
    'freeze_opponent': 'توقف کوتاه حریف', 'emp_storm': 'اختلال در قدرت‌های حریف',
    'teleport_portal': 'انتقال سریع به نقطهٔ هدف',
    'hologram_decoys': 'بدل‌های گمراه‌کننده',
}

@dataclass(frozen=True)
class PowerDockLayout:
    aspect: float
    dual: bool
    bar_half: float
    bar_top: float
    bar_bottom: float
    tab_z: float
    tooltip_z: float
    icon_rows: tuple[float, ...]
    frame_half: float
    frame_height: float
    icon_half: float
    icon_height: float

    def x_positions(self, count: int) -> tuple[float, ...]:
        if count < 1 or count > 7:
            raise ValueError('Power category must have between 1 and 7 icons')
        spacing = min(.318, 2*(self.bar_half-.19)/max(1,count-1))
        return tuple((i-(count-1)/2)*spacing for i in range(count))


def layout_for(aspect: float, dual: bool) -> PowerDockLayout:
    if not isinstance(aspect,(float,int)) or not isfinite(aspect) or aspect <= 0:
        raise ValueError('Invalid aspect ratio')
    # The dock fits 4:3 through ultrawide, preserving field-of-play visibility.
    bar_half = min(1.38,max(.93,float(aspect)-.08))
    return PowerDockLayout(
        aspect=float(aspect), dual=bool(dual), bar_half=bar_half,
        bar_top=-.585 if dual else -.690,
        bar_bottom=-.995,
        tab_z=-.627 if dual else -.730,
        tooltip_z=-.455 if dual else -.565,
        icon_rows=(-.752,-.905) if dual else (-.877,),
        frame_half=.105 if dual else .120,
        frame_height=.072 if dual else .104,
        icon_half=.062 if dual else .085,
        icon_height=.062 if dual else .085,
    )


def power_info(match, owner: int, key: str) -> tuple[bool,float]:
    if key not in POWER_LOOKUP or owner not in (1,2):
        raise ValueError('Unknown power or player')
    if key == 'grenade':
        return bool(match.spec.grenade.enabled),float(match.grenade_cooldown[owner])
    if key == 'color_bomb':
        return bool(match.spec.color_bomb_enabled),float(match.bomb_cooldown[owner])
    enabled = (True if key in ('airstrike','missile','allies')
               else bool(getattr(match.spec.powers,key)))
    return enabled,float(match.power_cooldown[owner][key])


def power_ready(match, owner: int, key: str) -> bool:
    enabled, cooldown=power_info(match,owner,key)
    return (enabled and cooldown<=0 and not match.finished and not match.paused
            and getattr(match,'frozen_left',{1:0.,2:0.})[owner]<=0
            and (key in ('grenade','color_bomb') or
                 getattr(match,'emp_left',{1:0.,2:0.})[owner]<=0))


def status_text(match, owner: int, key: str) -> str:
    enabled, cooldown=power_info(match,owner,key)
    if not enabled:return 'غیرفعال'
    if match.finished:return 'مسابقه پایان یافته'
    if match.paused:return 'مسابقه متوقف است'
    if getattr(match,'frozen_left',{1:0.,2:0.})[owner]>0:return 'بازیکن منجمد شده'
    if key not in ('grenade','color_bomb') and getattr(match,'emp_left',{1:0.,2:0.})[owner]>0:
        return 'قدرت‌ها موقتاً مختل شده‌اند'
    if cooldown>0:return f'شارژ مجدد: {ceil(cooldown)} ثانیه'
    return 'آمادهٔ استفاده'
