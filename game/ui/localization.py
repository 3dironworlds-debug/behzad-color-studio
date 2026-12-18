"""Persian user-facing terminology; internal identifiers and LAN packets stay stable."""
from __future__ import annotations

VICTORY_NAMES = {'timed':'مسابقهٔ زمان‌دار','territory':'فتح درصدی قلمرو',
                 'score':'رسیدن به امتیاز هدف','survival':'نبرد بقا و طوفان'}
DIFFICULTY_NAMES = {'easy':'آسان','normal':'متوسط','hard':'سخت'}
POWER_NAMES = {'spray':'رنگ‌پاش','shield':'سپر','speed':'شتاب',
               'trap':'تله','chain':'زنجیره', 'airstrike':'باران هوایی', 'missile':'موشک هوشمند', 'allies':'نیروهای کمکی',
               'tornado':'گردباد رنگی', 'orbital_laser':'لیزر ماهواره‌ای', 'dome':'گنبد محافظ', 'reclaim_wave':'موج بازپس‌گیری',
               'color_virus':'ویروس رنگی', 'freeze_opponent':'انجماد حریف', 'emp_storm':'طوفان الکترومغناطیسی', 'teleport_portal':'دروازهٔ انتقال', 'meteor_shower':'شهاب‌باران رنگی', 'paint_drones':'پهپادهای رنگ‌پاش', 'hologram_decoys':'بدل‌های هولوگرامی', 'giant_robot':'ربات غول‌پیکر'}


def victory_name(key):
    return VICTORY_NAMES.get(key,'قانون نامشخص')


def difficulty_name(key):
    return DIFFICULTY_NAMES.get(key,'متوسط')


def cooldown_label(value):
    return 'آماده' if value<=0 else f'{int(value+.999)} ثانیه'

GRAPHICS_NAMES={'balanced':'متعادل','high':'بالا'}

def graphics_name(key):
    return GRAPHICS_NAMES.get(key,'متعادل')
