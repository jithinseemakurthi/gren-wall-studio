import sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import cable_route as r
r.runtime.RoInitialize(1)
log=Path(sys.argv[1])/'call-events.log'
pos=log.stat().st_size
flag=log.parent/'mic-test.active'
previous=[r.default(i) for i in range(3)]
if not all(previous):raise RuntimeError('Missing microphone default')
try:
 for i in range(3):
  o=r.create('870AF99C-171D-4F9E-AF0D-E63DF40C2BC9','f8679f50-850a-41cf-9c72-430f290290c8')
  try:r.check(r.method(o,13,r.W,r.U)(o,r.cable,i))
  finally:r.release(o)
 for _ in range(20):
  if all(r.default(i).lower()==r.cable for i in range(3)):break
  time.sleep(.05)
 else:raise RuntimeError('VB-CABLE selection failed')
 flag.write_text(str(time.time()+180))
 print('VB-CABLE ready',flush=True)
 for _ in range(720):
  if not flag.exists() or b'Voice session closed' in log.read_bytes()[pos:]:break
  time.sleep(.25)
finally:
 flag.unlink(missing_ok=True)
 for _ in range(4):
  for i,old in enumerate(previous):
   try:
    if old.lower()!=r.cable:r.restore(i,old)
   except OSError:pass
  time.sleep(.05)
  restored=all(r.default(i).lower()==old.lower() for i,old in enumerate(previous))
  if restored:break
 print('Previous microphone defaults restored',restored,flush=True)
 if not restored:raise RuntimeError('Restore failed')
