import queue,time
from gpu_audio import endpoint
def input_format(sd):
 # HFP can renegotiate wideband/narrowband when Phone Link takes the call.
 # Restrict probing to the paired Motorola. Never fall back to a laptop mic.
 device=endpoint(sd,'input')
 default=int(sd.query_devices(device)['default_samplerate'])
 for rate in dict.fromkeys((16000,default,8000)):
  if not 8000<=rate<=48000:continue
  try:
   sd.check_input_settings(device=device,channels=1,samplerate=rate,dtype='int16')
   return device,rate
  except sd.PortAudioError:continue
 raise RuntimeError('Motorola call audio unavailable • reconnect Bluetooth and select Call on PC')

class RepeatVoice(Exception):pass

def capture(sd,np,cancel,stage,trace,repeat=None,*,timing=None):
 frames=queue.Queue(1000)
 def recv(a,n,t,flags):
  if cancel.is_set():raise sd.CallbackAbort
  try:frames.put_nowait((a[:,0].copy(),time.monotonic()))
  except queue.Full:raise sd.CallbackAbort
 parts=[];total=quiet=talk=0
 device,rate=input_format(sd)
 with sd.InputStream(device=device,channels=1,dtype='int16',samplerate=rate,callback=recv):
  missed=0
  while total<16*rate:
   if cancel.is_set():raise InterruptedError
   if repeat is not None and repeat.is_set():raise RepeatVoice
   try:
    raw,stamp=frames.get(timeout=.10)
    x=raw.astype('float32')/32768
   except queue.Empty:
    missed+=1
    if missed>=15:raise RuntimeError('Motorola input stopped')
    continue
   missed=0
   total+=len(x);parts.append(x)
   if np.mean(x*x)>.000022:
    quiet=0;talk+=len(x)
    if timing is not None:timing['end']=stamp
   else:quiet+=len(x)
   if talk>=rate*.15 and quiet>=rate*(.52 if stage in ('asktime','repeat_time') else .34):break
   if talk<rate*.15 and quiet>rate*.6:talk=0
   if total>=(5.5 if stage=='open' else 8.5)*rate and talk<rate*.15 and quiet>=rate*.6:break
 trace('Listen window %.2fs • %s • %d Hz'%(total/rate,'voice' if talk>=rate*.15 else 'no clear voice',rate))
 if talk<rate*.15:return None
 audio=np.concatenate(parts)
 if rate!=16000:
  from scipy.signal import resample_poly
  audio=resample_poly(audio,16000,rate).astype('float32')
 return audio
