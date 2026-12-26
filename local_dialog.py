from pathlib import Path
import time,threading,re,datetime
import numpy as np
from scipy.signal import resample_poly
from telugu_logic import intent,slot,chat
import moto_audio as moto
base=Path(__file__).resolve().parent
def log(s):
 with (base/'demo-status.log').open('a',encoding='utf8') as f: print(time.strftime('%H:%M:%S'),s,file=f)
def decide(text,stage):
 t=' '.join(text.lower().replace('\u200c','').strip(' .!?,।').split())
 if re.search('చేయకండి|చెయ్యకండి|చేయవద్దు|మళ్ళీ వద్దు|మళ్లీ వద్దు|do not call|stop calling',t):return 'dnc'
 if re.search('వద్ద|అక్కరలే|లేద|కాదు|ఇష్టం లే|నో థాంక్స్|not interested|^no\\b|కావదు|వొద్ద|పడద',t) and 'లేదా' not in t:return 'no'
 if re.search('మళ్ళీ చెప్ప|మళ్లీ చెప్ప|మరొకసారి చెప్ప|సరిగా విన|మళ్ళి చెప్ప|వినబడ|వినపడ|వినిపిం|అర్ధం కాల|మరలా చెప్ప|repeat|not sure|maybe|ఏం అన్నారు|అర్థం కాల|ఆలోచి',t):return 'unclear'
 k=intent(t)
 if k in ('no','busy','dnc','price','request'):return k
 if re.search('ఇంటరె?స్టు?గ|ఇంటరెస్ట్ లేదు|ఎందుకు|మీకెందుకు',t):return 'unclear'
 if stage in ('open','allow'):
  if re.search('చెప్ప|చెపపండి|చెపండి|మాట్లాడొచ్చు|మాట్లాడండి|వినడానికి సిద్ధం|^అవున|^సరే|^ఓకే|^యెస్|^ఓకె|^yes|^ok|^ఎస్|^ఆ అండి',t):return 'yes'
  return 'unclear'
 if stage not in ('asktime','repeat_time'):
  if re.search('నాకు (అయితే )?(ఇంటరెస్ట్|ఇంట్రెస్ట్|ఆసక్తి|ఆసక్తే) ?(ఉం|వుం)|ఆసక్తుంది|ఇష్టమే|కావాలండి|^ఉంద(ండి|ండీ|మ్మా|ి|ిగా|ిలే)?$|^ఉంది|^వుంది|^అవున|^యెస్|^yes|^ఎస్ |^ఆ ఉంది|^చాలా ఆసక్తి ఉంది|^ఇంట్రెస్ట్ ఉంది|^ఇంటరెస్ట్ ఉంది|^ఆసక్తి ఉంది|^ఇంట్రెస్ట్ వుంది|^ఇంట్రెస్ట్ ఉన్నది|^i am interested|^interested$',t):return 'yes'
  if k=='yes' and not re.search('కావాలి|ఆసక్తి ఉంది|ఇంట్రెస్ట్ ఉంది',t):return 'unclear'
 return k
def load():
 from faster_whisper import WhisperModel
 return WhisperModel(str(base/'turbo'),device='cpu',compute_type='int8',cpu_threads=6,local_files_only=True)
def decode(ai,turbo,a,key,post):
 if a is None or len(a)<1600:return '', 'silence'
 a=np.asarray(a,dtype=np.float32)
 a-=a.mean()
 amp=float(np.max(abs(a)))
 if amp<.004:return '','silence'
 a=np.clip(a*min(15,.82/amp),-1,1)
 edges=np.flatnonzero(abs(a)>.04)
 if not edges.size:return '','silence'
 a=a[max(0,edges[0]-1300):edges[-1]+2400]
 results=[]
 isTime=key in ('asktime','repeat_time')
 for speed in [100,106,94]:
  x=a if speed==100 else resample_poly(a,speed,100)
  t=ai.hear(np.pad(x,(0,4800)).astype('float32'),'te').strip()
  k=decide(t,key)
  results.append((t,k))
  if k in ('dnc','no','busy'):return t,k
  if isTime and slot(t):return t,k
  if not isTime and k!='unclear':return t,k
 if turbo and (isTime or key in ('allow','confirm','clarify') or not any(t for t,k in results)):
  post('state','Checking the response locally with Whisper Turbo…')
  log('Checking alternate speech model')
  segs,_=turbo.transcribe(np.pad(a,(2400,4000)),language='te',beam_size=1,temperature=0,condition_on_previous_text=False,without_timestamps=True,max_new_tokens=52)
  t=' '.join(s.text for s in segs if s.avg_logprob>-.85 and s.no_speech_prob<.45).strip()
  k=decide(t,key)
  if t and (k in ('dnc','no','busy') or (isTime and slot(t)) or (not isTime and k!='unclear')):return t,k
 return results[0]
def dialogue(ai,turbo,bridge,cancel,post,clip=None):
 import sounddevice as sd,soundfile as sf
 last='Unconfirmed'
 def say(key):
  if cancel.is_set():raise InterruptedError()
  log('Speaking '+key)
  post('state','Telugu demo • '+key+' • Esc stops the demo')
  a,sr=sf.read(base/'voices'/f'conv_{key}.wav',dtype='float32')
  if clip is not None and key=='offer':a,sr=clip
  if clip is None and key=='open':
   h=datetime.datetime.now().hour
   when='morning' if 5<=h<12 else 'afternoon' if 12<=h<17 else 'evening'
   hi,r=sf.read(base/'voices'/f'madam_{when}.wav',dtype='float32')
   a=np.concatenate([hi,np.zeros(sr//6),a])
  if not moto.play(sd,np,resample_poly,a,sr,cancel):raise InterruptedError()
 def ask(k):
  say(k)
  post('state','Listening on Motorola…')
  a=moto.listen(sd,np,cancel)
  if cancel.is_set():raise InterruptedError()
  t,kind=decode(ai,turbo,a,k,post)
  if cancel.is_set():raise InterruptedError()
  log(k+' • '+kind+(' • time parsed' if slot(t) else ''))
  post('chat','Info',k+' • '+kind)
  return t,kind
 def save(s):
  nonlocal last
  last=s
 try:chat(ask,save,say)
 except InterruptedError:last+=' • stopped'
 except Exception as exc:post('chat','Info',str(exc));last+=' • interrupted'
 finally:
  log('Final • '+last)
  post('chat','Info',last)
  with bridge.lock:
   bridge.pending=dict(id=__import__('secrets').token_hex(16),test=True,when=int(time.time()*1000),text='Telugu demo • '+last)
   bridge.in_demo=False
  post('done')

