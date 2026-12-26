import time,threading,queue
def endpoint(sd,direction):
 ids=[i for i,d in enumerate(sd.query_devices()) if 'motorola edge 60 pro' in d['name'].lower() and 'hands-free hf audio' in d['name'].lower() and d['max_'+direction+'_channels']==1 and sd.query_hostapis(d['hostapi'])['name']=='Windows WDM-KS']
 if len(ids)!=1:raise RuntimeError('Motorola audio unavailable. Reconnect and reopen Voice Desk. No laptop fallback.')
 return ids[0]
def play(sd,np,resample,sound,sr,cancel):
 data=np.clip(resample(sound,16000,sr),-1,1)
 data=np.pad((data*27500).astype('int16'),(960,480))
 done=threading.Event()
 pos=0
 glitches=[]
 def fill(out,n,t,flags):
  nonlocal pos
  out.fill(0)
  if cancel.is_set():raise sd.CallbackAbort
  if flags:glitches.append(str(flags))
  piece=data[pos:pos+n]
  out[:len(piece),0]=piece
  pos+=len(piece)
  if pos==len(data):raise sd.CallbackStop
 stream=sd.OutputStream(device=endpoint(sd,'output'),channels=1,dtype='int16',samplerate=16000,callback=fill,finished_callback=done.set)
 try:
  if cancel.is_set():return
  start=time.monotonic()
  stream.start()
  while not done.wait(.04):
   if cancel.is_set() or time.monotonic()-start>len(data)/16000+3:
    stream.abort();break
  if cancel.is_set():return
  if pos!=len(data) or not done.is_set() or time.monotonic()-start<len(data)/16000-.5:
   raise RuntimeError(f'Motorola playback interrupted. Only {pos/16000:.1f} of {len(data)/16000:.1f} seconds queued.')
  return ('Audio glitches detected. ' if glitches else '')+'Clip queued to Motorola. Ask the listener to confirm.'
 finally:stream.close()
def listen(sd,np,cancel,clock=False,recognize=None):
 from concurrent.futures import ThreadPoolExecutor
 task=None
 frames=queue.Queue(300)
 def recv(audio,n,t,flags):
  if cancel.is_set():raise sd.CallbackAbort
  try:frames.put_nowait(audio[:,0].copy())
  except queue.Full:raise sd.CallbackAbort
 parts=[];quiet=voiced=count=0
 with ThreadPoolExecutor(max_workers=1) as pool,sd.InputStream(device=endpoint(sd,'input'),channels=1,dtype='int16',samplerate=16000,callback=recv):
  while count<256000:
   if cancel.is_set():return
   try:x=frames.get(timeout=.7).astype('float32')/32768
   except queue.Empty:raise RuntimeError('No Motorola input stream. Check that Phone Link shows Call on PC.')
   count+=len(x);parts.append(x)
   if np.mean(x*x)>.000030:voiced+=len(x);quiet=0
   else:quiet+=len(x)
   if not quiet and task:
    task.cancel()
    task=None
   if recognize and voiced>=1600 and quiet>=1600 and task is None:
    task=pool.submit(recognize,np.concatenate(parts))
   if voiced>=1600 and quiet>=(9920 if clock else 4800):break
   if voiced<1600 and count>=128000:return
 if task and not cancel.is_set():return task.result()
 if voiced>=1600:return np.concatenate(parts)
