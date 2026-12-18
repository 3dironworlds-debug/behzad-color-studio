"""Repeat the real game-protocol loopback handshake (does not claim two-PC QA)."""
from __future__ import annotations
from pathlib import Path
import sys
import argparse
import json
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from game.network.gameplay_check import local_roundtrip


def run(rounds):
    if type(rounds) is not int or not 1<=rounds<=12:
        raise ValueError('LAN self-test rounds must be 1..12')
    result=[]
    for i in range(rounds):
        pair=local_roundtrip()
        if not (pair['host']['score_validated'] and pair['guest']['score_validated']):
            raise AssertionError('Guest scores did not match authoritative state')
        result.append({'round':i+1,'host':pair['host'],'guest':pair['guest']})
    return {'format':'BCT-LAN-SOAK-1','rounds':rounds,'passed':len(result),'results':result,
            'limitation':'Runs on localhost; not evidence of two independent computers or WLAN stability.'}

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--rounds',type=int,default=3)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    report=run(args.rounds)
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'rounds':report['rounds'],'passed':report['passed']},ensure_ascii=False))
