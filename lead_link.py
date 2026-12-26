import json,secrets,time,threading,re
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
HOST='127.0.0.1'
PORT=47831
class Bridge:
 def __init__(self,post):
  self.post=post
  self.lock=threading.RLock()
  self.pin=str(secrets.randbelow(90000000)+10000000)
  self.token=secrets.token_hex(32)
  self.paired=False
  self.failures=[]
  self.target=None
  self.pending=None
  self.in_demo=False
  self.lastpoll=0
  bridge=self
  class Handler(BaseHTTPRequestHandler):
   def log_message(self,*a):pass
   def setup(self):
    super().setup()
    self.connection.settimeout(3)
   def valid(self):
    return self.path=='/lead' and self.headers.get('Host')==f'{HOST}:{PORT}' and self.headers.get('Origin')=='null'
   def reply(self,code,obj):
    body=json.dumps(obj).encode()
    self.send_response(code)
    self.send_header('Content-Type','application/json')
    self.send_header('Cache-Control','no-store')
    self.send_header('Access-Control-Allow-Origin','null')
    self.send_header('Access-Control-Allow-Methods','POST')
    self.send_header('Access-Control-Allow-Headers','content-type')
    self.send_header('Access-Control-Allow-Private-Network','true')
    self.send_header('Content-Length',str(len(body)))
    self.end_headers()
    self.wfile.write(body)
   def do_OPTIONS(self):
    if self.valid():self.reply(200,{})
    else:self.send_error(403)
   def do_POST(self):
    if not self.valid():return self.send_error(403)
    try:
     n=int(self.headers.get('Content-Length',0))
     if self.headers.get('Content-Type')=='application/pdf':
      if not 65<n<=10485825:raise ValueError()
      auth=self.rfile.read(65)
      if not bridge.paired or not secrets.compare_digest(auth,(bridge.token+'\n').encode()):return self.reply(403,{})
      import pdf_local
      if not pdf_local.gate.acquire(False):return self.reply(409,{})
      try:
       rows=pdf_local.scan(self.rfile.read(n-65))
      finally:pdf_local.gate.release()
      return self.reply(200,{'rows':rows})
     if not 0<n<4096:raise ValueError()
     d=json.loads(self.rfile.read(n))
     with bridge.lock:code,obj=bridge.handle(d)
    except Exception:code,obj=400,{}
    self.reply(code,obj)
  self.http=ThreadingHTTPServer((HOST,PORT),Handler)
  threading.Thread(target=self.http.serve_forever,daemon=True).start()
 def handle(self,d):
  now=time.monotonic()
  if d['op']=='pair':
   self.failures=[t for t in self.failures if now-t<60]
   if len(self.failures)>=5:return 429,{}
   if self.paired or not secrets.compare_digest(str(d.get('pin','')),self.pin):
    self.failures.append(now);return 403,{}
   self.paired=True
   self.post('link','Dashboard paired • Choose a lead')
   return 200,{'token':self.token}
  if not self.paired or not secrets.compare_digest(self.token,str(d.get('token',''))):return 403,{}
  if d['op']=='poll':self.lastpoll=now
  t=self.current()
  if d['op']=='attach':
   if self.in_demo or self.pending or t:return 409,{}
   if not re.fullmatch('[0-9]{10}',d['phone']) or not re.fullmatch('[0-9a-f-]{36}',d['id']):return 400,{}
   name=' '.join(str(d['name']).split())[:50]
   self.target={'id':d['id'],'name':name,'phone':d['phone'],'expires':now+300}
   self.post('link',name[:32]+' • ending '+d['phone'][-4:])
  elif d['op']=='cancel' and t and d['id']==t['id']:
   self.target=None
   self.post('link','Dashboard paired • Choose a lead')
  elif d['op']=='ack' and self.pending and self.pending['id']==d['id']:
   if self.pending.get("test"):
    from local_dialog import log
    log("Dashboard acknowledged demo result")
   self.pending=None
   self.post('link','Synced • Choose another lead')
  elif d['op']!='poll':return 409,{}
  return 200,{'target':self.current(),'pending':self.pending}
 def current(self):
  with self.lock:
   if self.target and self.target['expires']<time.monotonic():
    self.target=None
    self.post('link','Selection expired • Choose a lead')
   return self.target
 def record(self,target,text):
  with self.lock:
   if not target or self.current()!=target:return False
   self.pending={'id':target['id'],'phone':target['phone'],'text':text[:600],'when':int(time.time()*1000)}
   self.target=None
   self.post('link','Reply ready • Keep dashboard open to sync')
   return True
 def close(self):
  self.http.shutdown()
  self.http.server_close()

