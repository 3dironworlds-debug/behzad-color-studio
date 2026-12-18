"""Sleek playful procedural robot runners and animation."""
from __future__ import annotations
import math
from panda3d.core import Vec4, Material, CardMaker, TransparencyAttrib
from game.player.orientation import model_heading, glb_visual_heading
from game.core.animation import RunnerMotion
from game.core.visual_polish import secondary_pose
from game.player.rigged_assets import try_attach_actor
from game.player.animation_layers import MotionAccents
from game.player.skeletal_animation import SkeletalAnimationController
from game.player.cinematic_performance import CinematicPerformance
from game.territory.material_profiles import configure_material

class Robot:
    def __init__(self,scene,number,source):
        self.scene=scene
        self.number=number
        self.source=source
        self.root=scene.root.attachNewNode(f'runner_{number}')
        self.pose=self.root.attachNewNode('animated-body')
        main=(0.045,0.58,1.0,1) if number==1 else (1.0,.39,.055,1)
        highlight=(.30,.9,1.0,1) if number==1 else (1,.75,.30,1)
        self.color=main
        self.highlight=highlight
        # Fixed-pipeline ceramic armor and polished glass accents. These
        # materials add specular highlights without requiring PBR shaders.
        self.armor_material=Material()
        tier=self.scene.base.game_settings.get('graphics_quality','balanced')
        configure_material(self.armor_material,'ceramic',tier)
        self.visor_material=Material()
        configure_material(self.visor_material,'visor',tier)
        self.body=scene.add_sphere(self.pose,0,.0,1.1,scale=(.55,.46,.64),color=(.78,.87,.99,1))
        self.body.setMaterial(self.armor_material)
        # Limited physical armor details - these pieces remain children of the
        # visual pose only, so hitboxes, score, speed and networking are intact.
        self.belt=scene.add_box(self.pose,0,-.01,.87,size=(.72,.61,.13),color=(.12,.19,.32,1))
        for sgn in (-1,1):
            scene.add_box(self.pose,sgn*.42,-.29,1.20,size=(.16,.12,.38),color=highlight)
            scene.add_sphere(self.pose,sgn*.50,-.23,.98,scale=(.15,.15,.18),color=(.81,.93,1.,1))
        scene.add_sphere(self.pose,0,-.1,1.22,scale=(.48,.42,.52),color=main)
        self.helmet=self.pose.attachNewNode('helmet-gimbal')
        scene.add_sphere(self.helmet,0,0,2.05,scale=(.69,.59,.61),color=(.91,.95,1,1))
        scene.add_sphere(self.helmet,0,-.07,2.10,scale=(.61,.54,.52),color=main)
        scene.add_sphere(self.helmet,0,-.54,2.11,scale=(.51,.11,.23),color=(.035,.075,.19,1))
        scene.add_sphere(self.helmet,-.20,-.647,2.15,scale=(.13,.025,.09),color=(.60,1,1,1))
        scene.add_sphere(self.helmet,.20,-.647,2.15,scale=(.13,.025,.09),color=(.60,1,1,1))
        # Floating accent fins and stepped ceramic shoulder shells.
        for side in (-1,1):
            scene.add_box(self.pose,side*.43,-.28,1.41,size=(.14,.10,.53),color=highlight)
            scene.add_sphere(self.helmet,side*.49,.01,2.31,scale=(.13,.27,.17),color=(.82,.94,1,1))
        # Antennae, headphones, shoulder hubs, foot pads
        scene.add_sphere(self.pose,-.65,0,2.05,scale=(.14,.30,.30),color=highlight)
        scene.add_sphere(self.pose,.65,0,2.05,scale=(.14,.30,.30),color=highlight)
        scene.add_box(self.pose,0,0,2.69,size=(.09,.09,.25),color=(.75,.86,1,1))
        scene.add_sphere(self.pose,0,0,2.85,scale=(.14,.14,.14),color=highlight)
        self.left_arm=self.pose.attachNewNode('left_arm')
        self.right_arm=self.pose.attachNewNode('right_arm')
        for arm,sgn in ((self.left_arm,-1),(self.right_arm,1)):
            arm.setPos(sgn*.60,0,1.45)
            scene.add_sphere(arm,sgn*.16,-.02,-.16,scale=(.23,.24,.34),color=(.85,.91,.98,1))
            scene.add_sphere(arm,sgn*.18,-.10,-.43,scale=(.23,.25,.21),color=main)
        # Separate upper-arm shoulder caps and compact elbow joints.
        for side,arm in ((-1,self.left_arm),(1,self.right_arm)):
            scene.add_sphere(arm,side*.13,0,.02,scale=(.28,.29,.22),color=highlight)
            scene.add_box(arm,side*.16,-.07,-.28,size=(.12,.23,.19),color=(.17,.25,.41,1))
        self.left_foot=self.pose.attachNewNode('left_leg')
        self.right_foot=self.pose.attachNewNode('right_leg')
        for foot,sgn in ((self.left_foot,-1),(self.right_foot,1)):
            foot.setPos(sgn*.29,-.02,.60)
            scene.add_sphere(foot,0,0,-.19,scale=(.22,.22,.35),color=(.83,.86,.97,1))
            scene.add_sphere(foot,0,-.13,-.43,scale=(.30,.40,.16),color=main)
            scene.add_sphere(foot,0,-.21,-.33,scale=(.20,.09,.11),color=highlight)
        # Signature chest core, glowing helmet seam and animated exhausts.
        self.core=scene.add_sphere(self.pose,0,-.52,1.17,
                 scale=(.18,.07,.18),color=highlight)
        self.core.setLightOff()
        self.visors=scene.add_ring(self.helmet,0,-.02,2.10,
                 major=.61,minor=.031,color=highlight)
        self.helmet.setMaterial(self.visor_material)
        self.visors.setP(90)
        self.visors.setLightOff()
        self.jet_left=scene.add_sphere(self.pose,-.29,.27,.28,
                 scale=(.11,.17,.23),color=highlight)
        self.jet_right=scene.add_sphere(self.pose,.29,.27,.28,
                 scale=(.11,.17,.23),color=highlight)
        self.jet_left.setLightOff();self.jet_right.setLightOff()
        self.ring=scene.add_ring(self.root,0,0,.16,major=.81,minor=.055,color=highlight)
        self.shadow=scene.add_sphere(self.root,0,0,.09,scale=(.65,.56,.025),color=(.06,.09,.20,.45))
        # Feathered transparent decal makes close contact shadows feel
        # softer even on GPUs where hardware shadow maps are disabled.
        self.contact_shadow=None
        try:
            from game.ui.textures import ui_texture
            card=CardMaker('soft_contact_shadow')
            card.setFrame(-.85,.85,-.85,.85)
            self.contact_shadow=self.root.attachNewNode(card.generate())
            self.contact_shadow.setP(-90)
            self.contact_shadow.setPos(0,0,.025)  # arena tile top is world z ~= .62
            self.contact_shadow.setTexture(ui_texture('textures','soft_contact_shadow.png'))
            self.contact_shadow.setTransparency(TransparencyAttrib.MAlpha)
            self.contact_shadow.setDepthWrite(False)
            self.contact_shadow.setLightOff()
            self.shadow.setColor(.04,.06,.12,.12)
        except (OSError,RuntimeError,ValueError,ImportError) as exc:
            print('[BCT] Soft contact texture unavailable:',exc)
        self.root.setPos(source.x,source.y,.62)
        self.phase=0
        self.motion=RunnerMotion()
        self.motion_accents=MotionAccents()
        self.last_heading=0
        self.current_x=source.x;self.current_y=source.y
        self.skinned_actor=None
        self.skinned_mount=None
        self._skinned_clip=None
        self._reaction_seconds=0.0
        self._previous_slow=False
        self.skeletal_animation=None
        self.cinematic_performance=CinematicPerformance()
        self._cinematic_glow=0.
        rig=try_attach_actor(self.root, number)
        if rig is not None:
            self.skinned_actor,self.skinned_mount,self.rig_spec=rig
            self.pose.hide()  # The optional Actor replaces ONLY the visible robot mesh.
            self.skeletal_animation=SkeletalAnimationController(self.skinned_actor, self.rig_spec.clips, walk_cadence=self.rig_spec.walk_cadence,
                 walk_fade_in=self.rig_spec.walk_fade_in,walk_fade_out=self.rig_spec.walk_fade_out,
                 hit_fade_in=self.rig_spec.hit_fade_in,hit_fade_out=self.rig_spec.hit_fade_out)


    def update(self,dt,now):
        target=self.source
        alpha=1-math.exp(-dt*21)
        self.current_x+=(target.x-self.current_x)*alpha
        self.current_y+=(target.y-self.current_y)*alpha
        self.root.setPos(self.current_x,self.current_y,.62)
        diff=((target.heading-self.last_heading+180)%360)-180
        self.last_heading=(self.last_heading+diff*min(1,dt*13))%360
        # The drawn eyes/face point toward local -Y, but the movement heading
        # assumes Panda3D's conventional +Y forward. Correct the VISUAL
        # orientation only; world movement and network headings stay unchanged.
        self.pose.setH(model_heading(self.last_heading))
        if self.skinned_mount is not None:
            self.skinned_mount.setH(glb_visual_heading(self.last_heading, self.rig_spec.forward_offset)
                                   if self.rig_spec.embedded else model_heading(self.last_heading)+self.rig_spec.forward_offset)

        boosted=self.scene.session.speed_left[self.number]>0
        slowed=self.scene.session.slow_left[self.number]>0
        pose=self.motion.advance(dt,target.moving,boosted=boosted,slowed=slowed)
        self.phase=self.motion.stride
        accents=self.motion_accents.step(dt,bool(target.moving),diff,boosted=boosted,slowed=slowed)
        energy=pose['activity']
        if self.skeletal_animation is not None:
            # The genuine authored Idle_Subtle / Walk / Hit animations are
            # mixed per frame. No game-state or network position is modified.
            if slowed and not self._previous_slow:
                self.play_reaction('knockback')
            self._previous_slow=slowed
            clip = 'run' if target.moving and not self.scene.session.finished else 'idle'
            self._skinned_clip = self.rig_spec.clips[clip]
            mixed = self.skeletal_animation.update(
                dt,moving=bool(target.moving),activity=energy,heading_delta=diff,
                boosted=boosted,slowed=slowed,finished=self.scene.session.finished,
                won=self.scene.session.winner==self.number,now=now)
            # Visual-only body language: the logical root, hitboxes, tile
            # ownership and authoritative LAN heading are never touched.
            cinematic=self.cinematic_performance.update(
                dt,moving=bool(target.moving),boosted=bool(boosted),
                finished=bool(self.scene.session.finished),
                won=bool(self.scene.session.winner==self.number),now=now)
            self.skinned_mount.setP(mixed.visual_lean+cinematic.pitch)
            self.skinned_mount.setR(mixed.turn_roll+cinematic.roll)
            self.skinned_mount.setZ(mixed.bounce+cinematic.lift)
            self.skinned_mount.setScale(cinematic.scale)
            # Team-colored floor halo, not mesh-tinting: preserve the GLB PBR atlas.
            self._cinematic_glow=cinematic.glow

        secondary=secondary_pose(self.phase,energy,now,boosted=boosted,slowed=slowed)
        self.pose.setZ(.045+pose['bounce']+secondary.idle_breath+accents['landing_bob'])
        self.pose.setR(pose['bank']+secondary.torso_roll*.35+accents['turn_bank'])
        self.helmet.setR(-pose['bank']*.72)
        self.helmet.setP(pose['head'])
        match=self.scene.session
        if match.finished:
            if match.winner==self.number:
                self.pose.setZ(.22+.28*abs(math.sin(now*6.4)))
                self.left_arm.setP(-55-12*math.sin(now*7))
                self.right_arm.setP(-55+12*math.sin(now*7))
            else:
                self.pose.setZ(-.06)
                self.pose.setP(10)
        else:
            # Forward lean on boost, heavy posture during slowing effects.
            self.pose.setP(accents['forward_lean'])
        self.left_foot.setP(pose['leg_angle'])
        self.helmet.setH(secondary.helmet_yaw)
        self.right_foot.setP(-pose['leg_angle'])
        self.left_foot.setZ(secondary.heel_lift_left)
        self.right_foot.setZ(secondary.heel_lift_right)
        if self.contact_shadow is not None:
            self.contact_shadow.setColorScale(1,1,1,.70+.25*energy)
        if not match.finished:
            self.left_arm.setP(pose['arm_angle'])
            self.right_arm.setP(-pose['arm_angle'])
        power_glow=1.0
        parent_match=self.scene.session
        if parent_match.shield_left[self.number]>0:
            power_glow=1.5
            self.ring.setColor(.90,.97,1,1)
        else:
            self.ring.setColor(*self.highlight)
        self.ring.setScale(power_glow*(1+.055*math.sin(now*3))*(1.+.18*self._cinematic_glow))
        glow=.12+(.15 if target.moving else 0)+.035*math.sin(self.phase)
        self.jet_left.setScale(.11,.17,.23+glow)
        self.jet_right.setScale(.11,.17,.23+glow)
        self.core.setScale(.18+glow*.2,.07,.18+glow*.2)

    def play_reaction(self, reaction='hit'):
        if self.skeletal_animation is None:
            return False
        activated=self.skeletal_animation.react(reaction)
        if activated:self.cinematic_performance.trigger(reaction)
        if activated:
            self._skinned_clip=self.rig_spec.clips[reaction]
        return activated

    def play_cinematic(self,event='power'):
        """Trigger a procedural visual accent without modifying game state."""
        self.cinematic_performance.trigger(event)
        return True

    def release(self):
        """Release Actor animation resources before destroying the game scene."""
        if self.skinned_actor is not None:
            if self.skeletal_animation is not None:
                self.skeletal_animation.release()
                self.skeletal_animation=None
            self.skinned_actor.cleanup()
            self.skinned_actor=None
