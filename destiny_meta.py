"""Optional paced metadata cache for Destiny, using only existing linked catalogue IDs.
Does not write collection data. Anime poster matches already verified by 4.3.2 may seed it.
"""
import json,time,os,re,logging
from urllib.error import HTTPError
import storage,poster_watch,catalog
LOG=logging.getLogger('destiny-meta')
def tables(c):
 c.execute('CREATE TABLE IF NOT EXISTS f44_metadata(uid TEXT,cat TEXT,item TEXT,identity TEXT,payload TEXT NOT NULL,due INTEGER NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(uid,cat,item))')
 c.execute('CREATE TABLE IF NOT EXISTS f44_metadata_config(uid TEXT PRIMARY KEY,enabled INTEGER NOT NULL,next INTEGER NOT NULL)')
def owner(uid):return bool(uid) and uid==(os.getenv('ANIXART_OWNER_ID') or os.getenv('STEAM_OWNER_ID') or os.getenv('CATALOG_OWNER_ID'))
def config(c,uid):return c.execute('SELECT enabled,next FROM f44_metadata_config WHERE uid=?',(uid,)).fetchone() or (0,0)
def linked(c,uid):
 out=[];matches=poster_watch.records(c,uid);account=storage.account_for(uid);owned=storage.library_owned(c,account) if account else {}
 for cat,item,raw in c.execute('SELECT cat,id,payload FROM f42_items WHERE uid=?',(uid,)):
  x=json.loads(raw);lib=x.get('library') or {};m=lib.get('meta') or {}
  if lib.get('deleted') or lib.get('archived'):continue
  # Metadata in the user's own record always wins. Existing known genres/runtime need no request.
  if m.get('genres') and (cat=='games' or m.get('runtime')):continue
  src=str(m.get('source') or '');sid=str(m.get('id') or '')
  if cat=='games' and not sid:src='steam';sid=str((x.get('game') or {}).get('appId') or (storage.app_for(c,account,x,owned) if account else '') or '')
  if cat=='anime' and not sid:
   rec=matches.get(item)
   if rec and rec[0]==poster_watch.identity(x) and rec[1]=='ready':src='shikimori';sid=rec[3]
  if (cat=='games' and src=='steam' or cat=='anime' and src=='shikimori' or cat=='series' and src in ('tmdb','kinopoisk')) and re.fullmatch(r'[1-9]\d{0,9}',sid):
   ident=poster_watch.identity(x)+':'+src+':'+sid;out.append((cat,item,ident,src,sid,x.get('name',''),(x.get('anixart') or {}).get('original','')))
 return out
def action(db,uid,req):
 if not owner(uid):return 403,{'ok':False,'error':'Обогащение метаданных доступно владельцу'}
 c=db()
 try:
  tables(c);poster_watch.tables(c);op=req.get('action')
  if op in ('start','pause'):c.execute('INSERT OR REPLACE INTO f44_metadata_config VALUES(?,?,0)',(uid,int(op=='start')))
  elif op!='status':return 400,{'ok':False,'error':'Неизвестная операция'}
  c.commit();enabled,due=config(c,uid);records={(cat,item):(ident,payload,stamp,reason) for cat,item,ident,payload,stamp,reason in c.execute('SELECT cat,item,identity,payload,due,reason FROM f44_metadata WHERE uid=?',(uid,))};out={};errors=0;links=linked(c,uid)
  for cat,item,ident,src,sid,name,original in links:
   r=records.get((cat,item))
   if r and r[0]==ident:
    if r[3]:errors+=1
    payload=json.loads(r[1]);
    if payload:out.setdefault(cat,{})[item]=dict(payload,source=src,sourceId=sid,identity=ident,name=name,original=original,stale=bool(r[3]))
  return 200,{'ok':True,'enabled':bool(enabled),'linked':len(links),'ready':sum(map(len,out.values())),'errors':errors,'items':out}
 finally:c.close()
def tick(db,uid,fetch=catalog.detail,now=None):
 now=int(time.time() if now is None else now);c=db()
 try:
  tables(c);poster_watch.tables(c);enabled,due=config(c,uid);c.commit()
  if not enabled or due>now:return False
  done={(cat,item):(ident,stamp,reason) for cat,item,ident,stamp,reason in c.execute('SELECT cat,item,identity,due,reason FROM f44_metadata WHERE uid=?',(uid,))};links=linked(c,uid)
  choice=next((x for x in links if (x[0],x[1]) not in done or done[x[:2]][0]!=x[2] or done[x[:2]][1]<=now),None)
  if not choice:return False
 finally:c.close()
 cat,item,ident,src,sid,_,_=choice;reason='';wait=15;payload={}
 try:
  d=fetch(src,sid)
  if str(d.get('id'))!=sid or d.get('source')!=src:raise ValueError('catalog identity')
  payload={'genres':[g[:80] for g in d.get('genres',[]) if isinstance(g,str)][:30],'runtime':max(0,min(1000,int(d.get('runtime') or 0))),'episodes':sum(max(0,min(10000,int(s.get('total') or 0))) for s in d.get('seasons',[])[:100] if isinstance(s,dict))}
  if not payload['genres'] and not payload['runtime']:raise ValueError('no metadata')
 except Exception as e:reason='HTTP '+str(e.code) if isinstance(e,HTTPError) else 'Каталог недоступен или нет метаданных';wait=300 if isinstance(e,HTTPError) and e.code==429 else 60
 c=db()
 try:
  c.execute('BEGIN IMMEDIATE');enabled,_=config(c,uid)
  if enabled:
   if reason:
    old=c.execute('SELECT payload FROM f44_metadata WHERE uid=? AND cat=? AND item=? AND identity=?',(uid,cat,item,ident)).fetchone()
    if old:payload=json.loads(old[0])
   c.execute('INSERT OR REPLACE INTO f44_metadata VALUES(?,?,?,?,?,?,?)',(uid,cat,item,ident,json.dumps(payload,ensure_ascii=False),now+(3600 if reason else 30*86400),reason));c.execute('UPDATE f44_metadata_config SET next=? WHERE uid=?',(now+wait,uid))
  c.commit();return True
 finally:c.close()
def loop(db):
 while True:
  try:
   uid=os.getenv('ANIXART_OWNER_ID') or os.getenv('STEAM_OWNER_ID') or os.getenv('CATALOG_OWNER_ID')
   worked=bool(uid and tick(db,uid))
  except Exception as e:LOG.warning('Destiny metadata: %s',type(e).__name__);worked=False
  time.sleep(15 if worked else 30)
