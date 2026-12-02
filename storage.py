"""Foundation storage. Legacy v4 rows remain untouched; new tables are versioned.
All writes use SQLite transactions; media is content-addressed, owner-scoped.
"""
import base64, binascii, hashlib, hmac, json, os, re, sqlite3, time
from pathlib import Path
from urllib.parse import urlsplit
from threading import Lock
import stability
import advancement

CATS=('games','anime','series')
SCHEMA=42
STATE_LIMIT=12_000_000
MEDIA_LIMIT=128*1024*1024
GLOBAL_MEDIA_LIMIT=512*1024*1024
IMG_LIMIT=300_000
REF=re.compile(r'^/media/([a-f0-9]{64})$')
ID=re.compile(r'^[A-Za-z0-9_-]{1,100}$')
DATA_RE=re.compile(r'^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$')
STEAM_FIELDS=('hours','total','earned','achievements','steamAt','steamVerified')
INIT_LOCK=Lock()

class Invalid(ValueError): pass
class Quota(Invalid): pass

def dump(v): return json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def load(v): return json.loads(v)
def nowms(): return int(time.time()*1000)

def connect(path):
    c=sqlite3.connect(path,timeout=20)
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('PRAGMA busy_timeout=20000')
    return c

def initialize(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with INIT_LOCK:
        c=connect(path)
        try:
            # Keep a complete, consistent original file before any schema change.
            legacy=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='states'").fetchone()
            migrated=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='f42_users'").fetchone()
            if legacy and not migrated:
                backup_database(path,path.parent/'fortune-before-4.2.sqlite3')
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='r45_profile'").fetchone() and not c.execute("SELECT 1 FROM sqlite_master WHERE name='r456_studio'").fetchone():
                backup=path.parent/'fortune-before-4.5.6.sqlite3'
                if not backup.exists():backup_database(path,backup)
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript('''
            CREATE TABLE IF NOT EXISTS states(uid TEXT PRIMARY KEY, rev INTEGER NOT NULL, state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS backups(uid TEXT, rev INTEGER, state TEXT, PRIMARY KEY(uid,rev));
            CREATE TABLE IF NOT EXISTS f42_users(uid TEXT PRIMARY KEY, rev INTEGER NOT NULL, tab TEXT NOT NULL, created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS f42_categories(uid TEXT, cat TEXT, settings TEXT NOT NULL, history TEXT NOT NULL, PRIMARY KEY(uid,cat));
            CREATE TABLE IF NOT EXISTS f42_items(uid TEXT, cat TEXT, id TEXT, pos INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(uid,cat,id));
            CREATE TABLE IF NOT EXISTS f42_ratings(uid TEXT, id TEXT, cat TEXT, item_id TEXT, pos INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS f42_media(token TEXT PRIMARY KEY, uid TEXT NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL, created INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS f42_media_uid ON f42_media(uid);
            CREATE TABLE IF NOT EXISTS f42_revisions(uid TEXT, rev INTEGER, state TEXT NOT NULL, created INTEGER NOT NULL, PRIMARY KEY(uid,rev));
            CREATE TABLE IF NOT EXISTS f42_steam(account TEXT, app TEXT, payload TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(account,app));
            CREATE TABLE IF NOT EXISTS f42_links(account TEXT, item_id TEXT, title TEXT NOT NULL, app TEXT NOT NULL, PRIMARY KEY(account,item_id));
            CREATE TABLE IF NOT EXISTS f42_activity(seq INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL, at INTEGER NOT NULL, kind TEXT NOT NULL, cat TEXT, item_id TEXT, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS f42_activity_uid ON f42_activity(uid,seq DESC);
            ''')
            stability.tables(c)
            advancement.tables(c)
            c.commit()
        finally:c.close()

def backup_database(path,dest):
    path=Path(path);dest=Path(dest)
    tmp=dest.with_name(dest.name+'.tmp')
    if tmp.exists():tmp.unlink()
    src=connect(path);out=sqlite3.connect(tmp)
    try:
        src.backup(out)
        if out.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise RuntimeError('backup check failed')
    finally:out.close();src.close()
    os.chmod(tmp,0o600);os.replace(tmp,dest)

def daily_backup(path):
    path=Path(path);stamp=time.strftime('%Y-%m-%d',time.gmtime());dest=path.parent/f'fortune-daily-{stamp}.sqlite3'
    if not dest.exists():backup_database(path,dest)
    for p in sorted(path.parent.glob('fortune-daily-????-??-??.sqlite3'),reverse=True)[3:]:p.unlink()

def media_put(c,uid,value,secret):
    if not isinstance(value,str):raise Invalid('Некорректное изображение')
    if not value:return ''
    ref=REF.fullmatch(value)
    if ref:
        if not c.execute('SELECT 1 FROM f42_media WHERE token=? AND uid=?',(ref[1],uid)).fetchone():raise Invalid('Изображение отсутствует или принадлежит другой коллекции')
        return value
    m=DATA_RE.fullmatch(value)
    if not m or len(value)>IMG_LIMIT*2:raise Invalid('Поддерживаются только JPEG, PNG и WebP')
    try:data=base64.b64decode(m[2],validate=True)
    except (ValueError,binascii.Error):raise Invalid('Повреждённое изображение') from None
    if not data or len(data)>IMG_LIMIT:raise Quota('Изображение превышает 300 КБ после сжатия')
    typ=m[1]
    valid=(typ=='jpeg' and data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9')) or (typ=='png' and data.startswith(b'\x89PNG\r\n\x1a\n')) or (typ=='webp' and len(data)>=12 and data[:4]==b'RIFF' and data[8:12]==b'WEBP')
    if not valid:raise Invalid('Формат изображения не соответствует содержимому')
    token=hmac.new(secret.encode(),b'f42-media\0'+uid.encode()+b'\0'+typ.encode()+b'\0'+hashlib.sha256(data).digest(),hashlib.sha256).hexdigest()
    if not c.execute('SELECT 1 FROM f42_media WHERE token=?',(token,)).fetchone():
        total=c.execute('SELECT COALESCE(SUM(length(data)),0) FROM f42_media WHERE uid=?',(uid,)).fetchone()[0]
        if c.execute('SELECT COALESCE(SUM(length(data)),0) FROM f42_media').fetchone()[0]+len(data)>GLOBAL_MEDIA_LIMIT:raise Quota('Достигнут общий лимит изображений сервера 512 МиБ')
        if total+len(data)>MEDIA_LIMIT:raise Quota('Достигнут лимит изображений 128 МиБ. Скачай резервную копию и обратись к администратору.')
        c.execute('INSERT INTO f42_media VALUES(?,?,?,?,?)',(token,uid,'image/'+typ,data,nowms()))
    return '/media/'+token

def event(c,uid,kind,cat=None,item=None,payload=None):
    c.execute('INSERT INTO f42_activity(uid,at,kind,cat,item_id,payload) VALUES(?,?,?,?,?,?)',(uid,nowms(),kind,cat,item,dump(payload or {})))

def normalize(c,uid,state,secret):
    # Strictly reject instead of dropping user data. Preserve optional metadata for future versions.
    if not isinstance(state,dict) or state.get('version') not in (1,2,3,4,42) or not isinstance(state.get('categories'),dict) or not isinstance(state.get('ratings'),list):raise Invalid('Некорректная или неподдерживаемая версия коллекции')
    if len(dump(state).encode())>STATE_LIMIT:raise Quota('Коллекция превышает 12 МБ метаданных')
    result=load(dump(state));result['version']=4
    if len(result['ratings'])>1000:raise Quota('Максимум 1000 карточек рейтинга')
    for cat in CATS:
        a=result['categories'].get(cat)
        if not isinstance(a,dict) or not isinstance(a.get('items'),list) or not isinstance(a.get('history'),list):raise Invalid('Некорректный список '+cat)
        if len(a['items'])>(5000 if cat=='anime' else 1000) or len(a['history'])>200:raise Quota('Слишком много элементов в '+cat)
        if not isinstance(a.get('settings',{}),dict) or any(not isinstance(h,dict) for h in a['history']):raise Invalid('Некорректные настройки или история')
        seen=set()
        for item in a['items']:
            if not isinstance(item,dict) or not isinstance(item.get('id'),str) or not ID.fullmatch(item['id']) or item['id'] in seen or not isinstance(item.get('name'),str) or not item['name'].strip() or len(item['name'])>150:raise Invalid('Некорректная карточка или повторяющийся ID')
            seen.add(item['id'])
            lib=item.get('library')
            if lib is not None:
                if not isinstance(lib,dict) or not isinstance(lib.get('meta',{}),dict) or len(dump(lib).encode())>60000:raise Invalid('Некорректные метаданные библиотеки')
                for flag in ('wheel','favorite','archived','deleted'):
                    if flag in lib and type(lib[flag]) is not bool:raise Invalid('Некорректный статус библиотеки')
                if lib.get('deleted'):
                    lib['archived']=True;lib['wheel']=False
            ax=item.get('anixart')
            if ax is not None:
                if cat!='anime' or not isinstance(ax,dict) or not re.fullmatch(r'[a-f0-9]{64}',str(ax.get('key',''))) or ax.get('status') not in ('planned','watching','completed','paused','dropped','none'):raise Invalid('Некорректная запись Anixart')
                if any(not isinstance(ax.get(k,''),str) or len(ax.get(k,''))>n for k,n in [('original',500),('aliases',10000),('external_id',30)]):raise Invalid('Некорректные поля Anixart')
                if ax.get('external_id') and not ax['external_id'].isdigit():raise Invalid('Некорректный ID Anixart')
                if ax.get('rating') is not None and (type(ax['rating']) is not int or not 1<=ax['rating']<=5):raise Invalid('Некорректная оценка Anixart')
                if any(k in ax and type(ax[k]) is not bool for k in ('favorite','missing')):raise Invalid('Некорректный статус Anixart')
                prior=ax.get('prior_keys',[])
                if not isinstance(prior,list) or len(prior)>20 or any(not isinstance(k,str) or not re.fullmatch(r'[a-f0-9]{64}',k) for k in prior):raise Invalid('Некорректная история идентификаторов Anixart')
            if item.get('game') is not None and not isinstance(item['game'],dict):raise Invalid('Некорректный игровой прогресс')
            if item.get('watch') is not None:
                w=item['watch']
                if not isinstance(w,dict) or not isinstance(w.get('seasons',[]),list) or not isinstance(w.get('moments',[]),list) or any(not isinstance(z,dict) for z in w.get('seasons',[])+w.get('moments',[])):raise Invalid('Некорректный прогресс просмотра')
    seen=set()
    for r in result['ratings']:
        if not isinstance(r,dict) or not isinstance(r.get('id'),str) or not ID.fullmatch(r['id']) or r['id'] in seen or not isinstance(r.get('name'),str) or not r['name'].strip() or len(r['name'])>150 or type(r.get('tier')) is not int or not 0<=r['tier']<=5:raise Invalid('Некорректная карточка рейтинга')
        seen.add(r['id']);cat=r.get('category','series');r['category']=cat if cat in CATS else 'series'
        poster=r.get('poster','')
        # External catalogue posters are references only: never fetched by the server.
        if isinstance(poster,str) and poster.startswith('https://'):
            try:
                url=urlsplit(poster)
                if len(poster)>1000 or not url.hostname or url.username is not None or url.password is not None or any(ord(ch)<=32 or ord(ch)==127 for ch in poster) or '\\' in poster:raise ValueError()
            except ValueError:raise Invalid('Некорректная HTTPS-ссылка на постер') from None
            r['poster']=poster
        else:r['poster']=media_put(c,uid,poster,secret)
        items=result['categories'][r['category']]['items'];valid={x['id'] for x in items}
        # Never merge independent cards or ambiguous names. Preserve a valid explicit link.
        if r.get('itemId') and r.get('itemId') not in valid:
            r['itemId']=''
        elif r.get('itemId') not in valid:
            matches=[x['id'] for x in items if x['name'].strip().casefold()==r['name'].strip().casefold()]
            r['itemId']=matches[0] if len(matches)==1 else ''
    return result

def attach_ratings(state):
    """Link unambiguous old ratings without claiming they were completed or queueing them."""
    def norm(x):return ' '.join(x.strip().casefold().split())
    for r in state['ratings']:
        cat=r.get('category','series');items=state['categories'][cat]['items']
        if r.get('itemId') and any(x['id']==r['itemId'] for x in items):continue
        matches=[x for x in items if norm(x['name'])==norm(r['name'])]
        if len(matches)==1:r['itemId']=matches[0]['id'];continue
        if matches or len(items)>=1000 or sum(y.get('category','series')==cat and norm(y['name'])==norm(r['name']) for y in state['ratings'])!=1:continue
        ident='rating-'+r['id'][:85];n=2
        while any(x['id']==ident for x in items):ident='rating-'+r['id'][:80]+'-'+str(n);n+=1
        items.append({'id':ident,'name':r['name'],'status':'queue','library':{'wheel':False,'favorite':False,'archived':False,'meta':{'source':'manual','name':r['name'],'id':''}}});r['itemId']=ident
    return state

def migrate43(c,uid):
    # Additive and idempotent. Caller holds write transaction; original revision retained.
    rev,old=read_state(c,uid)
    if old is None:return False
    state=attach_ratings(load(dump(old)))
    if state==old:return False
    c.execute('INSERT OR REPLACE INTO f42_revisions VALUES(?,?,?,?)',(uid,rev,dump(old),nowms()))
    write_state(c,uid,rev+1,state);event(c,uid,'migration',payload={'from':'4.2.4','to':'4.3','revision':rev});return True

def duplicate_catalog_keys(state):
    if not state:return set()
    seen=set();dupes=set()
    for cat in CATS:
        for item in state['categories'][cat]['items']:
            m=(item.get('library') or {}).get('meta') or {};source=m.get('source');ident=m.get('id');keys=[]
            if isinstance(source,str) and source!='manual' and isinstance(ident,str) and ident:keys.append((cat,source,ident))
            app=(item.get('game') or {}).get('appId') if cat=='games' else None
            if app and isinstance(app,(str,int)):keys.append((cat,'steam',str(app)))
            ax=item.get('anixart') or {}
            if cat=='anime' and ax.get('external_id'):keys.append((cat,'anixart',ax['external_id']))
            for k in set(keys):
                if k in seen:dupes.add(k)
                seen.add(k)
    return dupes

def read_state(c,uid):
    row=c.execute('SELECT rev,tab FROM f42_users WHERE uid=?',(uid,)).fetchone()
    if not row:return None,None
    result={'version':4,'tab':row[1],'categories':{},'ratings':[]}
    for cat in CATS:
        rr=c.execute('SELECT settings,history FROM f42_categories WHERE uid=? AND cat=?',(uid,cat)).fetchone()
        if rr is None:raise RuntimeError('missing category')
        result['categories'][cat]={'settings':load(rr[0]),'history':load(rr[1]),'items':[load(r[0]) for r in c.execute('SELECT payload FROM f42_items WHERE uid=? AND cat=? ORDER BY pos',(uid,cat))]}
    result['ratings']=[load(r[0]) for r in c.execute('SELECT payload FROM f42_ratings WHERE uid=? ORDER BY pos',(uid,))]
    return row[0],result

def write_state(c,uid,rev,state,source="manual",historical=False):
    c.execute('INSERT INTO f42_users VALUES(?,?,?,?) ON CONFLICT(uid) DO UPDATE SET rev=excluded.rev,tab=excluded.tab',(uid,rev,state.get('tab','games'),nowms()))
    for cat in CATS:
        a=state['categories'][cat]
        c.execute('INSERT INTO f42_categories VALUES(?,?,?,?) ON CONFLICT(uid,cat) DO UPDATE SET settings=excluded.settings,history=excluded.history WHERE settings<>excluded.settings OR history<>excluded.history',(uid,cat,dump(a.get('settings') or {}),dump(a['history'])))
        ids={x['id'] for x in a['items']};previous={r[0] for r in c.execute('SELECT id FROM f42_items WHERE uid=? AND cat=?',(uid,cat))}
        c.executemany('DELETE FROM f42_items WHERE uid=? AND cat=? AND id=?',[(uid,cat,x) for x in previous-ids])
        c.executemany('INSERT INTO f42_items VALUES(?,?,?,?,?) ON CONFLICT(uid,cat,id) DO UPDATE SET pos=excluded.pos,payload=excluded.payload WHERE pos<>excluded.pos OR payload<>excluded.payload',[(uid,cat,x['id'],i,dump(x)) for i,x in enumerate(a['items'])])
    ids={r['id'] for r in state['ratings']};previous={r[0] for r in c.execute('SELECT id FROM f42_ratings WHERE uid=?',(uid,))}
    c.executemany('DELETE FROM f42_ratings WHERE uid=? AND id=?',[(uid,x) for x in previous-ids])
    c.executemany('INSERT INTO f42_ratings VALUES(?,?,?,?,?,?) ON CONFLICT(uid,id) DO UPDATE SET cat=excluded.cat,item_id=excluded.item_id,pos=excluded.pos,payload=excluded.payload WHERE cat<>excluded.cat OR item_id<>excluded.item_id OR pos<>excluded.pos OR payload<>excluded.payload',[(uid,r['id'],r['category'],r.get('itemId',''),i,dump(r)) for i,r in enumerate(state['ratings'])])
    stability.observe_state(c,uid,state,source,historical)
    advancement.observe_state(c,uid,state,source,historical)

def migrate(c,uid,secret):
    # Caller holds BEGIN IMMEDIATE. No destructive changes to original rows.
    rev,s=read_state(c,uid)
    if s is not None:return rev,s
    row=c.execute('SELECT rev,state FROM states WHERE uid=?',(uid,)).fetchone()
    if not row:return 0,None
    s=normalize(c,uid,load(row[1]),secret)
    write_state(c,uid,row[0],s,historical=True)
    event(c,uid,'migration',payload={'from':'4.1.2','revision':row[0]})
    return row[0],s

def account_for(uid):
    sid=os.getenv('STEAM_ID64','').strip();owner=os.getenv('STEAM_OWNER_ID','').strip()
    return uid+':'+sid if owner==uid and re.fullmatch(r'\d{17}',sid) else None

def library_owned(c,account):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='f421_library'").fetchone():return {}
    return {app:{'name':name} for app,name in c.execute('SELECT app,name FROM f421_library WHERE account=? AND visible=1',(account,))}

def app_for(c,account,item,owned=None):
    g=item.get('game') or {};app=str(g.get('appId') or '')
    if re.fullmatch(r'\d{1,10}',app):return app
    row=c.execute('SELECT app,title FROM f42_links WHERE account=? AND item_id=?',(account,item['id'])).fetchone()
    if row and row[1]==item['name']:return row[0]
    # The independent library can resolve a new queue item before the daily monitor runs.
    if owned is None:owned=library_owned(c,account)
    if not owned:return ''
    from steam_monitor import choose
    candidate=choose(item,owned)
    return candidate if candidate in owned else ''

def steam_snapshot(c,account,app):
    row=c.execute('SELECT payload,updated FROM f42_steam WHERE account=? AND app=?',(account,app)).fetchone()
    if row:return load(row[0]),row[1]
    # Existing verified monitor snapshots survive the upgrade; no invented date.
    exists=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='monitor_apps'").fetchone()
    if exists:
        row=c.execute('SELECT snapshot FROM monitor_apps WHERE account=? AND app=?',(account,app)).fetchone()
        if row:return load(row[0]),0
    return {},0

def record_steam(c,account,app,result,stamp):
    old,updated=steam_snapshot(c,account,app)
    merged=dict(old)
    # Library and monitor may observe different fields concurrently. Compare timestamps per field.
    if type(result.get('hours')) in (int,float) and 0<=result['hours']<=100000 and stamp>=old.get('hoursAt',updated if 'hours' in old else 0):
        merged['hours']=result['hours'];merged['hoursAt']=stamp
    if stability.valid_steam(result) and (result['total']>0 or not old.get('total')) and stamp>=old.get('achAt',updated if 'total' in old else 0):
        for k in ('total','earned','achievements'):merged[k]=result[k]
        for k in ('source','schema_total','schema_keys'):
            if k in result:merged[k]=result[k]
            else:merged.pop(k,None)
        merged['achAt']=stamp
    if merged!=old:
        stability.observe_steam(c,account,app,merged,old,observed=stamp//1000)
        advancement.observe_steam(c,account,app,merged)
        c.execute('INSERT OR REPLACE INTO f42_steam VALUES(?,?,?,?)',(account,app,dump(merged),max(updated,stamp)))
        fields=('hours','earned','total');before={k:old.get(k) for k in fields};after={k:merged.get(k) for k in fields}
        if before!=after:event(c,account.split(':',1)[0],'steam_observation','games',None,{'appid':app,'before':before,'after':after,'baseline':not bool(old)})

def steam_perfect(snap):
    total=snap.get('total');earned=snap.get('earned');ach=snap.get('achievements')
    return (snap.get('schema_total') in (None,total) and type(total) is int and total>0 and type(earned) is int and earned==total
            and isinstance(ach,list) and len(ach)==total
            and all(isinstance(a,dict) and a.get('done') is True and isinstance(a.get('key'),str) and a['key'] for a in ach)
            and len({a['key'] for a in ach})==total)

def schema_conflict(c,account,app,snap):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='f421_library'").fetchone():return False
    row=c.execute('SELECT status,schema_total FROM f421_library WHERE account=? AND app=?',(account,app)).fetchone()
    return bool(row and row[0]=='schema_only' and row[1] and row[1]!=snap.get('total'))

def project(c,uid,state):
    if state is None:return None
    s=load(dump(state));account=account_for(uid);owned=library_owned(c,account) if account else {}
    for item in s['categories']['games']['items']:
        g=item.get('game') or {};item['game']=g;g['steamVerified']=False;g['steamPerfect']=False
        if not account:continue
        app=app_for(c,account,item,owned)
        if not app:continue
        if not g.get('appId'):g['appId']=app;g['autoApp']=True
        snap,stamp=steam_snapshot(c,account,app)
        if 'hours' in snap:g['hours']=snap['hours']
        if isinstance(snap.get('achievements'),list) and 'total' in snap:
            g.update(total=snap['total'],earned=snap['earned'],achievements=snap['achievements'],steamVerified=True,steamPerfect=steam_perfect(snap) and not schema_conflict(c,account,app,snap),steamAt=snap.get('achAt') or stamp or g.get('steamAt') or 0)
    return s

def user_fields(c,uid,incoming,old):
    account=account_for(uid);prev={x['id']:x for x in (old or {'categories':{'games':{'items':[]}}})['categories']['games']['items']}
    for x in incoming['categories']['games']['items']:
        g=x.get('game') or {};x['game']=g;prior=prev.get(x['id'],{}).get('game') or {};app=str(g.get('appId') or '')
        # autoApp is an overlay hint, not a user-selected permanent link.
        if g.pop('autoApp',False) and account and app==app_for(c,account,{'id':x['id'],'name':x['name'],'game':{}}):g['appId']=''
        g.pop('steamVerified',None);g.pop('steamPerfect',None)
        snap,_=steam_snapshot(c,account,app) if account and app else ({},0)
        if snap:
            # Steam-owned fields never flow back from stale clients. Manual notes/DLC/status remain editable.
            same=str(prior.get('appId') or '') in ('',app)
            for k in STEAM_FIELDS:
                if k=='hours' and 'hours' not in snap:continue
                if k!='hours' and 'achievements' not in snap:continue
                if same and k in prior:g[k]=prior[k]
                else:g.pop(k,None)
        elif g.get('steamAt') and app!=str(prior.get('appId') or ''):
            g['steamAt']=0;g['achievements']=[]
    return incoming

def journal(c,uid,before,after):
    for cat in CATS:
        a={x['id']:x for x in before['categories'][cat]['items']} if before else {}
        b={x['id']:x for x in after['categories'][cat]['items']}
        for ident,x in b.items():
            p=a.get(ident)
            if p is None:event(c,uid,'added',cat,ident,{'name':x['name']});continue
            if p.get('status')!=x.get('status'):event(c,uid,'status',cat,ident,{'name':x['name'],'from':p.get('status'),'to':x.get('status')})
            if bool((p.get('library') or {}).get('deleted'))!=bool((x.get('library') or {}).get('deleted')):event(c,uid,'trashed' if x['library'].get('deleted') else 'restored',cat,ident,{'name':x['name']})
            if p.get('name')!=x.get('name'):event(c,uid,'renamed',cat,ident,{'from':p.get('name'),'to':x.get('name')})
            if cat!='games' and p.get('watch')!=x.get('watch'):
                def counts(t):return {str(z.get('id')):{'seen':z.get('seen',0),'total':z.get('total',0),'name':z.get('name','')} for z in (t.get('watch') or {}).get('seasons',[]) if isinstance(z,dict)}
                event(c,uid,'watch_progress',cat,ident,{'name':x['name'],'before':counts(p),'after':counts(x)})
            if cat=='games' and p.get('game')!=x.get('game'):
                fields=('hours','story','earned','total','dlc','appId')
                oldg={k:(p.get('game') or {}).get(k) for k in fields};newg={k:(x.get('game') or {}).get(k) for k in fields}
                if oldg!=newg:event(c,uid,'game_progress',cat,ident,{'name':x['name'],'before':oldg,'after':newg})
        for ident,x in a.items():
            if ident not in b:event(c,uid,'removed',cat,ident,{'name':x['name']})
    ar={x['id']:x for x in before['ratings']} if before else {}
    br={x['id']:x for x in after['ratings']}
    for ident,x in br.items():
        p=ar.get(ident)
        if not p or p.get('tier')!=x.get('tier'):event(c,uid,'rating',x['category'],x.get('itemId'),{'name':x['name'],'tier':x['tier'],'previous':p.get('tier') if p else None})
    for ident,x in ar.items():
        if ident not in br:event(c,uid,'rating_removed',x['category'],x.get('itemId'),{'name':x['name']})

def inline_media(c,uid,state):
    s=load(dump(state))
    for r in s['ratings']:
        m=REF.fullmatch(r.get('poster',''))
        if m:
            row=c.execute('SELECT mime,data FROM f42_media WHERE token=? AND uid=?',(m[1],uid)).fetchone()
            if not row:raise RuntimeError('missing backup media')
            r['poster']='data:'+row[0]+';base64,'+base64.b64encode(row[1]).decode()
    return s

def sync(c,uid,req,secret):
    action=req.get('action')
    if req.get('protocol') not in (42,43,431,433,434,440,442,450):return 409,{'ok':False,'error':'Обнови Mini App: старая версия не может безопасно записывать данные 4.2'}
    existing=c.execute('SELECT 1 FROM f42_users WHERE uid=?',(uid,)).fetchone()
    c.execute('BEGIN' if existing and action in ('get','activity','backup') else 'BEGIN IMMEDIATE')
    try:
        rev,old=migrate(c,uid,secret)
        if action=='get':result={'ok':True,'rev':rev,'state':project(c,uid,old)}
        elif action=='backup':
            row=c.execute('SELECT rev,state FROM f42_revisions WHERE uid=? ORDER BY rev DESC LIMIT 1',(uid,)).fetchone()
            if not row:row=c.execute('SELECT rev,state FROM backups WHERE uid=? ORDER BY rev DESC LIMIT 1',(uid,)).fetchone()
            result={'ok':True,'rev':row[0] if row else 0,'state':load(row[1]) if row else None}
        elif action=='activity':
            rows=c.execute('SELECT seq,at,kind,cat,item_id,payload FROM f42_activity WHERE uid=? ORDER BY seq DESC LIMIT 100',(uid,)).fetchall()
            result={'ok':True,'events':[{'seq':r[0],'at':r[1],'kind':r[2],'cat':r[3],'id':r[4],**load(r[5])} for r in rows]}
        elif action=='media':result={'ok':True,'poster':media_put(c,uid,req.get('poster'),secret)}
        elif action=='put':
            if advancement.activated(c,uid) and req.get('protocol')!=450:
                c.commit();return 409,{'ok':False,'error':'Обнови Mini App до 4.5'}
            if type(req.get('rev')) is not int or req['rev']!=rev:
                c.commit();return 409,{'ok':False,'error':'Конфликт версий: другая копия уже записана'}
            # Validate entire write before replacing anything.
            s=normalize(c,uid,req.get('state'),secret);s=user_fields(c,uid,s,old)
            stability.validate_progress(s,old)
            if req.get('protocol') in (43,431,433,434,440,442,450):
                if duplicate_catalog_keys(s)-duplicate_catalog_keys(old):raise Invalid('Один источник уже связан с другой карточкой')
                s=attach_ratings(s)
            if old is not None and s==old:result={'ok':True,'rev':rev,'state':project(c,uid,old)}
            else:
                if old is not None:
                    c.execute('INSERT OR REPLACE INTO f42_revisions VALUES(?,?,?,?)',(uid,rev,dump(old),nowms()))
                    c.execute('DELETE FROM f42_revisions WHERE uid=? AND rev NOT IN (SELECT rev FROM f42_revisions WHERE uid=? ORDER BY rev DESC LIMIT 10)',(uid,uid))
                journal(c,uid,old,s);write_state(c,uid,rev+1,s,source="restore" if req.get("historical") is True else "manual",historical=req.get("historical") is True);result={'ok':True,'rev':rev+1,'state':project(c,uid,s)}
        else:raise Invalid('Неизвестная операция')
        c.commit();return 200,result
    except (Invalid,ValueError,TypeError) as e:
        c.rollback();return (413 if isinstance(e,Quota) else 400),{'ok':False,'error':str(e) if isinstance(e,Invalid) else 'Некорректный формат данных'}
    except BaseException:c.rollback();raise
