"""Panda3D DirectGUI; Persian is pre-rendered as texture for correct RTL shaping."""
from __future__ import annotations
from direct.gui.DirectGui import DirectButton, DirectFrame, DirectEntry
from direct.gui.OnscreenImage import OnscreenImage
from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode, TransparencyAttrib
from game.ui.textures import ui_texture
from game.ui.labels import label_texture
from game.ui.rtl_widgets import rtl_button, rtl_image
from game.ui.localization import victory_name, difficulty_name, POWER_NAMES, graphics_name
from game.core.powers import COOLDOWNS
from game.ui.power_dock import (POWER_GROUPS, POWER_KINDS, POWER_LOOKUP, POWER_TITLES,
    POWER_DESCRIPTIONS, layout_for, power_info, power_ready, status_text)
from game.ui.lobby_layout import VERSION, PANELS, Area, scale_for_aspect

class ChangeablePersianCaption:
    """Small dynamic HUD caption with change detection; avoids redraw per frame."""
    def __init__(self,parent,x,z,w,h,color=(236,247,255,255)):
        self.parent=parent;self.x=x;self.z=z;self.w=w;self.h=h;self.color=color
        self.image=None;self.value=None

    def setText(self,value):
        value=str(value)
        if value==self.value:return
        old=self.image
        self.image=rtl_image(self.parent,value or ' ',self.x,self.z,self.w,self.h,self.color)
        self.value=value
        if old is not None:old.destroy()

    def destroy(self):
        if self.image is not None:self.image.destroy();self.image=None

class Interface:
    def __init__(self,app):
        self.app=app
        self.base=app
        self.aspect=self.base.getAspectRatio()
        self.background=OnscreenImage(parent=app.aspect2d,image=ui_texture('branding','splash.jpg'),
            pos=(0,0,0),scale=(self.aspect,1,1))
        self.background.setTransparency(TransparencyAttrib.MAlpha)
        self.background.setBin('fixed',-100)
        self.buttons=[]
        self.overlay=[]
        self.hud=[]
        self.power_buttons=[]
        self.power_tabs=[]
        self.power_category='core'
        self._hovered_power=None
        self.lobby_root=None
        self.mode='menu'
        self.network_status_img=None
        self.network_status_text=''
        self.show_splash()
        self.base.taskMgr.doMethodLater(1.45,self._finish_splash,'splash-to-menu')

    def _finish_splash(self,task):
        if self.mode=='splash':self.build_menu()
        return task.done

    def show_splash(self):
        self.clear()
        self.mode='splash'
        self.background.show()
        self.overlay.append(OnscreenText(parent=self.base.aspect2d,
            text='BEHZAD COLOR TERRITORY',pos=(0,-.84),scale=.064,
            align=TextNode.ACenter,fg=(1,1,1,1),shadow=(0,0,0,1)))

    def picture(self,path,x,z,scale_x,scale_z, *, target=None):
        im=OnscreenImage(parent=target or self.base.aspect2d,image=ui_texture('ui',path),
            pos=(x,0,z),scale=(scale_x,1,scale_z))
        im.setTransparency(TransparencyAttrib.MAlpha)
        return im

    def button(self,name,x,z,handler,scale=.38,target=None):
        folder=lambda state:ui_texture('ui',f'btn_{name}_{state}.png')
        button=DirectButton(parent=target or self.base.aspect2d,relief=None,
            image=(folder('normal'),folder('pressed'),folder('hover'),folder('normal')),
            image_scale=(scale,1,scale*.235),
            frameSize=(-scale,scale,-scale*.245,scale*.245),
            pos=(x,0,z),command=handler,
            pressEffect=True,
        )
        self.buttons.append(button)
        return button

    def _remove(self,items):
        for el in reversed(items):el.destroy()
        items.clear()

    def clear(self):
        self._remove(self.buttons)
        self._remove(self.overlay)
        self._remove(self.hud)
        self.power_buttons=[]
        self.power_tabs=[]
        self._hovered_power=None
        self.network_status_img=None
        self.network_status_text=''
        self.lobby_root=None

    def build_menu(self):
        self.clear()
        self.mode='menu'
        self.background.show()
        x=0
        self.lobby_action('English / فارسی',0,.57,self.app.switch_language,width=.77,height=.115)
        self.button('start',x,.26,self.app.show_lobby,scale=.40)
        self.button('help',x,.00,self.app.show_help,scale=.40)
        self.button('about',x,-.26,self.app.show_about,scale=.40)
        self.button('exit',x,-.52,self.app.userExit,scale=.40)
        self.rtl_caption('دونفره محلی  |  تک‌نفره با هوش مصنوعی  |  طراحی اختصاصی میدان',0,-.91,1.3,.041)


    def rtl_caption(self,text,x,z,w=.9,h=.065,color=(236,247,255,255),target=None):
        img=rtl_image(target or self.base.aspect2d,text,x,z,w,h,color)
        self.overlay.append(img)
        return img

    def lobby_arrow(self,label,x,z,handler,target=None):
        button=DirectButton(parent=target or self.base.aspect2d,relief=None,
            text=label,text_scale=.12,text_fg=(.88,.98,1,1),
            text_shadow=(.05,.1,.22,1),
            frameSize=(-.14,.14,-.09,.09),frameColor=(.08,.28,.44,.96),
            pos=(x,0,z),command=handler,pressEffect=True)
        self.buttons.append(button)
        return button

    def _lobby_chrome(self):
        """A clean, title-free lobby background instead of the splash poster.

        Parent scaling preserves the designed three-card composition on 4:3
        and 16:9 windows. No label is placed on the background illustration.
        """
        self.clear()
        self.background.hide()
        self.lobby_root=DirectFrame(parent=self.base.aspect2d,relief=None,
            frameColor=(.026,.043,.10,1),frameSize=(-1.68,1.68,-1.0,1.0))
        self.lobby_root.setScale(scale_for_aspect(self.aspect))
        self.overlay.append(self.lobby_root)
        root=self.lobby_root
        self.overlay.append(DirectFrame(parent=root,relief=None,
            frameColor=(.00,.73,.91,.91),frameSize=(-1.66,1.66,.676,.69)))
        self.rtl_caption('جنگ قلمرو رنگی بهزاد',0,.85,.92,.075,target=root)
        self.rtl_caption('آماده‌سازی مسابقه',0,.725,.58,.044,
                         color=(149,216,241,255),target=root)
        self.rtl_caption(f'نسخهٔ {VERSION}',-1.38,.854,.24,.040,
                         color=(139,194,228,255),target=root)
        return root

    def _lobby_card(self,area,title,accent):
        root=self.lobby_root
        self.overlay.append(DirectFrame(parent=root,relief=None,
            frameColor=(.055,.088,.163,.97),
            frameSize=(-area.width/2,area.width/2,-area.height/2,area.height/2),
            pos=(area.x,0,area.z)))
        self.overlay.append(DirectFrame(parent=root,relief=None,
            frameColor=accent,
            frameSize=(-area.width/2+.035,area.width/2-.035,.662,.673),
            pos=(area.x,0,-.065)))
        self.rtl_caption(title,area.x,.54,.42,.054,target=root)

    def build_lobby(self):
        """Three fixed cards with no control overlap and no image-embedded words."""
        self.mode='lobby'
        root=self._lobby_chrome()
        self.mode='lobby'
        self._lobby_card(PANELS['game_mode'],'نوع مسابقه',(.10,.74,.97,1))
        self._lobby_card(PANELS['match'],'تنظیم میدان',(.58,.44,.98,1))
        self._lobby_card(PANELS['launch'],'شروع بازی',(1.,.52,.21,1))

        modes=getattr(self.app,'available_modes',('local_two_players','solo_ai','lan'))
        if 'local_two_players' in modes:
            self.lobby_action('دونفره محلی',-1.095,.32,
            lambda:self.app.lobby_match_mode('local_two_players'),
            selected=self.app.lobby.mode=='local_two_players',target=root,width=.84)
        if 'solo_ai' in modes:
            self.lobby_action('تک‌نفره با رایانه',-1.095,.13,
            lambda:self.app.lobby_match_mode('solo_ai'),
            selected=self.app.lobby.mode=='solo_ai',target=root,width=.84)
        if self.app.lobby.mode=='solo_ai' and 'solo_ai' in modes:
            self.lobby_action('سختی: '+difficulty_name(self.app.lobby.ai_difficulty),
                -1.095,-.085,lambda:self.app.lobby_ai_difficulty(1),target=root,width=.84)
        else:
            self.rtl_caption('کنترل دو بازیکن با یک رایانه',-1.095,-.084,.45,.040,
                color=(153,204,229,255),target=root)
        if 'lan' in modes:
            self.rtl_caption('بازی از طریق شبکهٔ محلی',-1.095,-.247,.43,.043,target=root)
            self.lobby_action('ساخت اتاق شبکه',-1.095,-.411,self.app.host_lan,target=root,width=.84)
            self.lobby_action('پیوستن به اتاق',-1.095,-.580,self.app.join_lan_screen,target=root,width=.84)

        # A small photographic vignette is deliberately CROPPED from the
        # decorative splash: no existing title or lettering leaks into UI.
        self.overlay.append(OnscreenImage(parent=root,
            image=ui_texture('ui','lobby_arena_preview.png'),
            pos=(0,0,.24),scale=(.467,1,.186)))
        self.rtl_caption('نقشهٔ انتخاب‌شده',0,-.010,.44,.039,
                         color=(148,195,228,255),target=root)
        self.lobby_arrow('‹',-.428,-.148,lambda:self.app.lobby_next_map(-1),target=root)
        self.lobby_arrow('›', .428,-.148,lambda:self.app.lobby_next_map(1),target=root)
        self.rtl_caption(self.app.lobby.level_name,0,-.149,.299,.048,
                         color=(255,222,162,255),target=root)
        self.rtl_caption('قانون پیروزی',0,-.280,.38,.044,target=root)
        self.lobby_action(victory_name(self.app.lobby.victory_mode),0,-.412,
                          lambda:self.app.lobby_victory(1),target=root,width=.86)
        self.rtl_caption('زمان مسابقه',0,-.542,.32,.042,target=root)
        self.lobby_arrow('−',-.398,-.648,lambda:self.app.lobby_duration(-1),target=root)
        self.lobby_arrow('+', .398,-.648,lambda:self.app.lobby_duration(1),target=root)
        m,sec=divmod(self.app.lobby.duration,60)
        self.overlay.append(OnscreenText(parent=root,text=f'{m:02d}:{sec:02d}',
            pos=(0,-.670),scale=.060,align=TextNode.ACenter,
            fg=(.77,.95,1,1),shadow=(0,0,0,1)))

        mode=('تک‌نفره در برابر هوش مصنوعی' if self.app.lobby.mode=='solo_ai'
              else 'دونفره روی یک رایانه')
        self.rtl_caption(mode,1.095,.305,.445,.047,target=root,
                         color=(134,222,248,255))
        self.rtl_caption('نقشه، قانون و زمان از ستون وسط',1.095,.137,.454,.041,
                         color=(164,190,224,255),target=root)
        self.rtl_caption('انتخاب شده‌اند',1.095,.065,.365,.039,
                         color=(164,190,224,255),target=root)
        self.lobby_action('کیفیت: '+graphics_name(self.app.game_settings.get('graphics_quality','balanced')),
                          1.095,-.161,self.app.lobby_quality,target=root,width=.84)
        if 'local_two_players' in modes or 'solo_ai' in modes:
            self.lobby_action('شروع مسابقه',1.095,-.448,self.app.begin_match,
                              selected=True,target=root,width=.84,height=.155)
        else:
            self.rtl_caption('مسابقه را از اتاق LAN آغاز کنید',1.095,-.448,.48,.045,target=root)
        self.rtl_caption('برای شروع، همین دکمه را بزنید',1.095,-.626,.43,.038,
                         color=(163,198,222,255),target=root)
        self.lobby_action('بازگشت به منو',-1.095,-.735,self.app.back_to_menu,
                          target=root,width=.84,height=.090)
        self.rtl_caption('دو کامپیوتر: ابتدا ایجاد اتاق یا پیوستن به اتاق را انتخاب کنید',
                         0,-.911,1.33,.034,color=(165,217,238,255),target=root)

    def lobby_action(self,label,x,z,action,selected=False,target=None,width=.56,height=.135):
        button=rtl_button(target or self.base.aspect2d,label,x,z,action,
                          width=width,height=height,selected=selected)
        self.buttons.append(button)
        return button

    def _net_panel(self,title,subtitle):
        self.mode='host_lobby' if title=='ایجاد اتاق LAN' else 'join_lobby'
        root=self._lobby_chrome()
        self.mode='host_lobby' if title=='ایجاد اتاق LAN' else 'join_lobby'
        self._lobby_card(Area(0,-.065,2.75,1.38),
                         title,(.12,.8,.97,1))
        self.rtl_caption(subtitle,0,.39,.84,.046,color=(145,221,253,255),target=root)
        self.update_network_status(self.app.net_status)

    def update_network_status(self,text):
        if self.mode not in ('host_lobby','join_lobby') or self.network_status_text==text:return
        self.network_status_text=text
        if self.network_status_img:
            self.network_status_img.destroy()
            if self.network_status_img in self.overlay:self.overlay.remove(self.network_status_img)
        self.network_status_img=self.rtl_caption(text or ' ',0,.245,1.10,.055,
                                                  color=(255,232,165,255),target=self.lobby_root)

    def build_host_lobby(self):
        self._net_panel('ایجاد اتاق LAN','میزبان: بازیکن آبی — کنترل WASD')
        root=self.lobby_root
        ips=self.app.local_network_ips()
        self.rtl_caption('IP میزبان: '+(', '.join(ips) if ips else 'با ipconfig پیدا کنید'),
                         0,.103,1.13,.048,target=root)
        self.rtl_caption('نقشه: '+self.app.lobby.level_name+'  |  زمان: '+str(self.app.lobby.duration)+' ثانیه',
                         0,-.08,1.18,.048,target=root)
        self.rtl_caption('شرط پیروزی: '+victory_name(self.app.lobby.victory_mode),
                         0,-.204,1.10,.048,target=root)
        ready=self.app.lan_ready
        self.rtl_caption('میزبان: '+('آماده' if ready.host else 'در انتظار')+
                         '  |  مهمان: '+('آماده' if ready.guest else 'در انتظار'),
                         0,-.346,1.09,.047,target=root)
        self.lobby_action('لغو آمادگی میزبان' if ready.host else 'میزبان آماده‌ام',
                          -.54,-.532,self.app.toggle_lan_ready,target=root,width=.95)
        if ready.can_start(self.app.peer_connected):
            self.lobby_action('شروع مسابقه',.54,-.532,self.app.host_begin_match,
                              selected=True,target=root,width=.95)
        else:
            self.rtl_caption('برای شروع، هر دو بازیکن باید آماده باشند',.54,-.533,.46,.049,target=root)
        self.lobby_action('انصراف',0,-.728,self.app.back_to_menu,target=root,width=.78)

    def build_join_lobby(self):
        self._net_panel('ورود به مسابقه LAN','مهمان: بازیکن نارنجی — WASD و آیکون قدرت‌ها')
        root=self.lobby_root
        discovered=self.app.discovered_hosts()
        current_ip=(self.app.net.host if self.app.net and self.app.net.host else
                    next(iter(discovered),'192.168.1.100'))
        self.rtl_caption('آدرس IP رایانهٔ میزبان',0,.110,.62,.046,target=root)
        entry=DirectEntry(parent=root,initialText=current_ip,
            scale=.060,numLines=1,width=21,focus=0,
            text_fg=(.93,.97,1,1),frameColor=(.08,.18,.30,1),
            pos=(-.615,0,-.064),suppressKeys=1)
        self.buttons.append(entry)
        self.lobby_action('اتصال',-.55,-.276,lambda e=entry:self.app.join_lan(e.get()),
                          target=root,width=.95)
        self.lobby_action('جست‌وجوی میزبان',.55,-.276,self.app.refresh_lan_hosts,
                          target=root,width=.95)
        if self.app.peer_connected:
            ready=self.app.lan_ready
            self.rtl_caption('میزبان: '+('آماده' if ready.host else 'در انتظار')+
                             ' | مهمان: '+('آماده' if ready.guest else 'در انتظار'),
                             0,-.436,1.08,.047,target=root)
            self.lobby_action('لغو آمادگی من' if ready.guest else 'آماده‌ام',
                              0,-.581,self.app.toggle_lan_ready,target=root,width=.92)
        else:
            self.rtl_caption('پس از اتصال، دکمهٔ آماده‌ام فعال می‌شود',
                             0,-.550,.83,.041,target=root)
        self.lobby_action('بازگشت به منو',0,-.738,self.app.back_to_menu,target=root,width=.8)

    def build_hud(self):
        self.clear()
        self.mode='playing'
        self.background.hide()
        y=.885
        hud_x=min(1.16,max(.66,self.aspect-.52))
        panel_width=min(.36,max(.29,self.aspect*.22))
        for name,x in (('blue',-hud_x),('orange',hud_x),('time',0)):
            self.hud.append(self.picture(f'panel_{name}.png',x,y,panel_width,.103))

        self.ownership_back=DirectFrame(parent=self.base.aspect2d,relief=None,
            frameColor=(.07,.10,.21,.92),frameSize=(-.84,.84,-.019,.019),pos=(0,0,.722))
        self.ownership_blue=DirectFrame(parent=self.ownership_back,relief=None,
            frameColor=(.06,.72,1,1),frameSize=(-.81,0,-.012,.012))
        self.ownership_orange=DirectFrame(parent=self.ownership_back,relief=None,
            frameColor=(1,.42,.08,1),frameSize=(0,.81,-.012,.012))
        self.hud.append(self.ownership_back)

        self.score1=OnscreenText(parent=self.base.aspect2d,text='1',pos=(-hud_x,.816),
            scale=.080,align=TextNode.ACenter,fg=(.55,.93,1,1),shadow=(0,0,0,1),mayChange=True)
        self.score2=OnscreenText(parent=self.base.aspect2d,text='1',pos=(hud_x,.816),
            scale=.080,align=TextNode.ACenter,fg=(1,.81,.49,1),shadow=(0,0,0,1),mayChange=True)
        self.timer=OnscreenText(parent=self.base.aspect2d,text='03:00',pos=(0,.813),
            scale=.073,align=TextNode.ACenter,fg=(1,1,1,1),shadow=(0,0,0,1),mayChange=True)
        self.hud += [self.score1,self.score2,self.timer]

        self.health_bars={}
        self.health_numbers={}
        for player,x,shade in ((1,-hud_x,(.10,.82,1.,1)),(2,hud_x,(1.,.48,.12,1))):
            back=DirectFrame(parent=self.base.aspect2d,relief=None,
                frameColor=(.055,.08,.16,.94),frameSize=(-.185,.185,-.017,.017),
                pos=(x,0,.640))
            bar=DirectFrame(parent=back,relief=None,frameColor=shade,
                frameSize=(-.176,.176,-.010,.010))
            hp=ChangeablePersianCaption(self.base.aspect2d,x,.568,.48,.031,
                color=(235,251,255,255))
            self.hud.extend((back,hp))
            self.health_bars[player]=bar
            self.health_numbers[player]=hp

        self.rule_status=ChangeablePersianCaption(self.base.aspect2d,0,.662,.64,.030,color=(255,224,137,255))
        self.hud.append(self.rule_status)
        self.lan_metrics=OnscreenText(parent=self.base.aspect2d,text='',pos=(0,.598),
            scale=.032,align=TextNode.ACenter,fg=(.62,.93,1,1),shadow=(0,0,0,1),mayChange=True)
        self.hud.append(self.lan_metrics)

        # Modern category dock: seven large icons maximum instead of squeezing
        # all 22 into a single unreadable row. All existing PNGs remain intact.
        teams=((2,) if self.app.network_mode=='client' else
               (1,) if self.app.network_mode=='host' or self.app.ai else (1,2))
        dock=layout_for(self.aspect,len(teams)==2)
        self.power_dock_layout=dock
        self.power_buttons=[]
        self.power_tabs=[]
        self.power_panel=DirectFrame(parent=self.base.aspect2d,relief=None,
            frameColor=(.024,.044,.087,.94),
            frameSize=(-dock.bar_half,dock.bar_half,dock.bar_bottom,dock.bar_top))
        self.hud.append(self.power_panel)
        dock_image=OnscreenImage(parent=self.power_panel,
            image=ui_texture('ui','hud','power_dock_panel.png'),
            pos=(0,0,(dock.bar_bottom+dock.bar_top)/2),
            scale=(dock.bar_half,1,(dock.bar_top-dock.bar_bottom)/2))
        dock_image.setTransparency(TransparencyAttrib.MAlpha)
        dock_image.setLightOff()
        self.hud.append(DirectFrame(parent=self.power_panel,relief=None,
            frameColor=(.06,.69,.82,.70),
            frameSize=(-dock.bar_half+.025,dock.bar_half-.025,
                       dock.bar_top-.006,dock.bar_top-.002)))
        # The active selection is shared on a local two-player machine: only
        # one mouse operates the dock. LAN host and guest get their own row.
        for idx,(category,title,_keys) in enumerate(POWER_GROUPS):
            tx=(1.5-idx)*.425
            tab=DirectButton(parent=self.power_panel,relief=None,
                text='',frameSize=(-.196,.196,-.033,.033),pos=(tx,0,dock.tab_z),
                frameColor=(.085,.147,.244,.94),
                command=lambda cat=category:self.select_power_category(cat),
                pressEffect=False)
            rtl_image(tab,title,0,-.002,.155,.021,(231,244,255,255))
            self.power_tabs.append((category,tab))

        for row,team in enumerate(teams):
            z=dock.icon_rows[row]
            team_accent=(.09,.74,1.,.95) if team==1 else (1.,.53,.13,.95)
            if len(teams)==2:
                team_label=rtl_image(self.power_panel,
                    'آبی' if team==1 else 'نارنجی',
                    -dock.bar_half+.096,z,.075,.032,
                    (151,229,255,255) if team==1 else (255,192,121,255))
            for _category,_title,kinds in POWER_GROUPS:
                positions=dock.x_positions(len(kinds))
                for idx,kind in enumerate(kinds):
                    x=positions[idx]
                    outer=DirectFrame(parent=self.power_panel,relief=None,
                        frameSize=(-dock.frame_half,dock.frame_half,
                                   -dock.frame_height,dock.frame_height),
                        pos=(x,0,z),frameColor=(.18,.33,.48,.96))
                    DirectFrame(parent=outer,relief=None,
                        frameSize=(-dock.frame_half+.004,dock.frame_half-.004,
                                   -dock.frame_height+.004,dock.frame_height-.004),
                        frameColor=(.033,.064,.111,.97))
                    tex=ui_texture('ui','powers',kind+'.png')
                    icon=DirectButton(parent=outer,relief=None,image=tex,
                        image_scale=(dock.icon_half,1,dock.icon_height),
                        pos=(0,0,.012 if len(teams)==1 else .008),
                        frameSize=(-dock.frame_half+.007,dock.frame_half-.007,
                                   -dock.frame_height+.016,dock.frame_height-.009),
                        command=lambda p=team,k=kind:self._click_power(p,k),
                        pressEffect=False)
                    # Slim recharge indicator BELOW the illustration; there is
                    # never a number or a large grey mask over the artwork.
                    track=DirectFrame(parent=outer,relief=None,
                        frameSize=(-dock.frame_half+.011,dock.frame_half-.011,
                                   -dock.frame_height+.006,-dock.frame_height+.017),
                        frameColor=(.10,.17,.24,1))
                    bar=DirectFrame(parent=outer,relief=None,
                        frameSize=(-dock.frame_half+.011,dock.frame_half-.011,
                                   -dock.frame_height+.006,-dock.frame_height+.017),
                        frameColor=team_accent)
                    dot=DirectFrame(parent=outer,relief=None,
                        frameSize=(dock.frame_half-.024,dock.frame_half-.011,
                                   dock.frame_height-.025,dock.frame_height-.012),
                        frameColor=(.29,1.,.66,1.))
                    from direct.gui import DirectGuiGlobals as DGG
                    icon.bind(DGG.ENTER,
                        lambda event,p=team,k=kind:self._show_power_tooltip(p,k))
                    icon.bind(DGG.EXIT,
                        lambda event,p=team,k=kind:self._hide_power_tooltip(p,k))
                    self.power_buttons.append((team,kind,icon,bar,outer,dot))

        # The tooltip exists only while hovering. A second line describes the
        # ability, so no permanent explanatory paragraph covers the arena.
        self.power_tooltip_panel=DirectFrame(parent=self.base.aspect2d,
            relief=None,frameColor=(.035,.070,.134,.97),
            frameSize=(-.56,.56,-.063,.063),pos=(0,0,dock.tooltip_z))
        self.hud.append(self.power_tooltip_panel)
        self.power_hint=ChangeablePersianCaption(self.power_tooltip_panel,
            0,.024,.51,.028,color=(241,251,255,255))
        self.power_detail=ChangeablePersianCaption(self.power_tooltip_panel,
            0,-.022,.51,.022,color=(165,215,239,255))
        self.power_tooltip_panel.hide()
        if self.power_category not in POWER_TITLES:
            self.power_category='core'
        self.select_power_category(self.power_category)

    def select_power_category(self,category):
        """Change the visible power group without altering any match state."""
        if category not in POWER_TITLES:return
        self.power_category=category
        self._hovered_power=None
        if hasattr(self,'power_tooltip_panel'):
            self.power_tooltip_panel.hide()
        for key,tab in self.power_tabs:
            tab['frameColor']=((.07,.39,.54,.99) if key==category
                               else (.073,.127,.218,.96))
        for team,kind,icon,bar,outer,dot in self.power_buttons:
            if POWER_LOOKUP[kind]==category:outer.show()
            else:outer.hide()
        match=getattr(self.app,'match',None)
        if match is not None and self.mode=='playing':
            self._update_power_states(match)

    def _click_power(self,team,kind):
        match=getattr(self.app,'match',None)
        if match is None or self.mode!='playing' or not power_ready(match,team,kind):
            return
        self.app.activate_power_from_hud(team,kind)

    def _show_power_tooltip(self,team,kind):
        match=getattr(self.app,'match',None)
        if match is None or self.mode!='playing' or POWER_LOOKUP[kind]!=self.power_category:
            return
        self._hovered_power=(team,kind)
        self._refresh_power_tooltip(match)
        self.power_tooltip_panel.show()

    def _hide_power_tooltip(self,team,kind):
        if self._hovered_power==(team,kind):
            self._hovered_power=None
            self.power_tooltip_panel.hide()

    def _refresh_power_tooltip(self,match):
        hovered=self._hovered_power
        if hovered is None:return
        team,kind=hovered
        name=POWER_NAMES.get(kind,{'color_bomb':'بمب رنگی',
            'grenade':'بمب زمان‌دار'}.get(kind,kind))
        side='آبی' if team==1 else 'نارنجی'
        self.power_hint.setText(f'{name} | {side} | {status_text(match,team,kind)}')
        self.power_detail.setText(POWER_DESCRIPTIONS.get(kind,''))

    def _update_power_states(self,match):
        for team,kind,button,bar,outer,dot in self.power_buttons:
            if POWER_LOOKUP[kind]!=self.power_category:continue
            enabled,cd=power_info(match,team,kind)
            ready=power_ready(match,team,kind)
            if kind=='color_bomb':total=22.0
            elif kind=='grenade':total=float(match.spec.grenade.cooldown)
            else:total=COOLDOWNS[kind]
            fraction=0.0 if not enabled else max(0.0,min(1.0,1.0-cd/max(.01,total)))
            half=self.power_dock_layout.frame_half-.011
            height=self.power_dock_layout.frame_height
            bar['frameSize']=(-half,-half+2*half*fraction,
                              -height+.006,-height+.017)
            team_color=(.10,.79,1.,1.) if team==1 else (1.,.59,.17,1.)
            if ready:
                button.setColorScale(1,1,1,1)
                outer['frameColor']=team_color
                dot['frameColor']=(.35,1.,.68,1.)
                bar['frameColor']=team_color
            elif not enabled:
                button.setColorScale(.50,.55,.62,.93)
                outer['frameColor']=(.16,.20,.27,.94)
                dot['frameColor']=(.31,.35,.40,1.)
                bar['frameColor']=(.27,.30,.35,1.)
            else:
                button.setColorScale(.65,.72,.83,.97)
                outer['frameColor']=(.21,.29,.40,.95)
                dot['frameColor']=(1.,.67,.27,1.)
                bar['frameColor']=team_color
        if self._hovered_power is not None:
            self._refresh_power_tooltip(match)

    def update_hud(self,match):
        if self.mode!='playing':return
        net=self.app.net
        if net is not None and self.app.network_mode!='local':
            data=net.diagnostics()
            rx=data['bytes_received']/1024
            tx=data['bytes_sent']/1024
            self.lan_metrics.setText(
                f'LAN {"OK" if data["connected"] else "WAIT"} | RX {rx:.0f}K | TX {tx:.0f}K')
        else:
            self.lan_metrics.setText('')
        mode=match.spec.match_rules
        status='' if mode.victory_mode=='timed' else victory_name(mode.victory_mode)
        if mode.victory_mode=='survival':
            status+=f'  |  موج {match.wave_number}  |  خطرها {len(match.hazards)}'
        self.rule_status.setText(status)
        maximum=match.spec.grenade.max_health
        for player in (1,2):
            hp=match.health[player]
            right=-.176+.352*hp/maximum
            self.health_bars[player]['frameSize']=(-.176,right,-.010,.010)
            self.health_bars[player]['frameColor']=((.95,.22,.22,1.) if hp<=maximum*.25 else
                (.10,.82,1.,1.) if player==1 else (1.,.48,.12,1.))
            self.health_numbers[player].setText(f'جان {hp} / {maximum}')
        total=max(1,match.score[1]+match.score[2])
        extent=-.81+1.62*match.score[1]/total
        self.ownership_blue['frameSize']=(-.81,extent,-.012,.012)
        self.ownership_orange['frameSize']=(extent,.81,-.012,.012)
        self.score1.setText(str(match.score[1]))
        self.score2.setText(str(match.score[2]))
        seconds=int(match.remaining+.999)
        self.timer.setText(f'{seconds//60:02d}:{seconds%60:02d}')
        # Update only the visible category; tooltips carry the precise count.
        self._update_power_states(match)


    def _dim(self):
        self.overlay.append(DirectFrame(parent=self.base.aspect2d,
            frameColor=(.025,.035,.115,.89),frameSize=(-self.aspect,self.aspect,-1,1),
            relief=None))

    def show_about(self):
        self._remove(self.buttons)
        self._remove(self.overlay)
        self._dim()
        self.overlay.append(self.picture('about.png',0,.07,.90,.58))
        self.button('back',0,-.69,self.app.back_to_menu,scale=.36)
        self.mode='about'

    def show_help(self):
        self._remove(self.buttons)
        self._remove(self.overlay)
        self._dim()
        self.overlay.append(DirectFrame(parent=self.base.aspect2d,relief=None,
            frameColor=(.044,.070,.15,.99),frameSize=(-1.15,1.15,-.63,.70)))
        help_lines=[
            ('راهنمای مسابقه',.53,.92,.09),
            ('حرکت بازیکن آبی: WASD',.30,.92,.052),
            ('حرکت بازیکن نارنجی در مسابقه محلی: کلیدهای جهت‌دار',.15,.99,.049),
            ('قدرت‌ها از آیکون‌های پایین صفحه با کلیک موس فعال می‌شوند.',0,.99,.048),
            ('هر قدرت پس از استفاده، به شارژ مجدد نیاز دارد.',-.15,.94,.047),
            ('در LAN هر بازیکن ردیف آیکون مخصوص خودش را می‌بیند.',-.30,.94,.046),
            ('کلید P: مکث  |  کلید C: دوربین  |  کلید Esc: بازگشت',-.45,.99,.045),
        ]
        for text,z,width,height in help_lines:self.rtl_caption(text,0,z,width,height)
        self.button('back',0,-.78,self.app.close_help,scale=.36)
        self.mode='help'

    def show_pause(self):
        self._remove(self.buttons)
        self._remove(self.overlay)
        self._dim()
        self.overlay.append(self.picture('text_paused.png',0,.35,.92,.16))
        self.button('continue',0,-.05,self.app.toggle_pause,scale=.42)
        self.button('menu',0,-.38,self.app.back_to_menu,scale=.42)
        self.mode='paused'

    def show_end(self,winner):
        self._remove(self.buttons)
        self._remove(self.overlay)
        self._dim()
        self.overlay.append(self.picture('text_ended.png',0,.54,.87,.13))
        image='text_blue_wins.png' if winner==1 else 'text_orange_wins.png' if winner==2 else 'text_draw.png'
        self.overlay.append(self.picture(image,0,.20,.91,.14))
        if self.app.match and self.app.match.finish_reason=='health':
            self.rtl_caption('پایان مسابقه: جان حریف با انفجار بمب به صفر رسید',0,-.02,1.15,.049)
        self.button('again',0,-.21,self.app.begin_match,scale=.43)
        self.button('menu',0,-.52,self.app.back_to_menu,scale=.43)
        self.mode='finished'

    def resize(self):
        new=self.base.getAspectRatio()
        if abs(new-self.aspect)<.005:return
        self.aspect=new
        self.background.setScale(self.aspect,1,1)
        if self.mode=='menu':self.build_menu()
        elif self.mode=='lobby':self.build_lobby()
        elif self.mode=='host_lobby':self.build_host_lobby()
        elif self.mode=='join_lobby':self.build_join_lobby()
        elif self.mode=='playing':self.build_hud()
        elif self.mode=='finished':self.build_hud();self.show_end(self.app.match.winner)
        elif self.mode=='paused':self.build_hud();self.show_pause()
        elif self.mode=='help':self.show_help()
        elif self.mode=='about':self.show_about()
