"""4.3.2: resumable owner-only cover enrichment, separate from collection revisions."""
import hashlib,json,logging,os,re,time,unicodedata
from urllib.error import HTTPError
import catalog,storage
LOG=logging.getLogger('poster-watch')

def tables(c):
    c.execute('CREATE TABLE IF NOT EXISTS f432_posters(uid TEXT,item TEXT,identity TEXT,status TEXT,poster TEXT,source_id TEXT,reason TEXT,attempts INTEGER,due INTEGER,PRIMARY KEY(uid,item))')
    c.execute('CREATE TABLE IF NOT EXISTS f432_poster_config(uid TEXT PRIMARY KEY,enabled INTEGER NOT NULL,next INTEGER NOT NULL DEFAULT 0,error TEXT NOT NULL DEFAULT "")')

def owner(uid):return bool(uid) and uid==(os.getenv('ANIXART_OWNER_ID') or os.getenv('STEAM_OWNER_ID') or os.getenv('CATALOG_OWNER_ID'))
def norm(s):
    s=unicodedata.normalize('NFKC',str(s or '')).casefold().replace('ё','е')
    return ''.join(x for x in s if x.isalnum())
def identity(x):
    m=x.get('library',{}).get('meta',{});a=x.get('anixart') or {}
    return hashlib.sha256(storage.dump([x.get('name'),a.get('original'),m.get('source'),m.get('id')]).encode()).hexdigest()
def items(c,uid):
    return [x for r in c.execute("SELECT payload FROM f42_items WHERE uid=? AND cat='anime' ORDER BY pos",(uid,)) if not (x:=storage.load(r[0])).get('library',{}).get('deleted')]
def existing(x):return bool(x.get('library',{}).get('meta',{}).get('poster'))
def settings(c,uid):
    return c.execute('SELECT enabled,next,error FROM f432_poster_config WHERE uid=?',(uid,)).fetchone() or (1,0,'')
def put_config(c,uid,enabled,next=0,error=''):
    c.execute('INSERT OR REPLACE INTO f432_poster_config VALUES(?,?,?,?)',(uid,int(enabled),int(next),error))
def records(c,uid):
    return {r[0]:r[1:] for r in c.execute('SELECT item,identity,status,poster,source_id,reason,attempts,due FROM f432_posters WHERE uid=?',(uid,))}
def match(x,rows):
    """Never infer a season or accept a fuzzy top hit; preserve digits and season words."""
    a=x.get('anixart') or {};original=norm(a.get('original'));name=norm(x.get('name'))
    # Requiring original when available avoids same translated title across seasons.
    candidates={}
    for r in rows:
        if not isinstance(r,dict) or not str(r.get('id','')).isdigit():continue
        names={norm(r.get('original')),norm(r.get('name')),norm(r.get('russian')),norm(r.get('english')),*(norm(v) for v in (r.get('synonyms') or []) if isinstance(v,str))}-{''}
        if original and original in names or not original and name and name in names:
            candidates[str(r['id'])]=r
    if len(candidates)!=1:return None,'Несколько совпадений' if candidates else 'Нет точного совпадения'
    r=next(iter(candidates.values()));url=catalog.image(r.get('poster'))
    return ((url,str(r['id'])),'') if url else (None,'Каталог не вернул постер')
def lookup(x):
    m=x.get('library',{}).get('meta',{});a=x.get('anixart') or {}
    if m.get('id') and m.get('source') in ('shikimori','animelib'):
        r=catalog.detail(m['source'],m['id']);url=catalog.image(r.get('poster'))
        return ((url,str(r['id'])),'') if url else (None,'У связанного тайтла нет постера')
    original=str(a.get('original') or '').strip();name=x['name'];queries=list(dict.fromkeys(q for q in (original,name) if q))
    all_rows=[]
    for q in queries:
        all_rows.extend(catalog.shiki(q[:200]));result,reason=match(x,all_rows)
        # Original-title search is enough if it gives one exact match. For local items search title only.
        if result:return result,''
        if reason=='Несколько совпадений':return None,reason
    return match(x,all_rows)
def status(c,uid):
    rows=records(c,uid);enabled,due,error=settings(c,uid);out={};review=[];counts={'total':0,'ready':0,'pending':0,'review':0,'retry':0}
    for x in items(c,uid):
        counts['total']+=1;rec=rows.get(x['id']);valid=rec and rec[0]==identity(x)
        if existing(x):counts['ready']+=1;continue
        if valid and rec[1]=='ready':
            counts['ready']+=1;out[x['id']]={'poster':rec[2],'name':x['name'],'original':(x.get('anixart') or {}).get('original') or '', 'source':x.get('library',{}).get('meta',{}).get('source') or 'manual','source_id':x.get('library',{}).get('meta',{}).get('id') or ''}
        elif valid and rec[1]=='review':
            counts['review']+=1
            if len(review)<100:review.append({'id':x['id'],'name':x['name'],'reason':rec[4]})
        elif valid and rec[1]=='retry':counts['retry']+=1
        else:counts['pending']+=1
    return {'ok':True,'enabled':bool(enabled),'counts':counts,'posters':out,'review_items':review,'error':error,'next':due}
def action(db_open,uid,req):
    if not owner(uid):return 403,{'ok':False,'error':'Постеры доступны владельцу бота'}
    c=db_open()
    try:
        tables(c);op=req.get('action')
        if op=='pause':put_config(c,uid,False)
        elif op=='start':put_config(c,uid,True)
        elif op=='retry':
            c.execute("DELETE FROM f432_posters WHERE uid=? AND status IN ('review','retry')",(uid,));put_config(c,uid,True)
        elif op!='status':return 400,{'ok':False,'error':'Неизвестная операция'}
        c.commit();return 200,status(c,uid)
    finally:c.close()
def tick(db_open,uid,fetch=lookup,now=None):
    now=int(time.time() if now is None else now);c=db_open()
    try:
        tables(c);enabled,due,error=settings(c,uid)
        if not enabled or due>now:return False
        rows=records(c,uid);all_items=items(c,uid);candidate=None
        # Resume a failed request after backoff, then process untouched items.
        for x in all_items:
            rec=rows.get(x['id'])
            if not existing(x) and rec and rec[0]==identity(x) and rec[1]=='retry' and rec[6]<=now:candidate=x;break
        for x in all_items if candidate is None else []:
            rec=rows.get(x['id']);valid=rec and rec[0]==identity(x)
            if not existing(x) and not valid:candidate=x;break
        if candidate is None:
            for x in all_items:
                rec=rows.get(x['id'])
                if not existing(x) and rec and rec[0]==identity(x) and rec[1]=='retry' and rec[6]<=now:candidate=x;break
        if candidate is None:return False
        # Read snapshot, then release database before slow remote I/O.
        ident=identity(candidate);prior=rows.get(candidate['id']);attempts=(prior[5] if prior and prior[0]==ident else 0)+1
    finally:c.close()
    failure=False;wait=0
    try:
        ambiguous=not (candidate.get('anixart') or {}).get('original') and not candidate.get('library',{}).get('meta',{}).get('id') and sum(norm(x['name'])==norm(candidate['name']) for x in all_items)>1
        found,reason=(None,'Повторяющееся название без идентификатора') if ambiguous else fetch(candidate);state='ready' if found else 'review';poster,sid=found or ('','')
    except Exception as exc:
        failure=True;state='retry';poster=sid='';reason=('HTTP '+str(exc.code)) if isinstance(exc,HTTPError) else 'Каталог недоступен / DNS / формат ответа';wait=min(3600,60*2**min(attempts-1,6))
        if isinstance(exc,HTTPError) and exc.code==429:wait=max(wait,300)
        if isinstance(exc,HTTPError) and exc.code==404 and candidate.get('library',{}).get('meta',{}).get('id'):
            state='review';failure=False;reason='Связанный тайтл не найден';wait=0
    c=db_open()
    try:
        c.execute('BEGIN IMMEDIATE');enabled,_,_=settings(c,uid)
        r=c.execute("SELECT payload FROM f42_items WHERE uid=? AND cat='anime' AND id=?",(uid,candidate['id'])).fetchone()
        if r and enabled:
            latest=storage.load(r[0])
            if identity(latest)==ident and not existing(latest) and not latest.get('library',{}).get('deleted'):
                c.execute('INSERT OR REPLACE INTO f432_posters VALUES(?,?,?,?,?,?,?,?,?)',(uid,candidate['id'],ident,state,poster,sid,reason,attempts,now+(86400 if failure and attempts>=3 else wait)))
                put_config(c,uid,True,now+wait if failure else 0,reason if failure else '')
        c.commit();return True
    finally:c.close()
def loop(db_open):
    while True:
        try:
            uid=os.getenv('ANIXART_OWNER_ID') or os.getenv('STEAM_OWNER_ID') or os.getenv('CATALOG_OWNER_ID')
            worked=bool(uid and tick(db_open,uid))
        except Exception as exc:
            LOG.warning('Poster worker: %s',type(exc).__name__);worked=False
        time.sleep(2 if worked else 30)
