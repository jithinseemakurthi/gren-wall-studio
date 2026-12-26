import ctypes as c,uuid,psutil,sys,os
from contextlib import contextmanager
V=c.c_void_p;P=c.POINTER;U=c.c_uint;W=c.c_wchar_p
ole=c.windll.ole32;runtime=c.windll.combase
def guid(x):return c.create_string_buffer(uuid.UUID(x).bytes_le)
def check(hr):
 if hr<0:raise OSError(hex(hr&0xffffffff))
def method(obj,index,*types):
 return c.WINFUNCTYPE(c.c_long,V,*types)(c.cast(obj,P(P(V))).contents[index])
def create(clsid,iid):
 o=V();check(ole.CoCreateInstance(guid(clsid),None,1,guid(iid),c.byref(o)));return o
def release(o):
 if o:method(o,2)(o)
def hs(s):
 o=V();check(runtime.WindowsCreateString(W(s),len(s),c.byref(o)));return o
def factory():
 o=V();name=hs('Windows.Media.Internal.AudioPolicyConfig')
 try:check(runtime.RoGetActivationFactory(name,guid('ab3d4648-e242-459f-b02f-541c70306324'),c.byref(o)))
 finally:runtime.WindowsDeleteString(name)
 return o
def appget(o,pid,role):
 h=V();hr=method(o,26,U,U,U,P(V))(o,pid,1,role,c.byref(h))
 # Windows returns E_INVALIDARG for a process/role which has never stored
 # an app-specific endpoint. This is the normal first-run state, equivalent
 # to an empty preference, and may be set for this verified call.
 if hr<0 and hr&0xffffffff not in (0x80070490,0x80070057):check(hr)
 if not h:return ''
 try:
  runtime.WindowsGetStringRawBuffer.restype=W
  return runtime.WindowsGetStringRawBuffer(h,None)
 finally:runtime.WindowsDeleteString(h)
def appset(o,pid,role,device):
 h=hs(device) if device else V()
 try:check(method(o,25,U,U,U,V)(o,pid,1,role,h))
 finally:runtime.WindowsDeleteString(h)
def default(role):
 o=create('BCDE0395-E52F-467C-8E3D-C4579291692E','A95664D2-9614-4F35-A746-DE8DB63617E6')
 d=V();w=V()
 try:
  check(method(o,4,U,U,P(V))(o,1,role,c.byref(d)))
  check(method(d,5,P(V))(d,c.byref(w)))
  return c.wstring_at(w)
 finally:ole.CoTaskMemFree(w);release(d);release(o)
def restore(role,original=None):
 if default(role).lower()!=cable:return
 o=create('870AF99C-171D-4F9E-AF0D-E63DF40C2BC9','f8679f50-850a-41cf-9c72-430f290290c8')
 try:check(method(o,13,W,U)(o,original or real,role))
 finally:release(o)
cable='{0.0.1.00000000}.{0e652275-d30e-4d16-a642-e5ba9ae05a50}'
real='{0.0.1.00000000}.{2c5688ca-d500-4804-85c9-14e76436c506}'
device=r'\\?\SWD#MMDEVAPI#'+cable+'#{2eef81be-33fa-4800-9670-1cd474972c3f}'
def pid():
 return next(p.pid for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower()=='phoneexperiencehost.exe')
@contextmanager
def route():
 hr=runtime.RoInitialize(1)
 o=None;prev={}
 try:
  n=pid();o=factory()
  for i in (0,1,2):prev[i]=appget(o,n,i)
  for i in prev:appset(o,n,i,device)
  if not all(cable in appget(o,n,i).lower() for i in prev):raise RuntimeError('Routing not applied')
  yield
 finally:
  try:
   if prev and psutil.pid_exists(n) and psutil.Process(n).name().lower()=='phoneexperiencehost.exe':
    for i,value in prev.items():
     try:
      if cable in appget(o,n,i).lower():appset(o,n,i,value)
     except OSError:pass
  finally:
   release(o)
   if hr>=0:runtime.RoUninitialize()

@contextmanager
def session(stop,trace):
 from pathlib import Path
 import time
 marker=Path(__file__).parent/'mic-test.active'
 if marker.exists() and float(marker.read_text())>time.time() and all(default(i).lower()==cable for i in range(3)):
  trace('Temporary VB-CABLE microphone verified')
  if stop.wait(.45):raise InterruptedError()
  yield
  return
 from contextlib import ExitStack
 with ExitStack() as stack:
  for attempt in range(12):
   if stop.is_set():raise InterruptedError()
   try:
    stack.enter_context(route())
    trace('Phone Link capture preference verified • CABLE Output')
    break
   except (OSError,StopIteration,RuntimeError):
    if stop.wait(.16):raise InterruptedError()
  else:
   trace('Phone Link microphone route unavailable')
   raise RuntimeError('No Phone Link microphone session')
  if stop.wait(.38):raise InterruptedError()
  yield


@contextmanager
def temporary(enabled,trace):
 if not enabled:
  yield
  return
 from pathlib import Path
 import subprocess,time
 base=Path(__file__).parent
 flag=base/'mic-test.active'
 if flag.exists():raise RuntimeError('Another temporary microphone session exists • dial blocked')
 with open(base/'mic-temp.log','a') as out:
  proc=subprocess.Popen([sys.executable,str(base/'temporary_mic.py'),str(base)],stdout=out,stderr=out,creationflags=0x08000000)
 try:
  for _ in range(100):
   if proc.poll() is not None:break
   if flag.exists() and flag.stat().st_size:
    trace('Temporary VB-CABLE ready')
    yield
    return
   time.sleep(.05)
  raise RuntimeError('Check Realtek and VB-CABLE defaults • dial blocked')
 finally:
  flag.unlink(missing_ok=True)
  try:code=proc.wait(timeout=5)
  except subprocess.TimeoutExpired:code=-1
  if code:raise RuntimeError('Check Windows microphone • automatic switch or restoration failed')
  trace('Previous microphone defaults restored')
