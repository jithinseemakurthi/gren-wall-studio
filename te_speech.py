"""Local Telugu voice profiles and reusable, consent-independent audio only."""
import hashlib, io, os, time, threading
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt, resample_poly
from voice_lines import LINES, pronounce

RATE = 24000
PROFILES = ('warm','quick')
VERSION = 'prosody-v3'
def fingerprint(profile, text):
    return hashlib.sha256((VERSION+profile+text).encode()).hexdigest()[:20]

def finish(sound,rate,tempo=1.0):
    y=np.asarray(sound,dtype=np.float32).ravel()
    if not y.size or not np.isfinite(y).all():raise ValueError('Invalid speech')
    y=sosfilt(butter(2,76,btype='highpass',fs=rate,output='sos'),y).astype('float32')
    edges=np.flatnonzero(abs(y)>.006)
    if not len(edges):raise ValueError('Empty speech')
    y=y[max(0,edges[0]-int(rate*.028)):edges[-1]+int(rate*.063)]
    if tempo!=1:
        import av
        g=av.filter.Graph()
        source=g.add_abuffer(sample_rate=rate,format='fltp',layout='mono')
        speed=g.add('atempo',str(tempo))
        dest=g.add('abuffersink')
        source.link_to(speed);speed.link_to(dest);g.configure()
        frame=av.AudioFrame.from_ndarray(y[None,:],format='fltp',layout='mono')
        frame.sample_rate=rate
        source.push(frame);source.push(None)
        parts=[]
        while True:
            try:parts.append(dest.pull().to_ndarray().flatten())
            except (av.error.EOFError,av.error.BlockingIOError):break
        if parts:y=np.concatenate(parts)
    if rate!=RATE:y=resample_poly(y,RATE,rate).astype('float32')
    # Level voiced frames rather than pauses. Leave headroom for resampling.
    active=y[abs(y)>.01]
    if active.size<120:raise ValueError('Audio too quiet')
    y*=min(3.5,.112/max(.005,np.sqrt(np.mean(active**2))),.875/np.max(abs(y)))
    fade=min(150,len(y)//3)
    y[:fade]*=np.linspace(0,1,fade);y[-fade:]*=np.linspace(1,0,fade)
    return y.astype(np.float32,copy=False)

def tune(model,blend=.55):
    s=model.styles
    key='te_ccF.s_pr'
    if not hasattr(model,'_gren_base'):model._gren_base=s[key].clone()
    s[key]=(1-blend)*model._gren_base+blend*s['app_agent_f.s_pr']
    return model

def render(model,profile,text,speed=None):
    line=pronounce(text)
    if profile=='quick':
        return finish(model(line,speed=speed or 1.05,pause_s=.12),16000)
    import torch
    with torch.inference_mode():
        wave=model(line,voice='te_ccF',speed=speed or 1.02)
    return finish(wave,RATE,1.0)

def load_model(root,profile):
    if profile=='quick':
        from vachik.spanda import Spanda
        return Spanda(root/'spanda')
    import torch,vachik
    torch.set_num_threads(5)
    path=root/'bhava_full'
    return tune(vachik.from_pretrained(str(path if path.is_dir() else root/'tts'),threads=5))

def clip_path(root,profile,name):
    return root/'studio_voices'/profile/(name+'-'+fingerprint(profile,LINES[name])+'.wav')

class Voices:
    def __init__(self,root):
        self.root=Path(root)
        self.models={}
        self.clips={}
        self.profile='warm'
        self.personal=None
        self.examples={}
        from te_examples import load_bank
        self.lock=threading.RLock()
        for mode in PROFILES:
            self.examples[mode]=load_bank(self.root,mode)
            assets={}
            for name in LINES:
                path=clip_path(self.root,mode,name)
                try:
                    audio,rate=sf.read(path,dtype='float32')
                    if rate==RATE and audio.ndim==1 and .15*RATE<len(audio)<16*RATE and np.isfinite(audio).all() and np.max(abs(audio))>.01:
                        assets[name]=(audio,rate)
                except (ValueError,RuntimeError,OSError):pass
            self.clips[mode]=assets
    def ensure(self,profile):
        if profile not in PROFILES:raise ValueError('Voice unavailable')
        with self.lock:
            if profile not in self.models:self.models[profile]=load_model(self.root,profile)
            for name,text in LINES.items():
                if name not in self.clips[profile]:
                    self.clips[profile][name]=(render(self.models[profile],profile,text),RATE)
            return self.clips[profile]
    def select(self,profile):
        if profile=='personal' and self.personal:
            self.profile=profile
            return self.personal.clips
        if profile not in PROFILES:raise ValueError('Unknown voice')
        clips=self.clips[profile]
        if len(clips)!=len(LINES):clips=self.ensure(profile)
        self.profile=profile
        return clips
    def phrases(self):
        if self.profile=='personal':return self.personal.phrases if self.personal else {}
        return self.examples.get(self.profile,{})
    def prepare_fast(self):
        if 'quick' not in self.models:self.ensure('quick')
        if getattr(self,'quick_vector',None) is None and self.personal:
            reference=np.concatenate([self.clips['quick'][key][0] for key in ('open','services','identity','web')])
            self.quick_vector=self.personal.warm().embed(reference,RATE)
    def fast_say(self,text,profile):
        if profile is not self.personal or self.profile!='personal':raise InterruptedError()
        self.prepare_fast()
        wave=render(self.models['quick'],'quick',text)
        return profile.warm().convert(wave,RATE,self.quick_vector,profile.to_voice)
    def say(self,text):
        profile=self.profile
        if profile=='personal':
            personal=self.personal
            try:return self.fast_say(text,personal)
            except InterruptedError:raise
            except Exception:pass
            if 'warm' not in self.models:self.ensure('warm')
            return personal.say(self.models['warm'],text)
        if profile not in self.models:self.ensure(profile)
        return render(self.models[profile],profile,text)
    def __call__(self,text,voice=None):
        return self.say(text)
    def sample(self,profile,key):
        clip,rate=self.clips[profile][key]
        buf=io.BytesIO();sf.write(buf,clip,rate,format='WAV')
        return buf.getvalue()

