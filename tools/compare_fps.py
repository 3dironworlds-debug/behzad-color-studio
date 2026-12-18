"""Offline report comparison for real Windows GPU sessions."""
import argparse
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from game.core.fps_comparison import compare_reports


def main(argv=None):
    parser=argparse.ArgumentParser(description='Compare two captured BCT FPS reports')
    parser.add_argument('before',type=Path)
    parser.add_argument('after',type=Path)
    parser.add_argument('--save',type=Path)
    args=parser.parse_args(argv)
    try:result=compare_reports(args.before,args.after)
    except (OSError,ValueError,json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output=json.dumps(result,ensure_ascii=False,indent=2)
    print(output)
    if args.save:
        args.save.parent.mkdir(parents=True,exist_ok=True)
        args.save.write_text(output+'\n',encoding='utf-8')
    return 0

if __name__=='__main__':raise SystemExit(main())
