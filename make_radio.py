"""Generate the club's original, wordless instrumental tracks offline.
Requires numpy and ffmpeg only for regeneration, not for running the site.
"""
import numpy as np
import subprocess, wave, tempfile
from pathlib import Path
SR=22050
ROOT=Path(__file__).parent
# (filename, BPM, seed, chords as MIDI notes, style)
TRACKS=[
 ('midnight',84,17,[[50,57,60,65,69],[55,59,62,65,69],[48,55,59,64,67],[45,52,55,60,64]],'jazz'),
 ('velvet',100,24,[[45,52,55,59,60],[50,57,60,64,65],[43,50,53,57,59],[48,55,59,62,64]],'lounge'),
 ('neon',112,32,[[45,52,57,60],[41,48,53,57],[48,55,60,64],[43,50,55,59]],'synth'),
 ('sunset',76,91,[[48,55,60,64,67],[43,50,55,59,62],[45,52,57,60,64],[41,48,53,57,60]],'ambient')]
def make(track):
    name,bpm,seed,chords,style=track;rng=np.random.default_rng(seed);beat=60/bpm;bars=16;duration=bars*4*beat+2;mix=np.zeros((int(duration*SR),2),dtype=np.float32)
    def add(x,at,vol=.1,pan=0):
        start=int(at*SR);end=min(start+len(x),len(mix));x=x[:end-start]*vol
        if len(x):mix[start:end,0]+=x*np.sqrt((1-pan)/2);mix[start:end,1]+=x*np.sqrt((1+pan)/2)
    def tone(midi,length,kind):
        t=np.arange(int(length*SR))/SR;f=440*2**((midi-69)/12);w=2*np.pi*f*t
        if kind=='keys':x=np.sin(w+.42*np.sin(2*w)*np.exp(-2*t))+.22*np.sin(2*w)*np.exp(-3*t)+.06*np.sin(3*w);env=(1-np.exp(-t*100))*np.exp(-t*1.6)
        elif kind=='pad':x=np.sin(w)+.28*np.sin(w*1.003)+.18*np.sin(2*w);env=np.minimum(t/.19,1)*np.minimum((length-t)/.35,1)
        elif kind=='bass':x=np.sin(w)+.22*np.sin(2*w)+.06*np.sin(3*w);env=np.minimum(t/.015,1)*np.exp(-t*2.7)
        else:x=np.sin(w+.24*np.sin(2*w))+.15*np.sin(2*w);env=(1-np.exp(-t*65))*np.exp(-t*3)
        return x*env*np.clip((length-t)/.05,0,1)
    def drum(kind):
        t=np.arange(int(.27*SR))/SR;noise=rng.normal(0,1,len(t));high=np.r_[0,np.diff(noise)]
        if kind=='kick':return np.sin(2*np.pi*(44*t+5*(1-np.exp(-t*42))))*np.exp(-t*17)
        if kind=='snare':return (.48*high+.35*np.sin(2*np.pi*170*t))*np.exp(-t*27)
        return high*np.exp(-t*65)
    for bar in range(bars):
        notes=chords[bar%4];at=bar*4*beat
        if style in ('synth','ambient'):
            for k,n in enumerate(notes[1:]):add(tone(n,4*beat+.25,'pad'),at,.053 if style=='ambient' else .038,(k-1.5)*.24)
        else:
            for hit in ([0,2.5] if style=='jazz' else [0,1.5,3]):
                for k,n in enumerate(notes[1:]):add(tone(n,beat*1.7,'keys'),at+hit*beat+k*.009,.063,(k-1.5)*.24)
        bassnotes=[notes[0]-12,notes[0]-12,notes[1]-12,notes[0]-12]
        for k in ([0,2] if style=='ambient' else range(4)):
            add(tone(bassnotes[k],beat*.93,'bass'),at+k*beat,.20 if style!='ambient' else .13)
        if style!='ambient':
            for k in range(4):
                if k in ([0,2] if style=='jazz' else range(4)):add(drum('kick'),at+k*beat,.23)
                if k in (1,3):add(drum('snare'),at+k*beat,.065)
                for half in (0,.58 if style=='jazz' else .5):add(drum('hat'),at+(k+half)*beat,.025 if half else .034,.24 if half else -.2)
        else:
            add(drum('kick'),at,.12);add(drum('hat'),at+2*beat,.025,.2)
        # Distinct repeated motif, with small variations and a delayed echo.
        motif=([0,2,1,3,2,1,0,2] if style=='synth' else [1,3,2,0])
        upper=[n+12 for n in notes[1:]]
        timings=([0,.5,1,1.5,2,2.5,3,3.5] if style=='synth' else ([.5,1.5,2.5,3.25] if style!='ambient' else [0,1.5,2.75,3.5]))
        for i,k in enumerate(timings):
            if style=='ambient' and i==3:continue
            if bar<4 and i%2:continue
            n=upper[(motif[i]+(bar//4==2))%len(upper)];x=tone(n,beat*(.5 if style=='synth' else 1.15),'lead' if style in ('synth','ambient') else 'keys');add(x,at+k*beat,.08,.23);add(x,at+(k+.75)*beat,.023,-.4)
    fade=int(.45*SR);mix[:fade]*=np.linspace(0,1,fade)[:,None];fade=int(1.7*SR);mix[-fade:]*=np.linspace(1,0,fade)[:,None];mix=np.tanh(mix*1.6);mix*=.88/max(.001,np.max(np.abs(mix)))
    with tempfile.NamedTemporaryFile(suffix='.wav') as tmp:
        with wave.open(tmp.name,'wb') as w:w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((mix*32767).astype('<i2').tobytes())
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',tmp.name,'-codec:a','libmp3lame','-b:a','96k',str(ROOT/f'radio-{name}.mp3')],check=True)
if __name__=='__main__':
    for track in TRACKS:make(track)
