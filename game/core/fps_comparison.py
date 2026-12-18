"""Compare frame reports from matching, actual Windows sessions.

The comparison intentionally refuses unmatched scenes/quality/resolution and
very short recordings. It is NOT a GPU benchmark or a generated FPS estimate.
"""
from __future__ import annotations
from pathlib import Path
import json
import math


def _load(path):
    payload=json.loads(Path(path).read_text(encoding='utf-8'))
    if payload.get('format')!='BCT-FPS-1':
        raise ValueError('Unsupported frame report')
    for name in ('avg_fps','low_1pct_fps','p95_frame_ms'):
        val=payload.get(name)
        if type(val) not in (float,int) or not math.isfinite(val) or val<=0:
            raise ValueError('Missing or invalid '+name)
    if type(payload.get('frames')) is not int or payload['frames']<300:
        raise ValueError('Record at least 300 real frames per run')
    if not isinstance(payload.get('level'),str) or not payload['level']:
        raise ValueError('Missing scene identifier')
    if payload.get('quality') not in ('balanced','high'):
        raise ValueError('Unknown graphics quality')
    dims=payload.get('resolution')
    if not isinstance(dims,list) or len(dims)!=2 or any(type(n) is not int or n<1 for n in dims):
        raise ValueError('Invalid recorded resolution')
    return payload


def compare_reports(before_path,after_path):
    a,b=_load(before_path),_load(after_path)
    for field in ('level','quality','resolution'):
        if a[field]!=b[field]:
            raise ValueError(f'Cannot compare different {field}; keep the same map, tier and resolution')
    return {
        'level':a['level'],'quality':a['quality'],'resolution':a['resolution'],
        'before_frames':a['frames'],'after_frames':b['frames'],
        'before_fps':a['avg_fps'],'after_fps':b['avg_fps'],
        'avg_fps_change_percent':round((b['avg_fps']/a['avg_fps']-1)*100,2),
        'low_1pct_change_percent':round((b['low_1pct_fps']/a['low_1pct_fps']-1)*100,2),
        'p95_frame_ms_change_percent':round((b['p95_frame_ms']/a['p95_frame_ms']-1)*100,2),
        'note':'Actual application frame reports. Lower p95 time is better; same test path and scene dynamics recommended.',
    }
