"""Local Telugu speech with an enrolled speaker. No network or device access."""
from pathlib import Path
import hashlib, io, threading
import numpy as np
from scipy.fft import rfft, irfft
from scipy.signal import resample_poly, windows, butter, sosfilt
import soundfile as sf
import te_speech as sp

R = 22050
WINDOW = windows.hann(1024, sym=False).astype('float32')
VERSION = hashlib.sha256(('openvoice-2.1'+sp.VERSION+str(list(sp.LINES.items()))).encode()).hexdigest()
FILE = 'my-voice.gwv'
PENDING = 'my-voice.pending.gwv'

class VoiceError(ValueError):
    pass

def spectrum(wave,rate):
    samples=resample_poly(wave,R,rate).astype('float32')
    if samples.ndim!=1 or len(samples)<1024 or not np.isfinite(samples).all():
        raise VoiceError('Speech was too short. Please record again.')
    frames=np.lib.stride_tricks.sliding_window_view(np.pad(samples,384,mode='reflect'),1024)[::256]
    return np.sqrt(np.abs(rfft(frames*WINDOW,axis=-1))**2+1e-6)[None]

def check_vector(x):
    x=np.asarray(x,dtype='float32')
    if x.shape!=(1,256,1) or not np.isfinite(x).all() or np.linalg.norm(x)<.01:
        raise VoiceError('Voice profile unavailable. Please record again.')
    return x

def pitch_hz(signal):
    """Use median voiced pitch only to choose the closest carrier."""
    frames=np.lib.stride_tricks.sliding_window_view(signal,800)[::400]
    frames=frames[np.mean(frames**2,axis=1)>.0004]
    if not len(frames):return 190.
    corr=irfft(np.abs(rfft(frames*windows.hann(800).astype('float32'),n=1600))**2)[:,:225]
    corr=corr/np.maximum(1e-7,corr[:,:1])
    peaks=1+np.where((corr[:,1:-1]>corr[:,:-2])&(corr[:,1:-1]>corr[:,2:]),corr[:,1:-1],0)[:,46:].argmax(axis=1)+46
    good=peaks[corr[np.arange(len(peaks)),peaks]>.48]
    return float(np.median(16000/good)) if len(good) else 190.

def speech_sample(raw,rate,vad):
    if not 11.5*rate<=len(raw)<=31*rate or not np.isfinite(raw).all():
        raise VoiceError('Please record between 12 and 30 seconds.')
    if np.mean(np.abs(raw)>.99)>.002:
        raise VoiceError('The microphone clipped. Move a little farther away and retry.')
    y=resample_poly(raw,16000,rate).astype('float32')
    y=sosfilt(butter(2,75,btype='highpass',fs=16000,output='sos'),y).astype('float32')
    peak=float(np.quantile(np.abs(y),.998))
    if peak<.003:raise VoiceError('Recording too quiet. Move closer to the microphone and retry.')
    y=np.clip(y*min(35.,.59/peak),-.98,.98)
    from turn_audio import Detector
    detector=Detector(vad)
    frames=y[:len(y)//512*512].reshape(-1,512)
    active=np.array([detector.score(frame)>.55 for frame in frames])
    if active.sum()*512<16000*5:
        raise VoiceError('I heard too little speech. Read the full passage clearly and try again.')
    chosen=np.convolve(active.astype(int),[1]*7,'same')>0
    sound=frames[chosen].reshape(-1)
    if np.mean(sound**2)<.0001:
        raise VoiceError('Voice too quiet. Move closer and read the passage again.')
    return sound,('lower' if pitch_hz(sound)<165 else 'warm')

class Converter:
    """OpenVoice v2 ONNX. Keep Qwen on the GPU, run conversion on the CPU."""
    def __init__(self,folder,quantized=False):
        import onnxruntime as ort
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=4
        opts.inter_op_num_threads=1
        opts.log_severity_level=4
        opts.add_session_config_entry('session.intra_op.allow_spinning','0')
        def load(name):
            return ort.InferenceSession(str(Path(folder)/name),sess_options=opts,providers=['CPUExecutionProvider'])
        self.encoder=load('tone_ref_encoder.onnx')
        self.converter=load('tone_converter_q8.onnx' if quantized else 'tone_converter.onnx')
    def embed(self,audio,rate):
        # A few short chunks avoid overweighting the end of a long recording.
        parts=np.array_split(audio,max(1,round(len(audio)/(rate*5))))
        vectors=[self.encoder.run(None,{'spec':spectrum(chunk,rate)})[0] for chunk in parts]
        return check_vector(np.mean(vectors,axis=0).reshape(1,256,1))
    def convert(self,audio,rate,source,target):
        spec=spectrum(audio,rate).transpose(0,2,1).copy()
        inputs=dict(spec=spec,spec_lengths=np.array([spec.shape[-1]],'int64'),
                    src_g=check_vector(source),tgt_g=check_vector(target))
        out=self.converter.run(None,inputs)[0].reshape(-1)
        if not .8<len(out)*rate/(len(audio)*R)<1.2:raise VoiceError('The voice conversion was incomplete.')
        return sp.finish(out,R)

class Profile:
    def __init__(self,root,style,source,target,converter=None):
        if style not in ('warm','lower'):raise VoiceError('Unknown carrier voice.')
        self.root=Path(root)
        self.style=style
        self.from_voice=check_vector(source)
        self.to_voice=check_vector(target)
        self.converter=converter
        self.lock=threading.Lock()
        self.clips={}
        self.phrases={}
    def warm(self):
        with self.lock:
            if not self.converter:self.converter=Converter(self.root/'voice-converter')
        return self.converter
    @staticmethod
    def carrier(voices,style,key):
        if style=='warm':return voices.clips['warm'][key]
        path=voices.root/'voice-converter'/'lower'/sp.clip_path(voices.root,'lower',key).name
        return sf.read(path,dtype='float32')
    @classmethod
    def create(cls,voices,sample,style,converter=None):
        engine=converter or Converter(voices.root/'voice-converter')
        stored=[cls.carrier(voices,style,k)[0] for k in ('open','services','identity','web')]
        src=engine.embed(np.concatenate(stored),sp.RATE)
        return cls(voices.root,style,src,engine.embed(sample,16000),engine)
    def convert(self,wave,rate=sp.RATE):
        return self.warm().convert(wave,rate,self.from_voice,self.to_voice)
    def prepare(self,voices,key):
        if key not in self.clips:
            sound=self.convert(*self.carrier(voices,self.style,key))
            self.clips[key]=(sound,sp.RATE)
        return self.clips[key]
    def carriers(self,voices):
        from te_examples import load_bank
        return voices.examples.get(self.style) or load_bank(voices.root,self.style)
    def prepare_phrases(self,voices,stop,progress=lambda i,n:None):
        from te_examples import PARTS
        if len(self.phrases)==len(PARTS):return
        carriers=self.carriers(voices)
        if not carriers:return
        result={}
        for letter,audio in carriers.items():
            if stop():raise InterruptedError()
            result[letter]=self.convert(audio)
            progress(len(result),len(carriers))
        if not stop():self.phrases=result
    def say(self,model,text):
        if self.style=='warm':sound=sp.render(model,'warm',text)
        else:
            import torch
            with torch.inference_mode():
                sound=sp.finish(model(sp.pronounce(text),voice='syspin_te_m',speed=1.07),sp.RATE,1.055)
        return self.convert(sound)
    def seal(self,complete):
        import win32crypt
        if complete and set(self.clips)!=set(sp.LINES):raise VoiceError('The voice is still being prepared.')
        stream=io.BytesIO()
        clips={'v_'+k:np.round(np.clip(wave,-1.,1.)*32767).astype('int16') for k,(wave,rate) in self.clips.items()} if complete else {}
        if complete and self.phrases:
            from te_examples import fingerprint
            clips['phrases_version']=fingerprint()
            clips.update({'p_'+k:np.round(np.clip(wave,-1.,1.)*32767).astype('int16') for k,wave in self.phrases.items()})
        np.savez(stream,version=VERSION,style=self.style,source=self.from_voice,target=self.to_voice,**clips)
        return win32crypt.CryptProtectData(stream.getvalue(),'Gren Wall voice profile',None,None,None,1)
    def commit(self,sealed,complete):
        path=self.root/(FILE if complete else PENDING)
        tmp=path.with_suffix('.gwv.partial')
        try:
            import os
            with tmp.open('wb') as f:
                f.write(sealed)
                f.flush()
                os.fsync(f.fileno())
            # Verify the file Windows actually wrote before replacing a
            # working profile. A truncated file cannot count as saved.
            checked=type(self).load(self.root,pending=not complete,_path=tmp)
            if (checked.style!=self.style or not np.array_equal(checked.to_voice,self.to_voice)
                    or not np.array_equal(checked.from_voice,self.from_voice)
                    or (complete and (checked.clips.keys()!=self.clips.keys()
                                      or checked.phrases.keys()!=self.phrases.keys()))):
                raise VoiceError('Voice verification failed. Retry saving your preview.')
            tmp.replace(path)
            if path.stat().st_size!=len(sealed):raise VoiceError('Could not verify the saved profile.')
        finally:tmp.unlink(missing_ok=True)
    def save(self):
        self.commit(self.seal(True),True)
    def save_reference(self):
        # A save is durable before the UI acknowledges it. No microphone
        # waveform goes to disk. Keep the existing profile until ready.
        self.commit(self.seal(False),False)
    @classmethod
    def load(cls,root,*,pending=False,_path=None):
        import win32crypt
        path=_path or Path(root)/(PENDING if pending else FILE)
        if path.stat().st_size>75_000_000:raise VoiceError('Invalid voice file.')
        data=win32crypt.CryptUnprotectData(path.read_bytes(),None,None,None,1)[1]
        with np.load(io.BytesIO(data),allow_pickle=False) as saved:
            instance=cls(root,str(saved['style']),saved['source'],saved['target'])
            if pending:return instance
            if str(saved['version'])!=VERSION:raise VoiceError('Update your voice profile for this version.')
            for k in sp.LINES:
                wave=saved['v_'+k]
                if wave.dtype!='int16' or wave.ndim!=1 or not .15*sp.RATE<len(wave)<16*sp.RATE or np.max(np.abs(wave))<150:
                    raise VoiceError('Invalid voice clip.')
                instance.clips[k]=(wave.astype('float32')/32767.,sp.RATE)
            from te_examples import PARTS,fingerprint
            if 'phrases_version' in saved and str(saved['phrases_version'])==fingerprint():
                pieces={}
                for key in PARTS:
                    if 'p_'+key not in saved:break
                    wave=saved['p_'+key]
                    if wave.dtype!='int16' or wave.ndim!=1 or not .2*sp.RATE<len(wave)<7*sp.RATE or np.max(np.abs(wave))<150:break
                    pieces[key]=wave.astype('float32')/32767.
                if len(pieces)==len(PARTS):instance.phrases=pieces
        return instance
