"""Run real host-authoritative gameplay sync check, without launching Panda3D."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from game.network.gameplay_check import local_roundtrip, verify_host, verify_guest


def main(argv=None):
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--selftest',action='store_true')
    group.add_argument('--host',action='store_true')
    group.add_argument('--connect',metavar='HOST_IP')
    parser.add_argument('--port',type=int,default=39240)
    parser.add_argument('--report',type=Path)
    args=parser.parse_args(argv)
    result=(local_roundtrip() if args.selftest else verify_host(args.port) if args.host
            else verify_guest(args.connect,args.port))
    report=json.dumps(result,indent=2,ensure_ascii=False)
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(report+'\n',encoding='utf-8')
    print(report)
    return 0

if __name__=='__main__':raise SystemExit(main())
