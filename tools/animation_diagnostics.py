"""Pure Python acceptance probe for GLB transition weights / replay safeguards.

The Windows builder calls this before EXE publishing; live Actor loading and
GPU material checks remain separate mandatory tests.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from game.player.skeletal_animation import SkeletalAnimationController
from game.player.rigged_assets import load_manifest

class ProbeActor:
    def __init__(self):self.events=[];self.effects={};self.rates={}
    def setBlend(self, **kw):self.events.append(('blend',kw))
    def loop(self,name):self.events.append(('loop',name))
    def play(self,name):self.events.append(('play',name))
    def stop(self,name=None):self.events.append(('stop',name))
    def setControlEffect(self,name,weight):self.effects[name]=weight
    def setPlayRate(self,rate,name):self.rates[name]=rate


def run_probe():
    specs=load_manifest(Path(__file__).resolve().parents[1]/'assets/models/robots')
    report={}
    for team,spec in specs.items():
        mock=ProbeActor()
        director=SkeletalAnimationController(mock,spec.clips,walk_cadence=spec.walk_cadence)
        readings=[]
        elapsed=0.
        for index in range(115):
            dt=1/60
            elapsed+=dt
            moving=(10<=index<80)
            pose=director.update(dt,moving=moving,activity=float(moving),
                                 boosted=25<=index<50,slowed=55<=index<100,
                                 now=elapsed)
            if index==45:director.react('hit')
            if index==85:director.react('knockback')
            readings.append({'walk_weight':round(pose.walk_weight,4),
                             'sprint_weight':round(pose.sprint_weight,4),
                             'walk_rate':round(pose.walk_rate,4),
                             'reaction_weight':round(pose.reaction_weight,4)})
            if not (0<=pose.walk_weight<=1 and 0<=pose.reaction_weight<=1):
                raise AssertionError('Unbounded animation weight')
        if not any(event==('play',spec.clips['hit']) for event in mock.events):
            raise AssertionError('Hit clip was not played')
        if not any(event==('play',spec.clips['knockback']) for event in mock.events):
            raise AssertionError('Knockback clip was not played')
        if max(row['walk_weight'] for row in readings)<.65:
            raise AssertionError('Walk animation never blended in sufficiently')
        if max(row['walk_rate'] for row in readings)<1.15:
            raise AssertionError('Boost failed to raise walk cadence')
        if min(row['walk_rate'] for row in readings)>.87:
            raise AssertionError('Slow effect failed to reduce cadence')
        for i in range(60):
            pose=director.update(1/60,moving=False,activity=0.,finished=True,won=True,now=i/60)
        if pose.victory_weight < .90:
            raise AssertionError('Victory clip did not blend in')
        for i in range(60):
            pose=director.update(1/60,moving=False,activity=0.,finished=True,won=False,now=i/60)
        if pose.defeat_weight < .90:
            raise AssertionError('Defeat clip did not blend in')
        if not any(r['sprint_weight']>.4 for r in readings):
            raise AssertionError('Sprint clip did not blend in')
        director.release()
        report[str(team)]={'model':spec.model.name,'authored_clips':list(spec.clips.values()),
            'steps':len(readings),'max_walk_weight':max(row['walk_weight'] for row in readings),
            'max_walk_rate':max(row['walk_rate'] for row in readings),
            'min_walk_rate':min(row['walk_rate'] for row in readings),
            'played_reactions':[spec.clips['hit'],spec.clips['knockback']],
            'walk_cadence':spec.walk_cadence,
            'sprint_blended':True,'victory_blended':True,'defeat_blended':True,
            'note':'This validates animation control logic, not Windows GPU skinning.'}
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    result=run_probe()
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print('[BCT] Animation blend probe OK:',args.report)
