"""True Actor skeletal-clip mixer for seven in-GLB authored animations.

The new Sprint, Victory and Defeat keyframed clips live *inside* each supplied
GLB alongside the four original tracks. Walking cadence is per character and
can be tuned in assets/models/robots/manifest.json without changing gameplay
movement, tile capture, collisions or LAN authority.
"""
from __future__ import annotations
from dataclasses import dataclass
import math


def clamp(value:float,minimum:float=0.0,maximum:float=1.0)->float:
    return max(minimum,min(maximum,value))


def approach(value:float,target:float,dt:float,responsiveness:float)->float:
    if not all(math.isfinite(float(v)) for v in (value,target,dt,responsiveness)):
        raise ValueError('Nonfinite skeletal animation input')
    if dt<0 or dt>.25 or responsiveness<=0:
        raise ValueError('Invalid skeletal animation timing')
    return value+(target-value)*(-math.expm1(-responsiveness*dt))


@dataclass(frozen=True)
class SkeletalPose:
    walk_weight:float
    idle_weight:float
    reaction_weight:float
    walk_rate:float
    visual_lean:float
    turn_roll:float
    bounce:float
    reaction:str|None
    sprint_weight:float=0.
    victory_weight:float=0.
    defeat_weight:float=0.


class SkeletalAnimationController:
    """Blend genuine GLB bone animations, with no effect on game simulation.

    Legacy four-clip manifests still work for structural tests, but the official
    packaged manifests REQUIRE all seven clips and the live Actor smoke test.
    """
    def __init__(self, actor, clips:dict[str,str], *, walk_cadence:float=1.,
                 walk_fade_in:float=1/9,walk_fade_out:float=1/6.5,
                 hit_fade_in:float=.09,hit_fade_out:float=.16):
        if not {'idle','run','hit','knockback'}.issubset(clips):
            raise ValueError('Both characters must have four original GLB clips')
        if type(walk_cadence) not in (int,float) or not math.isfinite(walk_cadence) or not .65<=walk_cadence<=1.8:
            raise ValueError('Walk cadence must be in [0.65,1.8]')
        for label,value,lo,hi in (('walk_fade_in',walk_fade_in,.04,.65),
                                  ('walk_fade_out',walk_fade_out,.04,.65),
                                  ('hit_fade_in',hit_fade_in,.04,.30),
                                  ('hit_fade_out',hit_fade_out,.04,.40)):
            if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
                raise ValueError('Invalid animation transition: '+label)
        self.walk_fade_in=float(walk_fade_in)
        self.walk_fade_out=float(walk_fade_out)
        self.hit_fade_in=float(hit_fade_in)
        self.hit_fade_out=float(hit_fade_out)
        self.actor=actor
        self.clips=dict(clips)
        self.walk_cadence=float(walk_cadence)
        self.walk_weight=0.
        self.walk_rate=1.
        self.sprint_weight=0.
        self.finish_weight=0.
        self._effects={}
        self._reaction:str|None=None
        self._reaction_elapsed=0.
        self._reaction_duration=0.
        self._turn_roll=0.
        self._lean=0.
        self._released=False
        actor.setBlend(animBlend=True,frameBlend=True)
        for name in ('idle','run','sprint','victory','defeat'):
            if name in clips:
                actor.loop(str(clips[name]))
                self._effect(name,1. if name=='idle' else 0.)
        self.last_pose=SkeletalPose(0.,1.,0.,1.,0.,0.,0.,None)

    def _effect(self,label:str,weight:float)->None:
        if label not in self.clips:return
        value=clamp(weight)
        if abs(self._effects.get(label,-1.)-value)>0.0000001:
            self.actor.setControlEffect(str(self.clips[label]),value)
            self._effects[label]=value

    def react(self,label:str)->bool:
        if self._released or label not in ('hit','knockback') or label not in self.clips:
            return False
        if self._reaction is not None:
            self._effect(self._reaction,0.)
            self.actor.stop(str(self.clips[self._reaction]))
        self._reaction=label
        self._reaction_elapsed=0.
        self._reaction_duration=.52 if label=='hit' else .78
        self.actor.play(str(self.clips[label]))
        self._effect(label,0.)
        return True

    def update(self,dt:float,*,moving:bool,activity:float,heading_delta:float=0.,
               boosted:bool=False,slowed:bool=False,finished:bool=False,
               won:bool=False,now:float=0.)->SkeletalPose:
        if self._released:raise RuntimeError('Skeletal controller used after release')
        if not all(math.isfinite(float(v)) for v in (dt,activity,heading_delta,now)) or not 0<=dt<=.25:
            raise ValueError('Invalid skeletal animation frame')
        if not all(type(v) is bool for v in (moving,boosted,slowed,finished,won)):
            raise ValueError('Animation flags must be bool')
        target=clamp(activity if moving and not finished else 0.)
        self.walk_weight=clamp(approach(self.walk_weight,target,dt,(1/self.walk_fade_in) if target>self.walk_weight else (1/self.walk_fade_out)))
        sprint_enabled='sprint' in self.clips
        target_sprint=float(moving and boosted and not finished and sprint_enabled)
        self.sprint_weight=clamp(approach(self.sprint_weight,target_sprint,dt,9.))
        target_finish=float(finished and {'victory','defeat'}.issubset(self.clips))
        self.finish_weight=clamp(approach(self.finish_weight,target_finish,dt,5.))
        desired_rate=(1.35 if boosted else .72 if slowed else 1.)*self.walk_cadence
        self.walk_rate=approach(self.walk_rate,desired_rate,dt,7.)
        self.actor.setPlayRate(self.walk_rate,str(self.clips['run']))
        if sprint_enabled:
            # Sprint is already time-compressed in its authored GLB animation;
            # avoid multiplying playback speed by boosted Walk speed again.
            self.actor.setPlayRate(1.0+(self.walk_cadence-1.)*.3,str(self.clips['sprint']))
        reaction_weight=0.
        current_reaction=self._reaction
        if current_reaction is not None:
            self._reaction_elapsed+=dt
            remaining=self._reaction_duration-self._reaction_elapsed
            reaction_weight=clamp(self._reaction_elapsed/self.hit_fade_in)*clamp(remaining/self.hit_fade_out)
            self._effect(current_reaction,reaction_weight)
            if remaining<=0:
                self._effect(current_reaction,0.)
                self.actor.stop(str(self.clips[current_reaction]))
                self._reaction=None
                reaction_weight=0.
        end_weight=(1.-reaction_weight)*self.finish_weight
        base_weight=1.-reaction_weight-end_weight
        idle=base_weight*(1.-self.walk_weight)
        run=base_weight*self.walk_weight*(1.-self.sprint_weight)
        sprint=base_weight*self.walk_weight*self.sprint_weight if sprint_enabled else 0.
        victory=end_weight if won else 0.
        defeat=end_weight if not won else 0.
        self._effect('idle',idle)
        self._effect('run',run)
        self._effect('sprint',sprint)
        self._effect('victory',victory)
        self._effect('defeat',defeat)
        target_bank=clamp(heading_delta/55.,-1.,1.)*4.2*self.walk_weight
        self._turn_roll=approach(self._turn_roll,target_bank,dt,8.)
        desired_lean=(-5. if boosted else 3. if slowed else -1.7)*self.walk_weight
        # Once the authored victory/defeat clip blends in, gradually remove the
        # old procedural lean so the authored bone pose is clearly visible.
        if finished:desired_lean*=1.-self.finish_weight
        self._lean=approach(self._lean,desired_lean,dt,7.)
        bounce=(.008+.012*abs(math.sin(now*10*self.walk_rate)))*self.walk_weight*(1.-self.finish_weight)
        self.last_pose=SkeletalPose(self.walk_weight,1.-self.walk_weight,reaction_weight,
                                    self.walk_rate,self._lean,self._turn_roll,bounce,
                                    current_reaction,sprint,victory,defeat)
        return self.last_pose

    def release(self)->None:
        if self._released:return
        self._released=True
        for name in list(self._effects):self._effect(name,0.)
        self.actor.stop()
