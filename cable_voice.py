import numpy as np,sounddevice as sd,time,threading
from scipy.signal import resample_poly
from pathlib import Path
from gpu_audio import listen,endpoint
def find(side):
 name='cable input (' if side=='output' else 'cable output ('
 hits=[(i,int(d['default_samplerate'])) for i,d in enumerate(sd.query_devices()) if d['name'].lower().startswith(name) and 'vb-audio virtual cable' in d['name'].lower() and d['max_'+side+'_channels']>=2 and sd.query_hostapis(d['hostapi'])['name']=='Windows WASAPI']
 if len(hits)!=1:raise RuntimeError('VB-CABLE unavailable')
 return hits[0]
def preflight():
 i,rate=find('output')
 find('input')
 sd.check_output_settings(device=i,channels=2,dtype='float32',samplerate=rate)
class TalkStream:
 def __init__(self,sd,np,resample,cancel,trace):
  self.sd=sd
  self.stream=None;self.trace=trace;self.cancel=cancel
  self.packet=None
  self.output=None
  self.play_lock=threading.Lock()
  self.interrupt=threading.Event()
  self.voice_time=None
  self.onset=0
 def _render(self,out,n,t,flags):
  # Keep the WASAPI clock running during listening and inference. A blocking
  # writer starves the device between messages, clipping the next utterance.
  out.fill(0)
  if self.cancel.is_set():raise self.sd.CallbackAbort
  packet=self.packet
  if packet is None:return
  if self.interrupt.is_set():
   self.packet=None
   done=packet[2]
   done.set()
   return
  data,index,done,warnings=packet
  if flags:packet[3]=warnings+1
  end=min(index+n,len(data))
  if self.voice_time is None and index<=self.onset<end:
   delay=max(0,getattr(t,'outputBufferDacTime',0)-getattr(t,'currentTime',0))
   self.voice_time=time.monotonic()+delay+(self.onset-index)/self.output[1]
  out[:end-index]=data[index:end]
  packet[1]=end
  if end>=len(data):
   self.packet=None
   done.set()
 def play(self,sound,sr):
  with self.play_lock:return self._play(sound,sr)
 def _play(self,sound,sr):
  if self.cancel.is_set() or self.interrupt.is_set():return False
  i,rate=find('output')
  wave=np.asarray(sound,dtype=np.float32).reshape(-1)
  if not wave.size or not np.isfinite(wave).all() or np.max(abs(wave))<.003:raise ValueError('No speech')
  data=np.clip(resample_poly(wave,rate,int(sr))*.85,-1,1)
  # Leave an opening cushion when Phone Link first binds VB-CABLE. The
  # continuous stream is already clocked for every subsequent response.
  lead=rate//125 if self.stream else rate//4
  self.onset=lead+int(np.argmax(np.abs(data)>.005))
  self.voice_time=None
  data=np.repeat(np.pad(data,(lead,rate//12))[:,None],2,axis=1)
  if self.cancel.is_set() or self.interrupt.is_set():return False
  if self.stream is None:
   self.output=(i,rate)
   self.stream=self.sd.OutputStream(device=i,channels=2,dtype='float32',samplerate=rate,
                                    latency='high',callback=self._render)
   self.stream.start()
   self.trace('VB-CABLE transmit stream opened')
  if self.output!=(i,rate):raise RuntimeError('VB-CABLE device changed')
  done=threading.Event()
  packet=[data,0,done,0]
  deadline=time.monotonic()+len(data)/rate+3
  self.packet=packet
  while not done.wait(.025):
   if self.cancel.is_set() or self.interrupt.is_set():
    self.packet=None
    return False
   if not self.stream.active or time.monotonic()>deadline:
    self.packet=None
    raise RuntimeError('VB-CABLE stopped before finishing the message')
  if self.cancel.is_set() or self.interrupt.is_set():return False
  if packet[1]!=len(data):
   if self.interrupt.is_set():return False
   raise RuntimeError('Incomplete VB-CABLE transmission')
  self.trace('VB-CABLE • %d frames • %d warnings'%(packet[1],packet[3]))
  return True
 def close(self):
  if self.stream:
   self.packet=None
   try:
    if self.cancel.is_set():self.stream.abort()
    else:self.stream.stop()
   finally:self.stream.close();self.stream=None
if __name__=='__main__':
 import soundfile as sf
 from scipy.signal import correlate
 import sys
 preflight()
 a,sr=sf.read(Path(sys.argv[1])/'voices/welcome.wav',dtype='float32')
 i,rate=find('input')
 captured=[]
 def recv(x,*args):captured.append(x[:,0].copy())
 with sd.InputStream(device=i,channels=2,dtype='float32',samplerate=rate,callback=recv):
  time.sleep(.25)
  stream=TalkStream(sd,np,None,threading.Event(),print)
  stream.play(a,sr);stream.close();time.sleep(.35)
 expected=resample_poly(a,rate,sr);got=np.concatenate(captured)
 score=np.max(correlate(got,expected,method='fft'))/(np.linalg.norm(expected)*np.linalg.norm(got)+1e-12)
 print('correlation',score,'peak',np.max(abs(got)))
 import sherpa_onnx as sh
 path=Path(sys.argv[1])/'teasr'
 rec=sh.OfflineRecognizer.from_nemo_ctc(model=str(path/'model.int8.onnx'),tokens=str(path/'tokens.txt'),num_threads=4)
 def hear(samples):
  stream=rec.create_stream()
  stream.accept_waveform(16000,resample_poly(samples,16000,rate).astype('float32'))
  rec.decode_stream(stream)
  return stream.result.text
 import difflib
 reference=hear(expected);actual=hear(got)
 ratio=difflib.SequenceMatcher(None,reference,actual).ratio()
 print('reference',reference,'captured',actual,'match',ratio)
 assert len(actual)>15 and ratio>.8



