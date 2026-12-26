import gpu_runtime
import os,sys,threading,time,secrets,re,subprocess,io,base64,traceback
from pathlib import Path
root=Path(__file__).resolve().parent
os.chdir(root)
os.environ['HF_HUB_OFFLINE']='1'
if sys.stdout is None:sys.stdout=sys.stderr=open(os.devnull,'w')
import lead_link
lead_link.PORT=47845
def err():
 try:
  with open('studio-errors.log','a',encoding='utf8') as f:
   print(time.strftime('%Y-%m-%d %H:%M:%S'),file=f)
   traceback.print_exc(file=f)
 except OSError:pass
def load_llm(root):
  settings=root/'magnitude-model.txt'
  if settings.exists():
   from magnitude_local import Magnitude
   provider=Magnitude(settings.read_text('utf-8-sig').strip())
   provider.start()
   return provider,None,0
  from llama_cpp import Llama,LlamaGrammar
  grammar=LlamaGrammar.from_string(r'root ::= [\u0c00-\u0c63\u200c\u200d ,]+ [.!?]',verbose=False)
  import gpu_runtime,llama_cpp
  layers=gpu_runtime.layers() if llama_cpp.llama_supports_gpu_offload() else 0
  model=Llama(n_gpu_layers=layers,model_path=str(root/'llm/gren.gguf'),n_ctx=1536,n_threads=6,n_threads_batch=8,n_batch=128,flash_attn=True,verbose=False)
  return model,grammar,layers

class Studio(lead_link.Bridge):
 def __init__(self):
  self.engine_status=""
  self.profile='warm'
  self.vad=None;self.reply_ms=None;self.barges=0
  try:
   style=(root/'voice-style.txt').read_text('utf8').strip()
   if style in ('warm','quick','personal'):self.profile=style
  except (OSError,UnicodeError):pass
  self.selected=None
  from voice_setup import Setup
  self.enrollment=Setup(self)
  self.confirm_id=None;self.confirmed=False
  self.confirm_phase=''
  self.repeat_voice=threading.Event()
  self.listening=False;self.mic_state=''
  self.key=secrets.token_hex(24)
  self.state='Starting local voice models…'
  self.voice=None;self.live=None;self.result=None;self.session=""
  self.wanted=self.cliptext=''
  self.prefetching=False
  self.clip=self.preview=self.ai=None
  self.cancel=threading.Event()
  self.busy=True
  self.rev=''
  self.greeted=False
  self.last=time.monotonic()
  super().__init__(self.note)
 def note(self,k,*args):
  if k=='state':self.state=args[0]
 def warm(self,checking=False):
  try:
   start=time.perf_counter()
   from concurrent.futures import ThreadPoolExecutor
   def recognition():
    import sherpa_onnx
    class Telugu:
     def __init__(self):
      self.te=sherpa_onnx.OfflineRecognizer.from_nemo_ctc(model=str(root/'teasr/model.int8.onnx'),tokens=str(root/'teasr/tokens.txt'),num_threads=6)
     def hear(self,audio,lang):
      stream=self.te.create_stream()
      stream.accept_waveform(16000,audio)
      self.te.decode_stream(stream)
      return stream.result.text.strip()
    return Telugu()
   def listener():
    import turn_audio
    return turn_audio.load_vad()
   self.state='Loading Qwen and Telugu voice…'
   self.turbo=None
   with ThreadPoolExecutor(5) as pool:
    # SciPy checks torch.Tensor during resampling. Finish that import
    # before allowing playback, even when all voice clips are cached.
    torch_init=pool.submit(__import__,'torch')
    self._loading_model=pool.submit(load_llm,root)
    recognizer=pool.submit(recognition)
    voice=pool.submit(self.load_voice)
    vad=pool.submit(listener)
    try:
     import handoff_dialog as local_dialog
     import early_pickup,uiautomation,audio_health,te_response,te_topics
     te_response.trained()
     te_topics.load()
     voice.result()
     if not self._loading_model.done():
      self.state='Telugu voice loaded • waiting for Magnitude…' if (root/'magnitude-model.txt').exists() else 'Telugu voice loaded • finishing Qwen…'
     self.live=local_dialog.Live(self)
     self.live.prime()
     try:self.vad=vad.result()
     except Exception:
      self.vad=None
      err()
     torch_init.result()
     self.ai=recognizer.result()
    finally:self._loading_model=None
   print('Model initialization %.1fs'%(time.perf_counter()-start),file=open('gpu-session.log','a',encoding='utf8'))
   self.state=getattr(self.live,'engine_label','Qwen ready')
   if getattr(self.live,'magnitude',None):self.engine_status=self.state+' · ready'
   print('Voice ready',self.state,file=open('gpu-session.log','a',encoding='utf8'))
   threading.Thread(target=self.warm_dynamic,daemon=True).start()
  except Exception:
   err()
   self.state='Check Magnitude and press Start Qwen' if (root/'magnitude-model.txt').exists() else 'Voice startup failed • restart Studio'
  finally:
   if not checking:
    with self.lock:
     self.busy=False
     if self.ai and self.voice and getattr(self,'resume_setup',False):
      try:self.enrollment.resume()
      except Exception:err();self.busy=False
 def audio_check(self):
  import sounddevice as sd,cable_voice,audio_health,live_listen
  audio_health.writable()
  for attempt in range(2):
   try:
    cable_voice.preflight()
    return live_listen.input_format(sd)[1]
   except (RuntimeError,sd.PortAudioError):
    if attempt:raise
    self.state='Refreshing Bluetooth audio…'
    sd._terminate()
    sd._initialize()
 def mic_route(self):
  import audio_health,early_pickup
  self.mic_state=audio_health.call_route(self.cancel,early_pickup.trace)
  return self.mic_state
 def check_engine(self):
  try:
   import audio_health
   if not self.ai:
    self.warm(True)
    if not self.ai:
     self.engine_status='Startup failed • try again'
     return
   self.engine_status='Qwen ready • checking audio devices'
   rate=self.audio_check()
   self.engine_status='Testing two Telugu greetings on VB-CABLE…'
   def log_check(msg):
    with open('gpu-session.log','a',encoding='utf8') as log:print(msg,file=log)
   import sounddevice as sd
   try:audio_health.loopback(self.prompts['check'],self.cancel,log_check)
   except sd.PortAudioError:
    # The cached device number may still be valid after reconnect even
    # though the underlying stream is stale. Only retry an isolated check.
    if self.cancel.is_set():raise InterruptedError()
    audio_health.require_isolated()
    log_check('Refreshing Windows audio after VB-CABLE stream startup failure')
    self.engine_status='Refreshing audio devices and retrying once…'
    sd._terminate()
    sd._initialize()
    rate=self.audio_check()
    audio_health.loopback(self.prompts['check'],self.cancel,log_check)
   self.engine_status=self.live.engine_label+' • VB-CABLE passed twice • Motorola '+str(rate//1000)+' kHz'
   self.state='Waiting for a call • PC transfer checked on pickup'
  except InterruptedError:
   self.engine_status='Audio check stopped'
   self.state='Audio check stopped'
  except audio_health.AudioProblem as ex:
   self.engine_status=str(ex)
   self.state='Audio unavailable • '+str(ex)
  except Exception:
   err()
   self.engine_status='Audio check failed • reconnect Motorola and check VB-CABLE'
   self.state='Audio unavailable • retry audio check'
  finally:
   self.busy=False
   print(self.engine_status,file=open('gpu-session.log','a',encoding='utf8'))
 def load_voice(self):
  from te_speech import Voices
  self.voice=Voices(root)
  from personal_tone import Profile,FILE
  if (root/FILE).exists():
   try:
    self.voice.personal=Profile.load(root)
    self.voice.clips['personal']=self.voice.personal.clips
   except Exception:
    err()
    self.enrollment.message='Please record your voice again.'
  if self.profile=='personal' and not self.voice.personal:
   self.profile='warm'
   self.engine_status='My voice unavailable • Warm selected'
  self.prompts=self.voice.select(self.profile)
  for style in ('warm','quick'):
   if not self.voice.clips[style].keys()==self.prompts.keys():self.voice.ensure(style)
 def warm_dynamic(self):
  # Business answers are already in memory. Do not gate pickup on Torch.
  if self.voice.personal:
   try:self.voice.personal.warm()
   except Exception:err()
  for style in (('quick','warm') if self.profile=='quick' else ('warm','quick')):
   try:self.voice.ensure(style)
   except Exception:err()
  if self.voice.personal:
   try:self.voice.prepare_fast()
   except Exception:err()
   # Compatibility with profiles saved before the phrase bank existed.
   # Avoid regenerating or overwriting the user's original voice profile.
   profile=self.voice.personal
   if profile and not profile.phrases:
    try:
     def cancelled():
      if self.voice.personal is not profile:return True
      while self.busy or self.in_demo:
       if self.voice.personal is not profile:return True
       time.sleep(.24)
      return False
     profile.prepare_phrases(self.voice,cancelled)
    except InterruptedError:pass
    except Exception:err()
 def prime(self):
  try:self.live.prime()
  except Exception:err()
  finally:self.prefetching=False
 def run(self,target,dial=False,alias=''):
  try:
   import audio_health
   if self.website:
    import uiautomation as ui,website_handoff,early_pickup
    with ui.UIAutomationInitializerInThread():
     try:
      if not website_handoff.join(self,target,alias):early_pickup.trace(self.state)
     except RuntimeError as exc:
      self.state=str(exc);early_pickup.trace(self.state)
   elif dial:
    import uiautomation as ui,early_pickup as pickup
    with ui.UIAutomationInitializerInThread():
     import sounddevice as sd,cable_voice
     try:
      rate=self.audio_check()
      pickup.trace('VB-CABLE output and Motorola input checked • %d Hz'%rate)
     except audio_health.AudioProblem as exc:
      self.state=str(exc)+' • no call placed';pickup.trace(self.state);return
     except (sd.PortAudioError,RuntimeError):
      self.state='Check VB-CABLE and Motorola Bluetooth. No call placed.'
      pickup.trace('Motorola unavailable before dial');return
     import cable_route
     try:
      # Quick call has explicit temporary mic opt-in. Bind before tel: opens.
      if not pickup.watch(self,target,alias,microphone=cable_route.temporary):pickup.trace(self.state)
     except RuntimeError as exc:
      self.state=str(exc)
      pickup.trace(self.state)
     finally:self.cancel.set()
   else:self.converse(target)
  except InterruptedError:
   self.state='Voice stopped'
  except Exception as e:
   import early_pickup
   early_pickup.trace('Phone Link failed • '+type(e).__name__)
   err();self.state='Phone Link unavailable • check the call before retrying'
  finally:
   import early_pickup
   self.listening=False;self.confirm_id=None;self.confirmed=False
   self.confirm_phase='';self.repeat_voice.clear()
   early_pickup.trace('Voice session closed')
   self.cancel.set();self.busy=self.in_demo=False
 def guard_microphone(self):
  import early_pickup
  def guard(stop):
   limit=time.monotonic()+165
   while not stop.wait(.25):
    if not self.in_demo or self.cancel is not stop:return
    if time.monotonic()>=limit or not (root/'mic-test.active').exists():
     early_pickup.trace('Microphone session expired')
     stop.set();return
  threading.Thread(target=guard,args=(self.cancel,),daemon=True).start()
 def converse(self,target):
  try:
   import handoff_dialog as local_dialog
   import cable_route,early_pickup
   self.state='Connecting VB-CABLE to Phone Link…'
   try:
    with cable_route.session(self.cancel,early_pickup.trace):
     local_dialog.dialogue(self.ai,self.turbo,self,self.cancel,self.note,self.clip)
   except InterruptedError:
    self.state='Call ended before audio started';return
   except RuntimeError as exc:
    early_pickup.trace('Voice route stopped • '+type(exc).__name__)
    self.state='Phone Link microphone unavailable • check VB-CABLE and PC audio';return
   with self.lock:
    if target:
     self.pending.update(test=False,studio=True,id=target['id'],phone=target['phone'])
    self.state=self.pending['text']
  except Exception:
   err();self.state='Call interrupted • check Phone Link'
 def handle(self,d):
  op=d['op']
  if op=='session' and self.key and secrets.compare_digest(self.key,d.get('join','')):
   self.key=None
   print('Studio paired',file=open('gpu-session.log','a',encoding='utf8'))
   return super().handle(dict(op='pair',pin=self.pin))
  if not self.paired or not secrets.compare_digest(self.token,d.get('token','')):return 403,{}
  self.last=time.monotonic()
  if op in ('dial','talk','arm'):
   import early_pickup
   early_pickup.trace({'dial':'Quick call received','talk':'Manual speech received','arm':'Quick call button pressed'}[op])
   if op=='arm':return 200,dict(ready=bool(self.ai and not self.busy and not self.pending))
  if op in ('voiceRecord','voiceSave','voiceCancel','voiceRemove','voiceListen'):
   return self.enrollment.handle(d)
  if op=='voiceStyle':
   style=d.get('style')
   if style not in ('warm','quick') and not (style=='personal' and getattr(self.voice,'personal',None)):return 400,{}
   if not self.ai or self.busy or self.pending or self.in_demo or self.prefetching:return 409,{}
   previous=self.profile
   prompts=self.voice.select(style)
   try:
    tmp=root/'voice-style.tmp'
    with tmp.open('w',encoding='utf8') as f:
     f.write(style)
     f.flush()
     os.fsync(f.fileno())
    tmp.replace(root/'voice-style.txt')
    if (root/'voice-style.txt').read_text('utf8')!=style:raise OSError('Could not verify voice selection')
   except (OSError,UnicodeError):
    err()
    self.voice.select(previous)
    return 507,dict(error='Voice selection could not be saved. Try again.')
   self.prompts=prompts
   self.profile=style
   self.live.sounds.clear()
   self.live.preview_history.clear()
   self.result=None;self.reply_ms=None
   return 200,dict(voiceStyle=style)
  if op=='startEngine':
   if self.busy or self.pending or self.in_demo or self.prefetching:return 409,{}
   self.busy=True
   self.cancel.clear()
   self.engine_status='Starting Qwen…'
   threading.Thread(target=self.check_engine,daemon=True).start()
   return 200,{}
  if op=='poll':
   return 200,dict(myVoice=self.enrollment.status(),voiceStyle=self.profile,interruptions=self.vad is not None,bargeCount=self.barges,replyMs=self.reply_ms,selection=self.selected if self.in_demo or self.pending else None,engineStatus=self.engine_status,cliptext=self.cliptext,preparing=self.prefetching,confirm_id=self.confirm_id if self.in_demo else None,confirmPhase=self.confirm_phase,micState=self.mic_state,canRepeat=bool(self.in_demo and self.listening and not self.cancel.is_set() and not self.repeat_voice.is_set()),studio=True,greeted=self.greeted,state=self.state,ready=bool(self.ai),busy=self.busy,active=self.in_demo,rev=self.rev,pending=None if self.busy else self.pending,target=None)
  if op=='answer':return 200,dict(result=self.result)
  if op=='question' and self.ai and not self.busy and not self.pending:
   q=str(d.get('text','')).strip()
   if not 1<=len(q)<=250:return 400,{}
   if self.session!=d.get('session'):self.live.preview_history.clear()
   self.session=d.get('session')
   self.result=None;self.cancel.clear();self.busy=True;self.state='Qwen generating Telugu…'
   threading.Thread(target=self.live.preview,args=(q,),daemon=True).start()
   return 200,{}
  if op=='preview':return 200,dict(audio=self.preview,rev=self.rev)
  if op=='confirmConnected':
   if not self.in_demo or self.cancel.is_set() or not self.confirm_id or d.get('id')!=self.confirm_id:return 409,{}
   self.confirmed=True
   return 200,{}
  if op=='repeatVoice':
   if not self.in_demo or not self.listening or self.cancel.is_set() or not self.selected or self.selected['id']!=d.get('id') or self.repeat_voice.is_set():return 409,{}
   self.repeat_voice.set()
   return 200,{}
  if op=='stopPreview':
   if self.busy and not self.in_demo and self.session==d.get('session') and self.state=='Qwen generating Telugu…':self.cancel.set()
   return 200,{}
  if op=='stop':
   self.cancel.set()
   return 200,{}
  if op=='ack':
   response=super().handle(d)
   if not self.pending:self.selected=None
   return response
  if self.busy or not self.ai or self.pending:return 409,{}
  if op in ('prepare','prefetch'):
   notes=str(d.get('text','')).strip()
   if len(notes)>600:return 400,{}
   if self.cliptext!=notes or not self.rev:
    self.cliptext=notes
    self.rev=secrets.token_hex(12)
    self.live.preview_history.clear()
    self.state=getattr(self.live,'engine_label','Qwen ready')
    if not self.prefetching:
     self.prefetching=True
     threading.Thread(target=self.prime,daemon=True).start()
   return 200,dict(rev=self.rev)
  if op in ('dial','handoff') and d.get('permission') is True and self.rev and self.rev==d.get('rev'):
   if op=='handoff' and d.get('websiteConsent') is not True:return 403,{}
   t=d.get('lead')
   if t is not None and (not re.fullmatch('[0-9a-f-]{36}',t['id']) or not re.fullmatch('[0-9]{10}',t['phone']) or t['s']==5):return 400,{}
   if (not t or t['phone'][0]=='0' or not re.fullmatch('[0-9a-f-]{36}',t['id']) or t['id']==getattr(self,'used',None)):return 400,{}
   if (d.get('live') is not True or d.get('tempMic') is not True):return 409,{}
   if t:self.used=t['id'];self.selected=dict(t)
   self.website=op=='handoff'
   self.temp_mic=d.get('tempMic') is True

   self.greeted=False
   self.reply_ms=None;self.barges=0
   self.mic_state='';self.listening=False;self.repeat_voice=threading.Event()
   self.confirm_phase=''
   self.confirm_id=None;self.confirmed=False
   self.cancel=threading.Event()
   self.busy=self.in_demo=True
   self.state='Checking current Phone Link call…' if self.website else 'Starting Qwen conversation…'
   threading.Thread(target=self.run,args=(t,op=="dial",str(d.get("alias",""))[:64]),daemon=True).start()
   return 200,{}
  return 400,{}
if __name__=='__main__':
 import win32api,win32event,winerror,stable_window as call_window
 try:
  wake=win32event.CreateEvent(None,False,False,r'Local\GrenWallStudioCallsV12')
  if win32api.GetLastError()==winerror.ERROR_ALREADY_EXISTS:
   win32event.SetEvent(wake)
   sys.exit(0)
  from http.server import ThreadingHTTPServer
  class SingleServer(ThreadingHTTPServer):
   allow_reuse_address=False
   def server_bind(self):
    import socket
    self.socket.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
    super().server_bind()
  lead_link.ThreadingHTTPServer=SingleServer
  s=Studio()
  s.resume_setup=True
  browser=Path(os.environ['ProgramFiles(x86)'])/'Microsoft/Edge/Application/msedge.exe'
  def launch():
   with s.lock:
    s.key=secrets.token_hex(24)
    s.token=secrets.token_hex(32)
    s.paired=False
    s.last=time.monotonic()
    url=(root/'Gren-Wall.html').as_uri()+'#local-test='+s.key
   subprocess.Popen([str(browser),'--app='+url])
   threading.Thread(target=call_window.apply,daemon=True).start()
   return time.monotonic()
  threading.Thread(target=s.warm,daemon=True).start()
  opened=0 if '--background' in sys.argv else launch()
  while time.monotonic()-s.last<240 or s.busy or call_window.locate():
   if s.in_demo and time.monotonic()-s.last>85 and not call_window.locate():s.cancel.set()
   if win32event.WaitForSingleObject(wake,1500)==0:
    if not call_window.show() and (not opened or s.paired or time.monotonic()-opened>5):opened=launch()
  s.close()
 except Exception:
  err()
  import ctypes
  ctypes.windll.user32.MessageBoxW(0,'Cannot start the voice engine. Check the Studio log.','Gren Wall',64)
