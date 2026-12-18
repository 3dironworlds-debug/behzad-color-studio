"""Generate small original sound effects and original looping background music.
Requires only the Python standard library; generated WAVs are packaged in the ZIP.
"""
from __future__ import annotations
import math
from pathlib import Path
from array import array
import wave

ROOT=Path(__file__).resolve().parents[2]
SAMPLE=22050

def note(freq:float,t:float,soft:float=0.38)->float:
    return soft*(math.sin(2*math.pi*freq*t)+0.22*math.sin(2*math.pi*freq*2*t)+0.09*math.sin(2*math.pi*freq*3*t))

def wav(path:Path, samples:list[float]):
    arr=array('h',[max(-32767,min(32767,int(v*32767))) for v in samples])
    with wave.open(str(path),'wb') as fp:
        fp.setnchannels(1);fp.setsampwidth(2);fp.setframerate(SAMPLE);fp.writeframes(arr.tobytes())

def tone(out:Path, freqs:list[float], length=.24, volume=.25):
    out.parent.mkdir(parents=True,exist_ok=True)
    samples=[]
    for i in range(int(length*SAMPLE)):
        t=i/SAMPLE
        envelope=(min(1,t/.015) * max(0,1-t/length)**1.9)
        samples.append(envelope*sum(note(f,t,volume)/len(freqs) for f in freqs))
    wav(out,samples)

def music():
    # Original uplifting 16-bar synth melody, beat-matched, seamless cycle (no borrowed tune).
    dest=ROOT/'assets'/'music';dest.mkdir(parents=True,exist_ok=True)
    melody=[659.25,783.99,880,783.99,698.46,659.25,587.33,523.25,
            587.33,659.25,783.99,659.25,587.33,523.25,493.88,523.25,
            659.25,783.99,987.77,880,783.99,698.46,659.25,587.33,
            698.46,783.99,880,783.99,659.25,587.33,523.25,493.88]
    bass=[130.81,174.61,146.83,196.00,130.81,164.81,174.61,196.00]
    beat=.33
    duration=len(melody)*beat
    output=[]
    for i in range(int(duration*SAMPLE)):
        t=i/SAMPLE
        step=min(len(melody)-1,int(t/beat))
        local=t%beat
        attack=min(1,local/.02)
        release=max(0,1-local/beat)**0.65
        lead=note(melody[step],local,0.16)*attack*release
        bi=int(t/(beat*4))%len(bass)
        bt=t%(beat*4)
        low=note(bass[bi],bt,0.14)
        # Gentle bell on offbeat
        shimmer=math.sin(2*math.pi*melody[step]*2*t)*0.016*release
        output.append(max(-0.9,min(0.9,lead+low+shimmer)))
    wav(dest/'color_sky_loop.wav',output)

def main():
    p=ROOT/'assets'/'sounds';p.mkdir(exist_ok=True,parents=True)
    tone(p/'claim_blue.wav',[523,785],.17,.30)
    tone(p/'claim_orange.wav',[587,880],.17,.30)
    tone(p/'start.wav',[523,659,784],.63,.36)
    tone(p/'finish.wav',[440,554,660,880],1.00,.32)
    tone(p/'click.wav',[785,1176],.08,.16)
    music()
    print('Generated original procedural audio assets')

if __name__=='__main__':main()
