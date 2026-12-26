"""Join only a matching, already answered Phone Link call. No dial operations."""
import re
import early_pickup as phone

def connected(read,number,alias,confirmed=None,unmatched=False):
 frames=read()
 live={h:phone.classify(labels,number,alias) for h,labels in frames.items()}
 live={h:k for h,k in live.items() if k!='idle'}
 if len(live)!=1:raise RuntimeError('Phone Link • open one connected call on PC')
 h,k=next(iter(live.items()))
 if k in ('route','route_known'):raise RuntimeError('Phone Link • select Transfer to PC before handing over')
 if k=='identity' and (unmatched or confirmed==h):return h
 if k!='answered':raise RuntimeError('Phone Link • check the number, saved name and connected call timer')
 return h

def join(app,target,alias,read=phone.windows,route=None):
 if route is None:
  from cable_route import temporary as route
 if app.cancel.is_set():return False
 app.state='Checking the microphone before handoff…'
 app.audio_check()
 return phone.watch(app,target,alias,read=read,dial=None,timeout=35,existing=True,microphone=route)

def website(listen,cue,answer,slot,cancel,result):
 from turn_policy import conversation
 return conversation(listen,cue,answer,slot,cancel,result,handoff=True)
