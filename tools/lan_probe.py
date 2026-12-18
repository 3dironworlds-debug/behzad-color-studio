"""Optional two-machine TCP reachability check; no third-party packages."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from game.network.diagnostics import PORT, serve_one, probe


def main(argv=None):
    parser=argparse.ArgumentParser(description='Color Territory LAN TCP check (outside running game)')
    action=parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--listen',action='store_true')
    action.add_argument('--connect',metavar='HOST_IP')
    parser.add_argument('--port',type=int,default=PORT)
    parser.add_argument('--samples',type=int,default=12)
    parser.add_argument('--save',type=Path)
    args=parser.parse_args(argv)
    try:
        if args.listen:
            print(f'Waiting for one guest on TCP port {args.port} (45 seconds).',flush=True)
            print('Both computers must be on the same local network; allow the port in Windows Firewall.',flush=True)
            print('Verified frames:',serve_one(port=args.port),flush=True)
        else:
            result=probe(args.connect,port=args.port,count=args.samples)
            message=json.dumps(result,ensure_ascii=False,indent=2)
            print(message,flush=True)
            if args.save:
                args.save.parent.mkdir(parents=True,exist_ok=True)
                args.save.write_text(message+'\n',encoding='utf-8')
        return 0
    except (OSError,ValueError,ConnectionError) as exc:
        print(f'[LAN CHECK FAILED] {exc}',file=sys.stderr,flush=True)
        return 2

if __name__=='__main__':raise SystemExit(main())
