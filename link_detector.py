import re,os,threading,time,unicodedata
def clean(s):
 return ' '.join(''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if unicodedata.category(c)!='Cf').split())
def classify(labels,number,name,verified=False):
 lines=[clean(x) for x in labels if x]
 text=' | '.join(lines)
 pc=bool(re.search(r'\b(?:call on (?:this )?pc|transfer to phone|switch to phone|move call to phone|audio on pc)\b',text))
 if not re.search(r'\b(end|hang up|endcall)\b',text) and not (pc and 'mute' in text):return 'idle'
 if re.search(r'\b(incoming|answer call|decline|call ended|on hold|transfer to pc|call on phone|disconnected|not connected|missed call|busy|no answer)\b',text):return 'other'
 phones={re.sub(r'\D','',m)[-10:] for x in lines for m in re.findall(r'(?<!\d)(?:(?:\+?91|0)[ ().-]*)?\d(?:[ ().-]*\d){9}(?!\d)',x)}
 if phones and phones!={number}:return 'other'
 alias=clean(name)
 matched=bool(phones) or bool(alias and alias not in ('phone link','calling','end','mute','keypad','call on pc','hold','transfer to phone','connected','system') and any(s==alias or s in ('calling '+alias,'call with '+alias,'contact: '+alias,'connected to '+alias) for s in lines))
 if re.search(r'\b(calling|dialing|dialling|ringing|connecting)\b',text):
  return 'ringing' if matched else 'calling'
 timer=re.search(r'(?<!\d)\d{1,2}\s*:\s*[0-5]\d(?!\d)|\b\d+ seconds?\b',text)
 connected=any(re.match(r'^(?:call )?connected(?:$|[ ,:•–-])',x) for x in lines)
 if not pc:return 'route'
 if not (timer or connected):return 'timer'
 if matched or (verified and not phones):return 'answered'
 return 'identity'


from _ctypes import COMError
def trace(msg):
 from pathlib import Path
 try:
  with (Path(__file__).parent/'call-events.log').open('a',encoding='utf8') as f:print(time.strftime('%Y-%m-%d %H:%M:%S'),msg,file=f)
 except OSError:pass
def handles():
 import win32gui as gui,win32process,psutil,pywintypes
 found=[]
 def add(h,_):
  try:
   if not gui.IsWindowVisible(h):return
   pid=win32process.GetWindowThreadProcessId(h)[1]
   if psutil.Process(pid).name().lower()!='phoneexperiencehost.exe':return
   caption=gui.GetWindowText(h)
   x,y,r,b=gui.GetWindowRect(h)
   if not gui.IsIconic(h) and (r-x>900 or b-y>770) and caption.lower() not in ('call on pc','call on phone'):return
   found.append((h,caption))
  except (psutil.Error,pywintypes.error,OSError):return
 gui.EnumWindows(add,None)
 return found
def read_labels(h,caption):
 import uiautomation as ui
 labels=[caption]
 win=ui.ControlFromHandle(h)
 if not win:raise OSError('Call window unavailable')
 for i,(c,depth) in enumerate(ui.WalkControl(win,maxDepth=14)):
  if i>=130:break
  try:
   name=c.Name
   if name:labels.append(name)
   if not name and c.ControlTypeName in ('TextControl','ButtonControl'):
    tip=c.HelpText
    if tip:labels.append(tip)
  except (COMError,OSError):continue
 return labels
def windows():
 result={}
 for h,caption in handles():
  for i in range(3):
   try:
    result[h]=read_labels(h,caption)
    break
   except (COMError,OSError,LookupError,AttributeError):
    if i<2:time.sleep(.045)
    else:trace('Transient Phone Link window unavailable')
 return result
def watch(app,target,alias,read=windows,dial=os.startfile,timeout=65):
 number=target['phone']
 verified=None
 def status():
  for i in range(3):
   try:return {h:classify(x,number,alias,h==verified) for h,x in read().items()}
   except (COMError,OSError):
    if i==2:raise
    trace('Retrying Phone Link scan');time.sleep(.07)
 if any(v!='idle' for v in status().values()):
  app.state='Close the previous call before dialing.';return False
 if app.cancel.is_set():return False
 app.state='Waiting for Phone Link • choose Phone Link if prompted'
 trace('Dial requested')
 dial('tel:+91'+number)
 deadline=time.monotonic()+timeout
 seen=None
 last_seen=0;last_state=None
 while time.monotonic()<deadline and not app.cancel.wait(.18):
  active={h:k for h,k in status().items() if k!='idle'}
  if len(active)>1 or 'other' in active.values():
   app.state='Call or contact changed • voice blocked';return False
  if not active:
   if seen is not None and time.monotonic()-last_seen>1.8:break
   continue
  h,k=next(iter(active.items()))
  if seen is not None and h!=seen:break
  seen=h;last_seen=time.monotonic()
  if k!=last_state:trace(k);last_state=k
  if k!='identity':app.confirm_id=None
  if k=='calling':
   app.state='Ringing • waiting for Phone Link contact';continue
  if k=='timer':
   app.state='Waiting for Phone Link to show Connected or the call timer';continue
  if k=='route':
   app.state='Switch the call to PC audio in Phone Link';continue
  if k=='identity':
   app.state='Connected on PC • confirm the person to start voice'
   app.confirm_id=target.get('id')
   if not getattr(app,'confirmed',False):continue
   verified=h
   app.confirm_id=None
   trace('Connected contact confirmed by operator')
   continue
  if k=='ringing':
   verified=h
   app.state='Ringing • waiting for pickup';continue
  if k=='answered':
   if app.cancel.is_set():return False
   verified=h
   finished=threading.Event()
   def supervise():
    import uiautomation as ui
    misses=0
    with ui.UIAutomationInitializerInThread():
     try:
      while not finished.wait(.4):
       if app.cancel.is_set():return
       check={w:v for w,v in status().items() if v!='idle'}
       if check=={h:'answered'}:misses=0;continue
       misses+=1
       if (not check or check=={h:'timer'}) and misses<3:continue
       trace('Call ended or audio route changed');app.cancel.set();return
     except Exception as ex:trace('Monitor interruption '+type(ex).__name__);app.cancel.set()
   monitor=threading.Thread(target=supervise,daemon=True)
   monitor.start()
   app.state='Answered • starting Gren Wall greeting'
   try:app.converse(target)
   finally:finished.set();monitor.join(1)
   return True
 app.confirm_id=None
 reason={'timer':'No connected call timer','route':'PC audio not selected','identity':'Contact not confirmed','ringing':'No pickup detected','calling':'No verified pickup'}.get(last_state,'Phone Link call not found')
 app.state='Voice stopped' if app.cancel.is_set() else reason+' • no speech sent.'
 return False

