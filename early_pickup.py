import re,os,threading,time,unicodedata
from contextlib import ExitStack
def clean(s):
 return ' '.join(''.join(c for c in unicodedata.normalize('NFKC',s).casefold() if unicodedata.category(c)!='Cf').split())
class Snapshot(list):
 def __init__(self,caption):
  super().__init__([caption])
  self.actions=[]
  self.signals=set()
  self.generic=[]
def direction(x):
 x=clean(x).strip(' .…')
 for label,device in [('pc',r'(?:pc|computer|desktop|laptop)'),('phone',r'(?:phone|mobile|mobile phone|mobile device)')]:
  if re.fullmatch(r'(?:(?:transfer|switch|move|send|bring|take|resume|continue|pull)(?: (?:the |this |your )?(?:call|audio|call audio))?(?: to| on)?|use|(?:use |take )?(?:call|audio|call audio) on) (?:(?:my|the|your|this) )?'+device+r'(?: (?:for|to take) (?:the |this )?call)?',x):
   return label
 return ''
def observe(labels,c,name):
 if c.ControlTypeName not in ('ButtonControl','MenuItemControl','SplitButtonControl','ListItemControl','HyperlinkControl','RadioButtonControl'):return
 hints=[name,c.HelpText or '',re.sub(r'(?<=[a-z])(?=[A-Z])',' ',c.AutomationId or '').replace('_',' ')]
 kinds={direction(name)} if direction(name) else {direction(t) for t in hints[:2]} - {''}
 for x in hints:
  labels.signals.update(re.findall(r'\b(?:phone|pc|speaker|transfer|audio|switch|device|mute|unmute|computer|move|bluetooth|call|hold|keypad|use)\b',clean(x)))
 if not c.IsEnabled:return
 if kinds=={'phone'}:labels.append('Transfer to phone')
 elif kinds=={'pc'}:
  labels.actions.append(c)
  labels.append('Transfer to PC')
 elif not kinds and clean(name) in ('transfer','transfer call','switch audio','switch call'):labels.generic.append(c)
def restore(h):
 import win32gui as gui,win32con as con
 try:
  if gui.IsIconic(h):
   gui.ShowWindow(h,con.SW_RESTORE)
   trace('Restored minimized Phone Link call window')
   return True
 except Exception:pass
 return False
def button_hit(ui,hit,button):
 for _ in range(5):
  if not hit:return False
  if ui.ControlsAreSame(hit,button):return True
  if hit.ControlTypeName not in ('TextControl','ImageControl','PaneControl','CustomControl','GroupControl'):return False
  hit=hit.GetParentControl()
 return False
def activate(labels,stop,h=None,retry=False):
 actions=getattr(labels,'actions',[])
 if not actions and any(clean(t) in ('call on phone','call on your phone','audio on phone') for t in labels):
  actions=getattr(labels,'generic',[])
 if len(actions)!=1 or stop.is_set():return False
 try:
  c=actions[0]
  if not c.IsEnabled:return False
  # Re-read the live action: Phone Link reuses this button in both directions.
  def still_pc():
   if c in getattr(labels,'generic',[]):return clean(c.Name) in ('transfer','transfer call','switch audio','switch call')
   return direction(c.Name)=='pc' or (not direction(c.Name) and direction(c.HelpText or '')=='pc')
  if not still_pc():return False
  if not retry and direction(getattr(c,'Name',''))=='pc':
   try:
    invoke=c.GetInvokePattern()
    if invoke and not stop.is_set() and direction(c.Name)=='pc' and invoke.Invoke() is not False:
     trace('Requested Transfer to PC via Invoke')
     return True
   except Exception as exc:trace('Transfer Invoke unavailable '+type(exc).__name__)
  if h is not None and direction(c.Name)=='pc':
   import uiautomation as ui,win32gui as gui
   if retry and gui.GetForegroundWindow()!=h and not gui.IsIconic(h):
    try:gui.SetForegroundWindow(h)
    except Exception:pass
   if gui.GetForegroundWindow()==h and not c.IsOffscreen:
    rect=c.BoundingRectangle
    x=(rect.left+rect.right)//2;y=(rect.top+rect.bottom)//2
    hit=ui.ControlFromPoint(x,y)
    if button_hit(ui,hit,c) and c.IsEnabled and not stop.is_set() and direction(c.Name)=='pc' and gui.GetForegroundWindow()==h:
     ui.Click(x,y,waitTime=.04)
     trace('Clicked verified Transfer to PC button')
     return True
   legacy=c.GetLegacyIAccessiblePattern() if retry else None
   if legacy and not stop.is_set() and direction(c.Name)=='pc' and legacy.DoDefaultAction():
    trace('Retried PC audio via default action')
    return True
  pattern=c.GetInvokePattern() or c.GetSelectionItemPattern() or c.GetTogglePattern()
  if not pattern or stop.is_set() or not still_pc():return False
  for method in ('Invoke','Select','Toggle'):
   if hasattr(pattern,method):
    if getattr(pattern,method)() is False:return False
    trace('Requested PC audio via Phone Link')
    return True
 except Exception as e:trace('PC transfer failed '+type(e).__name__)
 return False
NUMBER=re.compile(r'(?<!\d)(?:(?:\+?91|0)[ ().-]*)?\d(?:[ ().-]*\d){9}(?!\d)')
UI_LABEL=re.compile(r'\b(call|calling|phone|mute|unmute|keypad|transfer|hold|end|connected|button|minimize|maximize|close|restore|window|system|audio|speaker|settings|mobile|device|unknown|carrier|outgoing|ringing|dialing|bluetooth|sim|video|emergency|cancel|voicemail)\b')
def phone_numbers(lines):
 return {re.sub(r'\D','',m)[-10:] for x in lines for m in NUMBER.findall(x)}
def contact_label(s):
 return re.sub(r'^(?:(?:calling|contact|connected to|call with|outgoing call to)\s*[:,-]?\s+)','',clean(s)).strip(' \n,()•|:–-')
def valid_name(s):
 return 1<len(s)<=80 and not UI_LABEL.search(s) and not phone_numbers([s]) and any(c.isalpha() for c in s)
def preview_names(labels,number):
 lines=[clean(v) for v in labels if v]
 if phone_numbers(lines)!={number} or not any(x=='call' or x=='place call' for x in lines):return set()
 if not any('carrier rates' in v or 'call using' in v or 'rates may apply' in v for v in lines):return set()
 # Phone Link can expose the same dial card as one combined control or two
 # adjacent labels. Never bind a UI caption, a partial name or a second number.
 names=set()
 for i,v in enumerate(lines):
  if phone_numbers([v])!={number}:continue
  inline=contact_label(NUMBER.sub('',v))
  if valid_name(inline):names.add(inline)
  elif i and not inline:
   prev=contact_label(lines[i-1])
   if valid_name(prev):names.add(prev)
 return names
def connected_label(lines):
 return any(re.match(r'^(?:call )?connected(?:$|[ ,:•–-])',x) or
            re.search(r'(?<!\d)\d{1,2}\s*:\s*[0-5]\d(?!\d)|\b\d+ seconds?\b',x) for x in lines)
def classify(labels,number,name,verified=False):
 lines=[clean(x) for x in labels if x]
 text=' | '.join(lines)
 pc=bool(re.search(r'\b(?:call on (?:this )?pc|transfer to (?:phone|mobile device)|switch to phone|move call to phone|audio on pc)\b',text))
 if any(s in ('answer call','decline','decline call') for s in lines):return 'incoming'
 if not re.search(r'\b(end|hang up|endcall)\b',text) and not (pc and 'mute' in text):return 'idle'
 if re.search(r'\b(incoming|answer call|decline)\b',text):return 'incoming'
 if re.search(r'\b(call ended|disconnected|missed call|busy|no answer)\b',text):return 'ended'
 if re.search(r'\b(transfer to (?:this )?pc|call on (?:your )?(?:phone|mobile device)|switch to pc|move call to pc)\b',text):pc=False
 phones=phone_numbers(lines)
 if phones and phones!={number}:return 'mismatch'
 if re.search(r'\bon hold\b',text):return 'held'
 if re.search(r'\bnot connected\b',text):return 'connecting'
 alias=clean(name)
 matched=bool(phones) or bool(valid_name(alias) and any(contact_label(s)==alias for s in lines)) or (verified and not phones)
 if re.search(r'\b(calling|dialing|dialling|ringing|connecting)\b',text):
  return 'ringing' if matched else 'calling'
 if not pc:return 'route_known' if matched else 'route'
 if not connected_label(lines):return 'timer'
 if any(re.match(r'^(?:unmute\b|microphone muted\b|mic muted\b|you are muted\b)',x) for x in lines):return 'muted'
 if matched:return 'answered'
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
   if not gui.IsIconic(h) and (r-x>900 or b-y>770) and clean(caption) not in ('call on pc','call on phone','call on mobile device'):return
   found.append((h,caption))
  except (psutil.Error,pywintypes.error,OSError):return
 gui.EnumWindows(add,None)
 return found
def read_labels(h,caption):
 import uiautomation as ui
 labels=Snapshot(caption)
 win=ui.ControlFromHandle(h)
 if not win:raise OSError('Call window unavailable')
 for i,(c,depth) in enumerate(ui.WalkControl(win,maxDepth=14)):
  if i>=130:break
  try:
   name=c.Name
   if name:labels.append(name)
   observe(labels,c,name or "")
   if c.ControlTypeName in ('TextControl','ButtonControl','HyperlinkControl','GroupControl','ListItemControl','CustomControl'):
    tip=c.HelpText
    if tip and tip!=name and (not name or phone_numbers([clean(tip)])):labels.append(tip)
  except (COMError,OSError,AttributeError):continue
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
def watch(app,target,alias,read=windows,dial=os.startfile,timeout=65,*,existing=False,microphone=None):
 # An existing, consented handoff and a new Quick call go through the same
 # identity + connected + PC + unmuted gate. Handoffs never dial.
 with ExitStack() as stack:
  try:return _watch(app,target,alias,read,dial,timeout,existing,microphone,stack)
  finally:
   if existing:app.cancel.set()
   app.confirm_id=None
   app.confirmed=False
   app.confirm_phase=''
def _watch(app,target,alias,read,dial,timeout,existing,microphone,stack):
 number=target['phone']
 verified=None
 cards={}
 prompted=None
 frames={};attempts=0;next_try=0;first_seen=False;restored=False
 mic_open=False
 next_probe=0
 needs_rebind=False
 pickup_seen=False
 def ready_mic():
  nonlocal mic_open
  if microphone and not mic_open:
   if app.cancel.is_set():raise InterruptedError()
   app.state='Connecting the call microphone…'
   stack.enter_context(microphone(True,trace))
   mic_open=True
   if hasattr(app,'guard_microphone'):
    app.guard_microphone()
    stack.callback(app.cancel.set)
 def status():
  for i in range(3):
   try:
    fresh=read();frames.clear();frames.update(fresh)
    states={}
    for h in list(cards):
     if time.monotonic()-cards[h][1]>20:cards.pop(h,None)
    for h,x in fresh.items():
     k=classify(x,number,alias,h==verified)
     if k=='idle':
      names=preview_names(x,number)
      if len(names)==1 and not existing:
       if h not in cards:trace('Verified Phone Link dial card number')
       cards[h]=(next(iter(names)),time.monotonic())
      elif phone_numbers([clean(t) for t in x if t]) or names:cards.pop(h,None)
     elif k in ('ended','incoming','mismatch'):cards.pop(h,None)
     elif h in cards and k in ('identity','calling','route'):
      alt=classify(x,number,cards[h][0],False)
      if alt in ('answered','ringing','route_known'):
       k=alt
       cards.pop(h,None)
       trace('Contact matched to the verified dial card')
     states[h]=k
    return states
   except (COMError,OSError):
    if i==2:raise
    trace('Retrying Phone Link scan');time.sleep(.07)
 if app.cancel.is_set():return False
 if existing:
  app.state='Looking for the connected Phone Link call…'
  trace('Checking connected Phone Link call • no dial')
 else:
  if any(v not in ('idle','ended') for v in status().values()):
   app.state='Close the previous call before dialing.';return False
  cards.clear()
  if app.cancel.is_set():return False
  # Phone Link can bind its input when tel: opens, before the first UI frame.
  if microphone:
   ready_mic()
   if app.cancel.is_set():return False
   if any(v not in ('idle','ended') for v in status().values()):
    app.state='Phone Link call appeared during setup • dial stopped';return False
   cards.clear()
   if app.cancel.is_set():return False
  app.state='Waiting for Phone Link • choose Phone Link if prompted'
  trace('Dial requested')
  dial('tel:+91'+number)
 started=time.monotonic()
 deadline=time.monotonic()+timeout
 seen=None
 last_seen=0;last_state=None
 while time.monotonic()<deadline and not app.cancel.wait(.11 if not first_seen else .16):
  active={h:k for h,k in status().items() if k!='idle'}
  if 'incoming' in active.values() or 'mismatch' in active.values():
   trace('Blocked • '+('different number' if 'mismatch' in active.values() else 'incoming call'))
   app.state='Phone Link shows a different number or incoming call • voice blocked';return False
  if len(active)>1:
   if last_state!='multiple':trace('Multiple Phone Link windows • waiting for a single call')
   last_state='multiple';app.confirm_id=None;app.confirmed=False
   verified=None;seen=None;prompted=None;cards.clear()
   if existing:
    app.state='More than one call in Phone Link • handoff stopped';return False
   app.state='Waiting for one Phone Link call window • voice paused'
   continue
  if not active:
   # Phone Link briefly destroys and recreates its call window while routing
   # audio. Keep watching across that UIA gap instead of reporting "no pickup".
   if seen is not None and time.monotonic()-last_seen>8.0:break
   if existing and not first_seen and time.monotonic()-started>2:break
   continue
  h,k=next(iter(active.items()))
  if seen is not None and h!=seen:
   trace('Phone Link window replaced • checking contact again')
   if existing:
    app.state='Phone Link call changed • handoff stopped';return False
   verified=None;app.confirmed=False;app.confirm_id=None;prompted=None
   attempts=0;next_try=0;restored=False;pickup_seen=False
  if existing and not first_seen and k in ('calling','ringing','timer','connecting','held','ended'):
   app.state='Wait for the call to connect in Phone Link before handing over.';return False
  if not first_seen:
   first_seen=True
   deadline=time.monotonic()+timeout
  seen=h;last_seen=time.monotonic()
  if k!=last_state:
   trace(k);last_state=k
   if k in ('route','route_known','timer','ringing'):
    frame=frames[h]
    trace('Route controls • '+','.join(sorted(getattr(frame,'signals',[])))+' • PC actions '+str(len(getattr(frame,'actions',[]))))
  if k in ('identity','calling','route'):
   # A saved name can replace the dialed number before pickup. Ask once
   # while ringing, never send audio on the strength of this click alone.
   app.confirm_phase={'identity':'connected','calling':'ringing','route':'mobile'}[k]
   app.state={'identity':'Connected on PC • confirm the person to start voice',
              'calling':'Ringing • confirm the person now for speech on pickup',
              'route':'Confirm the person to switch this call to PC'}[k]
   if prompted!=h:
    prompted=h
    app.confirmed=False;app.confirm_id=target.get('id')
    trace('Contact confirmation requested • '+app.confirm_phase)
    if read is windows:
     import contact_prompt
     contact_prompt.show(app,target,lambda handle=h:app.confirm_id==target.get('id') and prompted==handle)
   if not getattr(app,'confirmed',False):continue
   verified=h
   prompted=None;app.confirm_id=None;app.confirmed=False;app.confirm_phase=''
   trace('Operator confirmed contact • waiting for connected PC audio')
   continue
  if k not in ('connecting','timer'):
   prompted=None;app.confirm_phase=''
   app.confirm_id=None;app.confirmed=False
  if k=='ended':
   app.state='Phone Link reports the call ended • no speech sent.';return False
  if k in ('held','connecting'):
   app.state='Waiting for Phone Link to resume the call';continue
  if k=='muted':
   app.state='Phone Link is muted • unmute to start Qwen'
   continue
  if k=='timer':
   if phone_numbers([clean(x) for x in frames[h]])=={number}:verified=h
   app.state='Waiting for Phone Link to show Connected or the call timer';continue
  if k in ('route_known','ringing'):
   verified=h
   frame=frames[h]
   if needs_rebind and k=='route_known':
    attempts=0;next_try=0;needs_rebind=False;next_probe=0
    trace('Mobile route seen • requesting a new PC audio stream')
   if k=='route_known' and connected_label([clean(x) for x in frame if x]):
    if not pickup_seen:
     pickup_seen=True
     attempts=0;next_try=0
     trace('Pickup on mobile • requesting PC audio')
    if microphone and not mic_open:
     ready_mic()
     # Refresh UIA controls after switching the microphone.
     continue
   # Phone Link exposes Transfer to PC while ringing, but the call still
   # belongs to the handset until answer. Transfer only after pickup is
   # confirmed by the connected label or call timer.
   limit=4 if pickup_seen else 1
   if pickup_seen and attempts<limit and time.monotonic()>=next_try:
    next_try=time.monotonic()+.35
    if read is windows and not restored and getattr(frame,'actions',[]) and restore(h):
     restored=True
     continue
    if activate(frame,app.cancel,h if read is windows else None,attempts%2==1):
     attempts+=1
     next_try=time.monotonic()+2.5
   if pickup_seen and attempts>=limit and time.monotonic()>=next_try:app.state='Still on mobile • select Transfer to PC in Phone Link'
   elif k=='ringing':app.state='Ringing • waiting for pickup'
   else:app.state='Switching call audio to PC…' if attempts and time.monotonic()<next_try else 'Select Transfer to PC in Phone Link • waiting for PC audio'
   continue
  if k=='answered':
   if app.cancel.is_set():return False
   ready_mic()
   if hasattr(app,'mic_route'):
    if time.monotonic()<next_probe:continue
    if not needs_rebind:app.state='Checking the Phone Link microphone…'
    capture=app.mic_route()
    if capture=='different':
     needs_rebind=True;next_probe=time.monotonic()+.45
     app.state='Phone Link is using another mic • transfer to phone once so Studio can switch back to PC'
     continue
    needs_rebind=False
   if app.cancel.wait(.09):return False
   verified=h
   fresh={w:v for w,v in status().items() if v!='idle'}
   if fresh!={h:'answered'}:
    if 'incoming' in fresh.values() or 'mismatch' in fresh.values():
     app.state='Phone Link contact changed • voice blocked';return False
    if any(w!=h for w in fresh):verified=None
    continue
   finished=threading.Event()
   def supervise():
    import uiautomation as ui
    misses=0
    with ui.UIAutomationInitializerInThread():
     try:
      until=time.monotonic()+165
      while not finished.wait(.4):
       if app.cancel.is_set():return
       if mic_open and time.monotonic()>=until:
        trace('Microphone time limit • ending handoff');app.cancel.set();return
       check={w:v for w,v in status().items() if v!='idle'}
       if check=={h:'answered'}:misses=0;continue
       misses+=1
       if (not check or check=={h:'timer'}) and misses<3:continue
       trace('Call ended or audio route changed • '+','.join(sorted(set(check.values()))));app.cancel.set();return
     except Exception as ex:trace('Monitor interruption '+type(ex).__name__);app.cancel.set()
   monitor=threading.Thread(target=supervise,daemon=True)
   monitor.start()
   app.state='Answered • starting Gren Wall greeting'
   trace('Verified connected PC call • '+('website handoff' if existing else 'quick call'))
   try:app.converse(target)
   finally:finished.set();monitor.join(1)
   return True
 app.confirm_id=None
 reason={'route_known':'Switch audio to PC in Phone Link','multiple':'Multiple Phone Link windows','held':'Call on hold','connecting':'Still connecting','timer':'No connected call timer','route':'Contact not confirmed on mobile','identity':'Contact not confirmed','ringing':'No pickup detected','calling':'Contact or pickup not confirmed','muted':'Unmute Phone Link to use Qwen'}.get(last_state,'Phone Link call not found')
 if needs_rebind:reason='Phone Link kept another microphone. Transfer the call to PC again'
 app.state='Voice stopped' if app.cancel.is_set() else reason+' • no speech sent.'
 return False

