"""Actual on-device Panda3D window-loop smoke timings for packaged builds.

These short warm-run samples are NOT a substitute for sustained gameplay FPS.
Never fabricate simulated 60-FPS samples for the device report.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import json
import math
import time
from game.core.benchmark import FrameTiming


def collect_render_sample(app, output, *, warmup=25, count=120):
    if type(warmup) is not int or type(count) is not int or not 0<=warmup<=180 or not 60<=count<=720:
        raise ValueError('Invalid renderer diagnostic sample lengths')
    if not getattr(app,'win',None):
        raise RuntimeError('Cannot benchmark Panda3D without a real graphics window')
    for _ in range(warmup):
        app.taskMgr.step()
    meter=FrameTiming(max_frames=max(60,count))
    meter.start()
    for _ in range(count):
        before=time.perf_counter()
        app.taskMgr.step()
        meter.sample(max(.00001,time.perf_counter()-before))
    meter.stop()
    stats=meter.summary()
    if stats['frames']!=count or stats['avg_fps'] is None or not math.isfinite(stats['avg_fps']):
        raise RuntimeError('Panda3D rendering timing sample unavailable')
    gsg=app.win.getGsg()
    try:
        renderer=str(gsg.getDriverRenderer())[:140]
    except (AttributeError,TypeError,RuntimeError):
        renderer='not exposed by driver'
    report={'format':'BCT-GPU-SMOKE-1',
            'quality':app.game_settings.get('graphics_quality','balanced'),
            'level':str(getattr(app.match.spec,'title','unnamed'))[:90],
            'resolution':[app.win.getXSize(),app.win.getYSize()],
            'renderer':renderer,
            'shadow_enabled':bool(getattr(app.world,'shadow_active',False)),
            'ocean_shader_enabled':bool(getattr(app.world.environment.water,'shader_active',False)),
            'created_utc':datetime.now(timezone.utc).isoformat(),
            'note':'Live staged EXE render-loop sample after warmup; not long-run gameplay or GPU-only timings.',
            **stats}
    target=Path(output)
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    tmp.replace(target)
    return report


def validate_render_report(path, *, quality):
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    if data.get('format')!='BCT-GPU-SMOKE-1' or data.get('quality')!=quality:
        raise ValueError('Mismatched or missing render diagnostics')
    if type(data.get('frames')) is not int or data['frames']<60:
        raise ValueError('Insufficient real render frames')
    if type(data.get('avg_fps')) not in (int,float) or not math.isfinite(data['avg_fps']) or data['avg_fps']<=0:
        raise ValueError('Invalid real render timing')
    dims=data.get('resolution')
    if not isinstance(dims,list) or len(dims)!=2 or any(type(n) is not int or n<=0 for n in dims):
        raise ValueError('Missing actual display dimensions')
    return data
