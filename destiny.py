"""Destiny 4.4: isolated owner/category profiles; additive migration; CAS writes."""
import json, math, re, time
CATS=('games','anime','series')
ID=re.compile(r'^[A-Za-z0-9_-]{1,100}$')
MODES=('equal','manual','smart','ai','duel','tournament','triple')
def tables(c):
    c.execute('CREATE TABLE IF NOT EXISTS f44_destiny(uid TEXT,cat TEXT,rev INTEGER NOT NULL,payload TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(uid,cat))')

    c.execute('CREATE TABLE IF NOT EXISTS f442_destiny_backups(uid TEXT,cat TEXT,rev INTEGER,payload TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(uid,cat,rev))')

def valid_id(v): return isinstance(v,str) and bool(ID.fullmatch(v)) and v not in ('__proto__','constructor','prototype')
def num(v,lo,hi): return type(v) in (float,int) and math.isfinite(v) and lo<=v<=hi

def clean_settings(s):
    if not isinstance(s,dict):raise ValueError('Некорректные настройки')
    out={}
    for key,options in {'mode':MODES,'mood':('any','story','action','relax','dark','emotion','new'),'session':('any','30','120','240'),'length':('any','short','medium','long'),'goal':('any','completion','story','relax'),'pool':('queue','library')}.items():
        if key in s:
            if s[key] not in options:raise ValueError('Некорректный параметр '+key)
            out[key]=s[key]
    for key,lo,hi in [('strength',0,100),('surprise',0,100),('limit',0,5000)]:
        if key in s:
            if type(s[key]) is not int or not num(s[key],lo,hi):raise ValueError('Некорректное число')
            out[key]=s[key]
    for key in ('learning','genreStrict'):
        if key in s:
            if type(s[key]) is not bool:raise ValueError('Некорректный флаг')
            out[key]=s[key]
    if 'genre' in s:
        if not isinstance(s['genre'],str) or len(s['genre'])>80:raise ValueError('Некорректный жанр')
        out['genre']=s['genre']
    if 'context' in s:
        if not valid_id(s['context']):raise ValueError('Некорректный сеанс')
        out['context']=s['context']
    return out

def clean(doc):
    if not isinstance(doc,dict) or doc.get('version')!=1:raise ValueError('Неизвестная версия модели')
    out={'version':1,'settings':clean_settings(doc.get('settings',{})),'events':[],'excluded':{},'estimates':{},'sessions':{},'presets':[]}
    events=doc.get('events',[])
    if not isinstance(events,list) or len(events)>20000:raise ValueError('Лимит истории: 20000 ответов. Экспортируй модель; история не обрезается автоматически.')
    seen=set()
    for e in events:
        if not isinstance(e,dict) or not valid_id(e.get('id')) or e['id'] in seen or not valid_id(e.get('a')) or not num(e.get('at'),0,4e12):raise ValueError('Некорректное событие')
        seen.add(e['id']);kind=e.get('kind');scope=e.get('scope');b=e.get('b','')
        if kind not in ('pair','feedback') or scope not in ('long','current') or (kind=='pair' and (not valid_id(b) or b==e['a'])) or (kind=='feedback' and b):raise ValueError('Некорректное сравнение')
        if not num(e.get('y'),0,1) or e['y'] not in (0,.5,1):raise ValueError('Некорректный ответ')
        ctx=e.get('context','');reason=e.get('reason','')
        if ctx and not valid_id(ctx) or reason not in ('','accept','later','length','genre','reject'):raise ValueError('Некорректный контекст')
        v=e.get('v',[])
        if not isinstance(v,list) or len(v)!=6 or not all(num(x,-2,2) for x in v):raise ValueError('Некорректные признаки')
        out['events'].append(dict(id=e['id'],a=e['a'],b=b,kind=kind,scope=scope,at=e['at'],y=e['y'],context=ctx,reason=reason,v=v))
    for key,hi in [('excluded',4e12),('estimates',1000000),('sessions',1440)]:
        vals=doc.get(key,{})
        if not isinstance(vals,dict) or len(vals)>5000:raise ValueError('Лимит параметров')
        for k,v in vals.items():
            if not valid_id(k) or not num(v,0,hi):raise ValueError('Некорректное значение')
            out[key][k]=v
    presets=doc.get('presets',[])
    if not isinstance(presets,list) or len(presets)>12:raise ValueError('Максимум 12 пресетов')
    for p in presets:
        if not isinstance(p,dict) or not isinstance(p.get('name'),str) or not 1<=len(p['name'].strip())<=60:raise ValueError('Некорректный пресет')
        out['presets'].append({'name':p['name'].strip(),'settings':clean_settings(p.get('settings',{}))})
    return out

def action(db_open,uid,req):
    cat=req.get('cat');op=req.get('action')
    if cat not in CATS or op not in ('get','put','backups','restore'):return 400,{'ok':False,'error':'Некорректный запрос Destiny'}
    c=db_open()
    try:
        tables(c);c.commit();c.execute('BEGIN IMMEDIATE' if op in ('put','restore') else 'BEGIN')
        row=c.execute('SELECT rev,payload FROM f44_destiny WHERE uid=? AND cat=?',(uid,cat)).fetchone();rev=row[0] if row else 0
        if op=='get':c.commit();return 200,{'ok':True,'rev':rev,'profile':json.loads(row[1]) if row else None}
        if op=='backups':
            rows=c.execute('SELECT rev,updated FROM f442_destiny_backups WHERE uid=? AND cat=? ORDER BY rev DESC LIMIT 10',(uid,cat)).fetchall();c.commit();return 200,{'ok':True,'backups':[{'rev':r[0],'updated':r[1]} for r in rows]}
        if type(req.get('rev')) is not int or req['rev']!=rev:
            c.rollback();return 409,{'ok':False,'error':'Destiny: профиль изменён на другом устройстве. Загрузи свежую версию.'}
        if op=='restore':
            chosen=c.execute('SELECT payload FROM f442_destiny_backups WHERE uid=? AND cat=? AND rev=?',(uid,cat,req.get('backup_rev'))).fetchone()
            if not chosen:raise ValueError('Копия не найдена')
            doc=clean(json.loads(chosen[0]))
        else:doc=clean(req.get('profile'))
        raw=json.dumps(doc,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        if len(raw.encode())>9_000_000:raise ValueError('Профиль слишком большой')
        if row and raw==row[1]:c.commit();return 200,{'ok':True,'rev':rev,'profile':doc}
        if row:
            c.execute('INSERT OR IGNORE INTO f442_destiny_backups VALUES(?,?,?,?,?)',(uid,cat,rev,row[1],int(time.time())))
            c.execute('DELETE FROM f442_destiny_backups WHERE uid=? AND cat=? AND rev NOT IN (SELECT rev FROM f442_destiny_backups WHERE uid=? AND cat=? ORDER BY rev DESC LIMIT 10)',(uid,cat,uid,cat))
        c.execute('INSERT INTO f44_destiny VALUES(?,?,?,?,?) ON CONFLICT(uid,cat) DO UPDATE SET rev=excluded.rev,payload=excluded.payload,updated=excluded.updated',(uid,cat,rev+1,raw,int(time.time())))
        c.commit();return 200,{'ok':True,'rev':rev+1,'profile':doc}
    except (ValueError,TypeError,OverflowError) as e:c.rollback();return 400,{'ok':False,'error':str(e)}
    finally:c.close()
