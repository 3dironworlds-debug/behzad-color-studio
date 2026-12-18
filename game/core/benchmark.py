"""Bounded FPS/frame-time sampler, independent of any graphics backend.

This is a runtime diagnostics facility, not a claim of GPU benchmark results.
Samples record actual Panda3D frame deltas (before simulation clamp). No paths,
usernames, network addresses or other personal data are persisted in the report.
"""
from __future__ import annotations
from collections import deque
from datetime import datetime, timezone
import json
import math
from pathlib import Path


class FrameTiming:
    def __init__(self, max_frames=3600):
        if type(max_frames) is not int or not 60 <= max_frames <= 14400:
            raise ValueError('Invalid sample capacity')
        self.frame_seconds=deque(maxlen=max_frames)
        self.recording=False

    def start(self):
        self.frame_seconds.clear()
        self.recording=True

    def stop(self):
        self.recording=False

    def sample(self, seconds):
        if not self.recording: return
        if not isinstance(seconds,(float,int)) or not math.isfinite(seconds): return
        if .00001 <= seconds <= 1.0:
            self.frame_seconds.append(float(seconds))

    def summary(self):
        data=list(self.frame_seconds)
        if not data:
            return {'frames':0,'seconds':0.,'avg_fps':None,'low_1pct_fps':None,
                    'p95_frame_ms':None,'max_frame_ms':None}
        seconds=sum(data)
        frame_ms=sorted(x*1000 for x in data)
        tail=max(1, math.ceil(len(data)*.01))
        worst=sum(frame_ms[-tail:])/tail
        return {'frames':len(data),'seconds':round(seconds,3),
                'avg_fps':round(len(data)/seconds,2),
                'low_1pct_fps':round(1000./worst,2),
                'p95_frame_ms':round(frame_ms[min(len(data)-1,math.ceil(len(data)*.95)-1)],2),
                'max_frame_ms':round(frame_ms[-1],2)}

    def save(self,path,*,quality,level_name,resolution,diagnostics=None):
        dest=Path(path)
        if quality not in ('balanced','high'): raise ValueError('Unknown quality')
        if not isinstance(level_name,str) or len(level_name)>80: raise ValueError('Invalid level label')
        if len(resolution)!=2 or any(type(v) is not int or not 1<=v<=16384 for v in resolution):
            raise ValueError('Invalid resolution')
        record={'format':'BCT-FPS-1', 'created_utc':datetime.now(timezone.utc).isoformat(),
                'quality':quality,'level':level_name,'resolution':list(resolution),
                'note':'Measured application frame times, not separate GPU rendering times.',
                **self.summary()}
        if diagnostics is not None:
            if type(diagnostics) is not dict or diagnostics.get('format') != 'BCT-DIAGNOSTICS-1':
                raise ValueError('Invalid runtime diagnostics')
            record['diagnostics'] = diagnostics
        dest.parent.mkdir(parents=True,exist_ok=True)
        temp=dest.with_suffix(dest.suffix+'.tmp')
        temp.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        temp.replace(dest)
        return dest
