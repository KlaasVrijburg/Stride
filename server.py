"""Stride v2: self-hosted starter server (Python 3.10+, standard library)."""
import os, json, sqlite3, hashlib, secrets, hmac, time, re, threading
from contextlib import contextmanager
from collections import deque
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parent
DATABASE_URL=os.environ.get('DATABASE_URL') or os.environ.get('URL_DATABASE')
DB=Path(os.environ.get('STRIDE_DB',str(ROOT/'stride.sqlite3')))
SECURE=os.environ.get('STRIDE_SECURE_COOKIE','1' if DATABASE_URL else '0')=='1'
TTL=30*24*3600
if DATABASE_URL:
 import psycopg
elif os.environ.get('RENDER')=='true':
 raise RuntimeError('DATABASE_URL is required on Render')
class Connection:
 def __init__(self,c):self.c=c
 def execute(self,q,args=()):return self.c.execute(q.replace('?', '%s') if DATABASE_URL else q,args)
 def commit(self):self.c.commit()
@contextmanager
def connect():
 c=psycopg.connect(DATABASE_URL) if DATABASE_URL else sqlite3.connect(DB,timeout=15)
 try:
  yield Connection(c);c.commit()
 except Exception:
  c.rollback();raise
 finally:c.close()
with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS users (email TEXT PRIMARY KEY, name TEXT NOT NULL, salt TEXT NOT NULL, digest TEXT NOT NULL, data TEXT NOT NULL DEFAULT '{}')")
 c.execute('CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, email TEXT NOT NULL, expires BIGINT NOT NULL)')
 c.execute('CREATE INDEX IF NOT EXISTS sessions_expiry ON sessions(expires)')
if not DATABASE_URL:DB.chmod(0o600)
rate_lock=threading.Lock()
attempts={}
def rate_allowed(keys):
 now=time.monotonic()
 with rate_lock:
  if len(attempts)>=10000:
   for k in list(attempts):
    if not attempts[k] or now-attempts[k][-1]>=600:del attempts[k]
   if len(attempts)>=10000:return False
  for key,limit in keys:
   q=attempts.setdefault(key,deque())
   while q and now-q[0]>=600:q.popleft()
   if len(q)>=limit:return False
  for key,_ in keys:attempts[key].append(now)
  return True
def digest(password,salt): return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
def token_hash(t): return hashlib.sha256(t.encode()).hexdigest()
class Handler(BaseHTTPRequestHandler):
 def setup(self):
  super().setup();self.connection.settimeout(20)
 def end_headers(self):
  self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Permissions-Policy','geolocation=(self)')
  if SECURE:self.send_header('Strict-Transport-Security','max-age=31536000')
  super().end_headers()
 def send_json(self,status,payload,cookie=None):
  b=json.dumps(payload,ensure_ascii=False).encode();self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(b)))
  if cookie is not None:self.send_header('Set-Cookie','stride_session='+cookie+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+str(TTL if cookie else 0)+('; Secure' if SECURE else ''))
  self.end_headers();self.wfile.write(b)
 def token(self):
  try:
   x=SimpleCookie(self.headers.get('Cookie',''));return x['stride_session'].value if 'stride_session' in x else ''
  except Exception:return ''
 def user(self,c):
  return c.execute('SELECT u.email,u.name,u.data FROM users u JOIN sessions s ON u.email=s.email WHERE s.token=? AND s.expires>?',(token_hash(self.token()),int(time.time()))).fetchone()
 def payload(self,u):return {'user':{'email':u[0],'name':u[1]},'data':json.loads(u[2])}
 def do_GET(self):
  path=urlparse(self.path).path
  if path=='/healthz':
   try:
    # Avoid keeping the external database awake with routine health checks.
    if not (ROOT/'index.html').is_file():raise RuntimeError('Missing frontend')
    self.send_json(200,{'ok':True})
   except Exception:self.send_json(503,{'ok':False})
   return
  if path=='/api/status':
   with connect() as c:u=self.user(c)
   self.send_json(200,{'stride':True,**(self.payload(u) if u else {'user':None})});return
  if path in ('/','/index.html'):
   b=(ROOT/'index.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(b);return
  self.send_json(404,{'error':'Niet gevonden'})
 def do_POST(self):self.mutate()
 def do_PUT(self):self.mutate()
 def mutate(self):
  if self.headers.get('X-Stride')!='1' or self.headers.get('Content-Type','').split(';')[0]!='application/json':self.send_json(403,{'error':'Ongeldige aanvraag'});return
  origin=self.headers.get('Origin')
  if origin and urlparse(origin).netloc!=self.headers.get('Host'):self.send_json(403,{'error':'Ongeldige herkomst'});return
  try:
   length=int(self.headers.get('Content-Length','0'))
   if length<0 or length>5_000_000:raise ValueError()
   data=json.loads(self.rfile.read(length));assert isinstance(data,dict)
  except Exception:self.send_json(400,{'error':'Ongeldige gegevens'});return
  path=urlparse(self.path).path
  with connect() as c:
   if path in ('/api/register','/api/login') and self.command=='POST':
    email=data.get('email','');password=data.get('password','');name=data.get('name','')
    if not isinstance(email,str) or not isinstance(password,str) or not isinstance(name,str):self.send_json(400,{'error':'Ongeldige invoer'});return
    email=email.strip().lower();name=name.strip()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254 or not 8<=len(password)<=256:self.send_json(400,{'error':'Gebruik een geldig e-mailadres en 8–256 tekens als wachtwoord.'});return
    ip=self.client_address[0]
    if os.environ.get('RENDER')=='true':ip=self.headers.get('X-Forwarded-For',ip).split(',')[-1].strip()
    if not rate_allowed([('ip:'+ip,40),('account:'+email,10)]):self.send_json(429,{'error':'Te veel pogingen. Probeer het over 10 minuten opnieuw.'});return
    if path.endswith('register'):
     if not 1<=len(name)<=60:self.send_json(400,{'error':'Vul je naam in.'});return
     salt=secrets.token_hex(16)
     cur=c.execute('INSERT INTO users(email,name,salt,digest) VALUES(?,?,?,?) ON CONFLICT(email) DO NOTHING',(email,name,salt,digest(password,salt)))
     if cur.rowcount!=1:self.send_json(409,{'error':'Account bestaat al.'});return
    row=c.execute('SELECT salt,digest FROM users WHERE email=?',(email,)).fetchone()
    actual=digest(password,row[0] if row else '0'*32)
    if not row or not hmac.compare_digest(actual,row[1]):self.send_json(401,{'error':'E-mailadres of wachtwoord klopt niet.'});return
    token=secrets.token_urlsafe(32);c.execute('DELETE FROM sessions WHERE expires<? OR token=?',(int(time.time()),token_hash(self.token())));c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(token),email,int(time.time())+TTL));u=c.execute('SELECT email,name,data FROM users WHERE email=?',(email,)).fetchone();c.commit();self.send_json(200,self.payload(u),token);return
   if path=='/api/logout' and self.command=='POST':c.execute('DELETE FROM sessions WHERE token=?',(token_hash(self.token()),));c.commit();self.send_json(200,{'ok':True},'');return
   u=self.user(c)
   if not u:self.send_json(401,{'error':'Log opnieuw in.'});return
   if path=='/api/delete-account' and self.command=='POST':
    password=data.get('password','');row=c.execute('SELECT salt,digest FROM users WHERE email=?',(u[0],)).fetchone()
    if not isinstance(password,str) or len(password)>256 or not rate_allowed([('delete:'+u[0],5)]) or not hmac.compare_digest(digest(password,row[0]),row[1]):self.send_json(403,{'error':'Wachtwoord onjuist of te veel pogingen.'});return
    c.execute('DELETE FROM sessions WHERE email=?',(u[0],));c.execute('DELETE FROM users WHERE email=?',(u[0],));c.commit();self.send_json(200,{'ok':True},'');return
   if path=='/api/data' and self.command=='PUT':
    if not isinstance(data.get('logs'),list) or not isinstance(data.get('plan'),list) or not isinstance(data.get('settings'),dict):self.send_json(400,{'error':'Ongeldige trainingsdata'});return
    c.execute('UPDATE users SET data=? WHERE email=?',(json.dumps(data,ensure_ascii=False),u[0]));c.commit();self.send_json(200,{'ok':True});return
   self.send_json(404,{'error':'Niet gevonden'})
if __name__=='__main__':
 host=os.environ.get('STRIDE_HOST','0.0.0.0' if os.environ.get('RENDER') else '127.0.0.1');port=int(os.environ.get('PORT','8000'));print(f'Stride draait op http://{host}:{port}',flush=True);ThreadingHTTPServer((host,port),Handler).serve_forever()
