"""Continuous, call-scoped Motorola audio. No files or transcripts are written."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import importlib.util, threading, queue, time
import numpy as np
from scipy.signal import resample_poly
from live_listen import input_format, RepeatVoice

FRAME=512
RATE=16000
STEP=FRAME/RATE

def load_vad():
    import onnxruntime as ort
    root=Path(importlib.util.find_spec('faster_whisper').origin).parent
    path=root/'assets'/'silero_vad_v6.onnx'
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=opts.inter_op_num_threads=1
    opts.enable_cpu_mem_arena=False
    opts.log_severity_level=4
    return ort.InferenceSession(str(path),providers=['CPUExecutionProvider'],sess_options=opts)

class Detector:
    def __init__(self,model):
        self.model=model
        self.reset()
    def reset(self):
        self.h=np.zeros((1,1,128),np.float32)
        self.c=np.zeros_like(self.h)
        self.context=np.zeros((1,576),np.float32)
    def score(self,chunk):
        self.context[0,64:]=chunk
        prob,self.h,self.c=self.model.run(None,{'input':self.context,'h':self.h,'c':self.c})
        self.context[0,:64]=chunk[-64:]
        return float(prob.ravel()[0])

class Segment:
    """Keep a short pre-roll to retain the first syllable and stop on silence."""
    def __init__(self,detector):
        self.vad=detector
        self.interrupt=threading.Event()
        self.reset()
    def reset(self):
        self.vad.reset()
        self.interrupt.clear()
        self.history=deque(maxlen=12)
        self.confidence=deque(maxlen=7)
        self.frames=[]
        self.started=False
        self.voice_frames=0
        self.quiet=0
        self.total=0
        self.peak=0
        self.level=0
        self.voice_end=0
    def feed(self,frame,speaking=False,captured_at=None):
        self.total+=1
        rms=float(np.sqrt(np.mean(frame*frame)))
        # HFP input level varies by handset. Boost only the detector's copy;
        # preserve real levels for the recognizer and keep the gain stable
        # across syllables. Never change a Windows volume or mic setting.
        self.level=max(self.level*.965,rms)
        gain=min(24.,max(1.,.032/max(self.level,.0001)))
        prob=self.vad.score(frame if gain==1 else np.clip(frame*gain,-1.,1.))
        active=prob>.42 and rms*gain>.002 and rms>.00025
        strong=prob>.72 and rms*gain>.0035 and rms>.00045
        self.confidence.append(strong)
        if not self.started:
            self.history.append(frame)
            # Require sustained speech for a barge-in, an extra safeguard
            # against a click or short line noise triggering a cancellation.
            if sum(self.confidence)<(5 if speaking else 2):return
            self.started=True
            if speaking:self.interrupt.set()
            self.frames.extend(self.history)
            self.voice_frames=sum(self.confidence)
            self.history.clear()
        else:
            self.frames.append(frame)
            if active:self.voice_frames+=1
        if active:
            self.quiet=0
            self.voice_end=time.monotonic() if captured_at is None else captured_at
            self.peak=max(self.peak,rms)
        else:
            self.quiet+=1
    def finished(self,stage):
        if not self.started:return self.total*STEP>=(5.5 if stage=='open' else 8.5)
        silence=.48 if stage in ('asktime','repeat_time') else (.256 if self.voice_frames<31 else .32)
        return self.quiet*STEP>=silence or len(self.frames)*STEP>=15
    def result(self):
        if self.voice_frames<3 or not self.frames:return None
        audio=np.concatenate(self.frames).astype('float32',copy=False)
        # The recognizer has a silence floor for its unfiltered fallback
        # input. Only lift quiet audio that already passed the voice detector.
        peak=float(np.max(np.abs(audio)))
        if 0<peak<.07:audio*=min(24.,.07/peak)
        return audio

class Duplex:
    def __init__(self,model,stop,trace):
        self.stop=stop
        self.trace=trace
        self.segment=Segment(Detector(model))
        self.interrupt=self.segment.interrupt
        self.finished=threading.Event()
        self.ready=threading.Event()
        self.problem=None
        self.cv=threading.Condition()
        self.listening=False
        self.pending=queue.Queue(120)
        self.leftover=np.empty(0,dtype='float32')
        self.thread=None
        self.last_voice=0
        self.barge_count=0
        self.decode=None
        self.worker=ThreadPoolExecutor(1,thread_name_prefix='Telugu-decode')
        self.pending_asr=self.matched=None
        self.stage=''
    def start(self,sd):
        self.thread=threading.Thread(target=self._run,args=(sd,),daemon=True)
        self.thread.start()
        return self
    def _run(self,sd):
        try:
            device,rate=input_format(sd)
            def on_data(a,n,t,flags):
                if self.stop.is_set() or self.finished.is_set():raise sd.CallbackAbort
                # Translate the ADC timestamp to our monotonic clock. Some
                # Bluetooth drivers leave it at zero or report a stale time.
                captured=time.monotonic()
                adc=getattr(t,'inputBufferAdcTime',0.)
                lag=getattr(t,'currentTime',0.)-adc-n/rate
                if adc and 0<lag<.5:captured-=lag
                try:self.pending.put_nowait((a[:,0].copy(),captured))
                except queue.Full:
                    self.problem='Motorola capture overrun'
                    raise sd.CallbackAbort
            settings=dict(device=device,channels=1,dtype='int16',samplerate=rate,callback=on_data)
            try:stream=sd.InputStream(**settings,latency=.025)
            except sd.PortAudioError:stream=sd.InputStream(**settings)
            with stream:
                self.trace('Motorola continuous input • %d Hz • %d ms buffer'%(rate,round(1000*getattr(stream,'latency',0))))
                self.ready.set()
                last=time.monotonic()
                while not self.stop.is_set() and not self.finished.is_set():
                    try:x,captured=self.pending.get(timeout=.09)
                    except queue.Empty:
                        if time.monotonic()-last>1.7:raise RuntimeError('No Motorola frames')
                        continue
                    last=time.monotonic()
                    y=x.astype('float32')/32768
                    if rate!=RATE:y=resample_poly(y,RATE,rate).astype('float32')
                    self.push(y,captured)
        except Exception as exc:
            self.problem=type(exc).__name__
            self.trace('Motorola continuous capture unavailable • '+self.problem)
        finally:
            self.ready.set()
            with self.cv:self.cv.notify_all()
    def push(self,y,captured=None):
        data=np.concatenate((self.leftover,y))
        pos=0
        while pos+FRAME<=len(data):
            frame=data[pos:pos+FRAME].copy();pos+=FRAME
            with self.cv:
                # Keep an interruption until the dialogue consumes it.
                if self.interrupt.is_set() and self.segment.finished('asktime') and not self.listening:continue
                new=not self.interrupt.is_set()
                end=None if captured is None else captured-(len(data)-pos)/RATE
                self.segment.feed(frame,not self.listening,end)
                if self.listening and self.decode:
                    # A single input buffer may contain multiple voiced frames
                    # with the same Windows clock timestamp. Key by progress.
                    if self.pending_asr and self.pending_asr[0]!=self.segment.voice_frames:
                        self.pending_asr[1].cancel()
                        self.pending_asr=None
                    # Start inference on the first pause. Any resumed speech
                    # invalidates this transcript before it can cause a reply.
                    if not self.pending_asr and self.segment.quiet>=3 and self.segment.voice_frames>=3:
                        sound=self.segment.result()
                        if sound is not None:
                            sound=np.pad(sound,(0,2*FRAME))
                            self.pending_asr=(self.segment.voice_frames,self.worker.submit(self.decode,sound,self.stage))
                if new and self.interrupt.is_set():
                    self.barge_count+=1
                    self.trace('Caller speaking • pausing playback')
                self.cv.notify_all()
        self.leftover=data[pos:].copy()
    def listen(self,stage,repeat=None):
        if not self.ready.wait(2.5) or self.problem:raise RuntimeError('Call input unavailable')
        with self.cv:
            self.listening=True
            self.stage=stage
            self.matched=None
            self.segment.total=0
            start=time.monotonic()
            try:
                while True:
                    if self.stop.is_set() or self.finished.is_set():raise InterruptedError()
                    if self.problem:raise RuntimeError(self.problem)
                    if repeat and repeat.is_set():raise RepeatVoice()
                    if self.segment.finished(stage) or time.monotonic()-start>16:break
                    self.cv.wait(.06)
                sound=self.segment.result()
                self.last_voice=self.segment.voice_end if sound is not None else 0
                if self.pending_asr and self.pending_asr[0]==self.segment.voice_frames:
                    self.matched=self.pending_asr[1]
                    self.pending_asr=None
                self.trace('Turn end • %.0f ms trailing quiet • %s'%(self.segment.quiet*STEP*1000,'speech' if sound is not None else 'no speech'))
                if self.last_voice:
                    self.trace('Input through end detection • %d ms • early ASR %s'%(
                        max(0,round(1000*(time.monotonic()-self.last_voice))),
                        'matched' if self.matched is not None else 'unavailable'))
                return sound
            finally:
                if self.pending_asr:
                    self.pending_asr[1].cancel()
                    self.pending_asr=None
                self.listening=False
                self.segment.reset()
    def recognition(self,a,stage):
        match=self.matched
        self.matched=None
        if match is None or self.stage!=stage:match=self.worker.submit(self.decode,a,stage)
        deadline=time.monotonic()+5.
        while not match.done():
            if self.stop.is_set() or self.finished.is_set():
                match.cancel()
                raise InterruptedError()
            if time.monotonic()>=deadline:
                match.cancel()
                self.trace('Recognition timeout • asking for clarification')
                return '', 'silence'
            try:return match.result(timeout=.05)
            except TimeoutError:continue
        return match.result()
    def close(self):
        self.finished.set()
        with self.cv:self.cv.notify_all()
        if self.thread:self.thread.join(1.8)
        self.worker.shutdown(wait=False,cancel_futures=True)
        self.matched=self.pending_asr=None
        with self.cv:
            self.segment.reset()
            self.leftover=np.empty(0,dtype='float32')
            while not self.pending.empty():
                try:self.pending.get_nowait()
                except queue.Empty:break
