"""Owned game process lifetime; an editor shutdown cannot leave music playing."""
from __future__ import annotations
import subprocess


class GameChildren:
    """Only terminate games started by this editor; never touch unrelated PIDs."""
    def __init__(self, popen=None):
        self._popen = popen or subprocess.Popen
        self._children = []

    def start(self, args, *, cwd):
        self.reap()
        proc = self._popen(args, cwd=cwd)
        self._children.append(proc)
        return proc

    def reap(self):
        self._children = [p for p in self._children if p.poll() is None]

    def close_all(self, timeout=2.0):
        children = self._children
        self._children = []
        for p in children:
            if p.poll() is not None:
                continue
            try:
                p.terminate()
            except (OSError, ProcessLookupError):
                continue
        for p in children:
            try:
                p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    p.kill()
                    p.wait(timeout=1.0)
                except (OSError, ProcessLookupError, subprocess.TimeoutExpired):
                    pass
            except (OSError, ProcessLookupError):
                pass
