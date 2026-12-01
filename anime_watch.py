"""Anixart import and read-only, opt-in public profile adapter (4.3.1).
No passwords, no tokens, no remote writes. All imports are atomic.
"""
import csv, io, re, hashlib, collections, copy, time, os, json, logging
from threading import Lock
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import storage

LOG=logging.getLogger('anime-watch')
LOCK=Lock()
STATUSES={'В планах':'planned','Смотрю':'watching','Просмотрено':'completed','Отложено':'paused','Брошено':'dropped','Не указано':'none','Не указан':'none','Не выбрано':'none','Не в списках':'none','Не в списке':'none'}
MODES=('manual','new','all')
HEADER=['#','Русское название','Оригинальное название','Альтернативные названия','Добавлено в избранное','Статус просмотра','Моя оценка']
API_BASE='https://api-s.anixsekai.com'
INTERVAL=21600
LIMIT=5000

def norm(s):return ' '.join(s.casefold().split())
def key(ru,original):return hashlib.sha256((norm(ru)+'\0'+norm(original)).encode()).hexdigest()
def parse_csv(text):
    if not isinstance(text,str) or len(text.encode())>4_000_000:raise storage.Invalid('CSV больше 4 МБ или некорректен')
    text=text.lstrip('\ufeff').replace('\r\n','\n').replace('\r','\n')
    parts=re.split(r'(?m)^(?=\d+,)',text)
    if list(csv.reader(io.StringIO(parts[0])))!=[HEADER]:raise storage.Invalid('Нужен CSV Anixart со всеми дополнительными полями')
    if not 1<=len(parts)-1<=LIMIT:raise storage.Invalid('CSV пуст или превышает лимит 5000 записей')
    out=[];repairs=0;ids=set();pairs=set()
    for chunk in parts[1:]:
        try:
            rows=list(csv.reader(io.StringIO(chunk),strict=True))
            if len(rows)!=1 or len(rows[0])!=7:raise ValueError()
            row=rows[0]
        except (csv.Error,ValueError):
            # Exporter occasionally leaves literal double quotes inside quoted title fields.
            # Delimit by the three known terminal enum columns, never split titles on commas.
            m=re.fullmatch(r'(\d+),"(.*?)","(.*?)",(.*),(Добавлено|Не добавлено),([^,\n]+),([^,\n]+)\s*',chunk,re.S)
            if not m:raise storage.Invalid('Не удалось восстановить строку CSV '+chunk.split(',',1)[0])
            row=list(m.groups());row[3]=row[3][1:-1] if row[3].startswith('"') and row[3].endswith('"') else row[3];repairs+=1
        no,ru,orig,alt,fav,status,rating=row
        ru=ru.strip();orig=orig.strip();alt=alt.strip()
        if not no.isdigit() or no in ids or not ru or len(ru)>150 or len(orig)>500 or len(alt)>10000 or fav not in ('Добавлено','Не добавлено') or status not in STATUSES:raise storage.Invalid('Некорректная запись CSV '+no[:20])
        ids.add(no);k=key(ru,orig)
        if k in pairs:raise storage.Invalid('В CSV повторяется точная пара названий. Проверь экспорт.')
        pairs.add(k)
        if rating=='Не оценено':rating=None
        elif re.fullmatch(r'[1-5] из 5',rating):rating=int(rating[0])
        else:raise storage.Invalid('Неизвестная шкала оценки CSV в строке '+no)
        out.append(dict(key=k,name=ru,original=orig,aliases=alt if alt!='Не указаны' else '',status=STATUSES[status],rating=rating,favorite=fav=='Добавлено',external_id=''))
    return out,repairs

def tables(c):
    c.execute('CREATE TABLE IF NOT EXISTS f431_anime_config(uid TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS f431_anime_runs(seq INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL, at INTEGER NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS f431_anime_runs_uid ON f431_anime_runs(uid,at)')

def config(c,uid):
    row=c.execute('SELECT payload FROM f431_anime_config WHERE uid=?',(uid,)).fetchone()
    return storage.load(row[0]) if row else {'profile':'','mode':'manual','enabled':False}
def setconfig(c,uid,cfg):c.execute('INSERT OR REPLACE INTO f431_anime_config VALUES(?,?)',(uid,storage.dump(cfg)))
def run(c,uid,kind,result):
    c.execute('INSERT INTO f431_anime_runs(uid,at,kind,payload) VALUES(?,?,?,?)',(uid,int(time.time()),kind,storage.dump(result)))
    c.execute('DELETE FROM f431_anime_runs WHERE uid=? AND seq NOT IN (SELECT seq FROM f431_anime_runs WHERE uid=? ORDER BY seq DESC LIMIT 300)',(uid,uid))

def stats(rows):return {'total':len(rows),'statuses':dict(collections.Counter(r['status'] for r in rows)),'rated':sum(r.get('rating') is not None for r in rows),'favorites':sum(r.get('favorite') is True for r in rows)}
def anix(x):return x.get('anixart') or {}
def library(x):
    l=x.setdefault('library',{'wheel':False,'favorite':False,'archived':False});l.setdefault('meta',{'source':'manual','name':x['name']});return l
def status_to_local(s):return {'completed':'done','watching':'current'}.get(s,'queue')

def merge(state,rows,mode,baseline=False,source='csv'):
    """Never merge by alternate title, and only match a local title when unique on both sides.
    Existing manual progress, ratings, archive, and catalog source IDs are preserved.
    """
    items=state['categories']['anime']['items']; counts=collections.Counter(norm(r['name']) for r in rows);pair_counts=collections.Counter(r['key'] for r in rows)
    bykey={};byid={};byname=collections.defaultdict(list)
    for x in items:
        a=anix(x)
        for k in set([a.get('key',''),*(a.get('prior_keys') or [])]):
            if k:bykey.setdefault(k,[]).append(x)
        if a.get('external_id'):byid.setdefault(a['external_id'],[]).append(x)
        byname[norm(x['name'])].append(x)
    res={'added':0,'updated':0,'completed':0,'planned':0,'ratings':0,'new_favorites':0,'ambiguous':0,'missing':0,'mode':mode};seen=set()
    for r in rows:
        ext=r.get('external_id',''); candidates=byid.get(ext,[]) if ext else []
        if not candidates:candidates=bykey.get(r['key'],[])
        # Do not bind a different known external ID even when names coincide.
        candidates=[x for x in candidates if not(ext and anix(x).get('external_id') not in ('',None,ext)) and not(ext and not anix(x).get('external_id') and pair_counts[r['key']]>1)]
        if len(candidates)>1:raise storage.Invalid('Неоднозначная существующая связь Anixart')
        x=candidates[0] if candidates else None
        if x is None:
            local=[z for z in byname[norm(r['name'])] if not anix(z) and not z.get('library',{}).get('meta',{}).get('id')]
            # A title alone cannot establish identity with another catalog. Keep both instead.
            if len(local)==1 and len(byname[norm(r['name'])])==1 and counts[norm(r['name'])]==1:x=local[0]
            elif byname[norm(r['name'])]:res['ambiguous']+=1
        created=x is None
        if created:
            ident='anix-'+hashlib.sha256((ext or r['key']).encode()).hexdigest()[:48]
            if any(z['id']==ident for z in items):raise storage.Invalid('Конфликт идентификаторов Anixart')
            x={'id':ident,'name':r['name'],'status':status_to_local(r['status']),'library':{'wheel':False,'favorite':False,'archived':False,'meta':{'source':'manual','name':r['name']}}}
            items.append(x);byname[norm(x['name'])].append(x);res['added']+=1
        before=copy.deepcopy(x);old=anix(x);l=library(x);a={**old, 'key':r['key'],'original':r['original'],'aliases':r['aliases'] or old.get('aliases',''),'status':r['status'],'external_id':ext or old.get('external_id',''),'missing':False}
        if old.get('key') and old['key']!=r['key']:
            a['prior_keys']=list(dict.fromkeys([old['key'],*(old.get('prior_keys') or [])]))[:20]
        if r.get('rating_known',source=='csv'):a['rating']=r.get('rating')
        if r.get('favorite') is not None:
            if 'favorite' not in old or l.get('favorite')==old.get('favorite'):l['favorite']=r['favorite'] or (not old and l.get('favorite',False))
            a['favorite']=r['favorite']
        if created or not old or old.get('status')!=r['status']:
            x['status']=status_to_local(r['status'])
            if not baseline and r['status']=='completed':res['completed']+=1
            if not baseline and r['status']=='planned':res['planned']+=1
        if r['status']!='planned':l['wheel']=False
        elif not l.get('archived') and not l.get('deleted') and (mode=='all' or mode=='new' and not baseline and (created or not old)):
            
            if x['status']=='queue':l['wheel']=True
        if not baseline and a.get('rating')!=old.get('rating') and a.get('rating') is not None:res['ratings']+=1
        if not baseline and a.get('favorite')!=old.get('favorite') and a.get('favorite') is True:res['new_favorites']+=1
        if r.get('poster') and not l['meta'].get('poster'):l['meta']['poster']=r['poster']
        if ext:l['meta'].setdefault('links',{})['Anixart']='https://anixart-app.com/release/'+ext
        x['anixart']=a;seen.add(x['id'])
        if not created and x!=before:res['updated']+=1
        if ext:byid[ext]=[x]
    if source=='api':
        for x in items:
            a=anix(x)
            if a.get('external_id') and x['id'] not in seen and not a.get('missing'):
                a['missing']=True;res['missing']+=1
    if len(items)>LIMIT:raise storage.Invalid('Импорт превышает лимит 5000 аниме; данные не изменены')
    return res

def apply(c,uid,rows,secret,source,repairs=0,expected=None):
    rev,old=storage.migrate(c,uid,secret)
    if old is None:raise storage.Invalid('Сначала открой Fortune Hub и дождись сохранения коллекции')
    if expected is not None and (type(expected) is not int or expected!=rev):raise storage.Invalid('Коллекция изменилась. Синхронизируй приложение и повтори импорт.')
    cfg=config(c,uid);baseline=not cfg.get('initialized');state=copy.deepcopy(old)
    result=merge(state,rows,cfg['mode'],baseline,source);result.update(stats(rows),repaired=repairs,baseline=baseline,source=source)
    # Validate complete state and retain previous revision on every actual import.
    state=storage.normalize(c,uid,state,secret)
    if state!=old:
        c.execute('INSERT OR REPLACE INTO f42_revisions VALUES(?,?,?,?)',(uid,rev,storage.dump(old),storage.nowms()))
        c.execute('DELETE FROM f42_revisions WHERE uid=? AND rev NOT IN (SELECT rev FROM f42_revisions WHERE uid=? ORDER BY rev DESC LIMIT 10)',(uid,uid))
        storage.journal(c,uid,old,state);storage.write_state(c,uid,rev+1,state,source=source,historical=baseline);rev+=1
    cfg['initialized']=True;cfg['last_import']=int(time.time());cfg['last_result']=result;setconfig(c,uid,cfg);run(c,uid,source,result)
    return result,rev,storage.project(c,uid,state)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise ValueError('Перенаправление API не разрешено')

def request(path):
    with build_opener(NoRedirect()).open(Request(API_BASE+path,headers={'Accept':'application/json','User-Agent':'FortuneHub/4.3.1'}),timeout=10) as r:
        raw=r.read(3_000_001)
    if len(raw)>3_000_000:raise ValueError('Слишком большой ответ API')
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get('code') != 0:raise ValueError('API вернул ошибку приложения')
    return d

def describe(exc):
    if isinstance(exc,HTTPError):return 'HTTP '+str(exc.code)+' — API недоступен или требует авторизации'
    if isinstance(exc,URLError):return 'Сетевая ошибка (DNS/TLS/соединение)'
    if isinstance(exc,TimeoutError):return 'Истекло время запроса'
    return 'Неподтверждённый формат ответа API'

def probe(profile,call=request):
    result={}
    for k,path in [('profile',f'/profile/{profile}'),('lists',f'/profile/list/all/{profile}/1/0'),('ratings',f'/profile/vote/release/voted/{profile}/0'),('badges',f'/profile/{profile}/badge/list')]:
        try:
            d=call(path);result[k]='JSON получен; поля: '+', '.join(sorted(d.keys())[:12])
        except Exception as e:result[k]=describe(e)
    return result

def read_remote(profile,call=request,pause=time.sleep):
    # Current BookmarkType enum: 1 watching, 2 plans, 3 completed, 4 hold, 5 dropped.
    mapping=os.getenv('ANIXART_LIST_MAP','1:watching,2:planned,3:completed,4:paused,5:dropped')
    lists=dict(p.split(':',1) for p in mapping.split(','))
    if set(lists.values())!={'watching','completed','planned','paused','dropped'} or len(lists)!=5 or not all(k.isdigit() for k in lists):raise ValueError('Некорректная карта списков')
    profile_data=call(f'/profile/{profile}');p=profile_data.get('profile')
    if not isinstance(p,dict) or str(p.get('id'))!=profile:raise ValueError('Профиль не подтверждён')
    out=[];seen=set()
    for lid,status in lists.items():
        expected=None;start=len(out)
        for page in range(250):
            d=call(f'/profile/list/all/{profile}/{lid}/{page}');chunk=d.get('content')
            count=d.get('total_count');current=d.get('current_page');pages=d.get('total_page_count')
            if not isinstance(chunk,list) or type(count) is not int or not 0<=count<=LIMIT or current!=page or type(pages) is not int or not 0<=pages<=250:raise ValueError('Список закрыт или неизвестный формат')
            if expected is None:expected=count
            if count!=expected:raise ValueError('Список изменился во время чтения')
            for raw in chunk:
                if not isinstance(raw,dict):raise ValueError('Некорректный релиз')
                x=raw.get('release',raw);ident=str(x.get('id',''));ru=x.get('title_ru') or x.get('title') or '';orig=x.get('title_original') or x.get('title_en') or ''
                if not ident.isdigit() or not isinstance(ru,str) or not ru.strip() or len(ru)>150 or not isinstance(orig,str) or not orig.strip() or ident in seen:raise ValueError('Неполный или повторный релиз API')
                seen.add(ident);poster=x.get('image') or x.get('poster') or '';poster=poster if isinstance(poster,str) and poster.startswith('https://') and len(poster)<1000 else ''
                alt=x.get('title_alt') or ''
                out.append(dict(key=key(ru,orig),name=ru,original=orig,aliases=alt[:10000] if isinstance(alt,str) else '',status=status,external_id=ident,favorite=None,rating_known=False,poster=poster))
                if len(out)>LIMIT:raise ValueError('Лимит каталога')
            if len(out)-start==expected:break
            if not chunk or len(out)-start>expected or page+1>=pages:raise ValueError('Неполная страница списка')
            pause(.5)
        else:raise ValueError('Не достигнут конец списка')
        pause(.5)
    # An empty or unexpectedly incomplete response must not be interpreted as deletions.
    if not out:raise ValueError('Пустой ответ всех списков; импорт остановлен')
    return out

def allowed(uid):return bool(os.getenv('ANIXART_OWNER_ID') or os.getenv('STEAM_OWNER_ID')) and uid==(os.getenv('ANIXART_OWNER_ID') or os.getenv('STEAM_OWNER_ID'))
def permitted():return os.getenv('ANIXART_PUBLIC_SYNC')=='1'

def status(c,uid):
    cfg=config(c,uid);rows=[{'at':r[0],'kind':r[1],**storage.load(r[2])} for r in c.execute('SELECT at,kind,payload FROM f431_anime_runs WHERE uid=? ORDER BY seq DESC LIMIT 20',(uid,))]
    _,state=storage.read_state(c,uid)
    linked=[anix(x) for x in state['categories']['anime']['items'] if anix(x)] if state else []
    return {'ok':True,'config':cfg,'runs':rows,'api_allowed':permitted(),'collection':stats(linked)}

def action(db_open,uid,req,secret):
    if not allowed(uid):return 403,{'ok':False,'error':'Настрой ANIXART_OWNER_ID или STEAM_OWNER_ID для личного импорта'}
    op=req.get('action');c=db_open()
    try:
        tables(c);c.commit()
        if op=='status':return 200,status(c,uid)
        if op=='configure':
            profile=str(req.get('profile',''));mode=req.get('mode');enabled=req.get('enabled') is True
            if not re.fullmatch(r'[1-9]\d{0,11}',profile) or mode not in MODES:raise storage.Invalid('Некорректный ID или режим')
            if enabled and not permitted():raise storage.Invalid('Экспериментальный API отключён администратором')
            c.execute('BEGIN IMMEDIATE');cfg=config(c,uid)
            if cfg.get('profile') and cfg['profile']!=profile and cfg.get('initialized'):raise storage.Invalid('Нельзя заменить профиль после импорта без отдельной миграции')
            cfg.update(profile=profile,mode=mode,enabled=enabled);setconfig(c,uid,cfg);c.commit();return 200,status(c,uid)
        if op=='import':
            rows,repairs=parse_csv(req.get('csv'));
            if type(req.get('rev')) is not int:raise storage.Invalid('Не указана ревизия коллекции')
            c.execute('BEGIN IMMEDIATE');result,rev,state=apply(c,uid,rows,secret,'csv',repairs,req.get('rev'));c.commit();return 200,{'ok':True,'result':result,'rev':rev,'state':state}
        if op in ('probe','refresh'):
            cfg=config(c,uid)
            if not cfg.get('profile'):raise storage.Invalid('Сначала укажи профиль')
            if not permitted():raise storage.Invalid('API отключён: разреши ANIXART_PUBLIC_SYNC только при наличии разрешения сервиса')
            # Queue network work, no long request in the WebView.
            c.execute('BEGIN IMMEDIATE');cfg=config(c,uid)
            if time.time()-cfg.get('requested_at',0)<60:raise storage.Invalid('Повтори через минуту')
            cfg.update(requested=op,requested_at=int(time.time()));setconfig(c,uid,cfg);c.commit();return 200,{'ok':True,'queued':True}
        raise storage.Invalid('Неизвестная операция')
    except (storage.Invalid,ValueError) as e:c.rollback();return 400,{'ok':False,'error':str(e)}
    finally:c.close()

def tick(db_open,secret):
    if not permitted():return
    uid=os.getenv('ANIXART_OWNER_ID') or os.getenv('STEAM_OWNER_ID')
    if not uid:return
    with LOCK:
        c=db_open()
        try:
            tables(c);c.commit();cfg=config(c,uid);now=int(time.time());op=cfg.get('requested')
            if not cfg.get('profile') or not(op or cfg.get('enabled') and now>=cfg.get('next',0)):return
            c.execute('BEGIN IMMEDIATE');cfg=config(c,uid);cfg.pop('requested',None);cfg['next']=now+INTERVAL;setconfig(c,uid,cfg);c.commit()
            try:
                if op=='probe':
                    diagnostics=probe(cfg['profile']);result={'diagnostics':diagnostics,'ok':all(diagnostics[k].startswith('JSON получен') for k in ('profile','lists'))};kind='probe'
                else:
                    rows=read_remote(cfg['profile']);c.execute('BEGIN IMMEDIATE');latest=config(c,uid)
                    if latest.get('profile')!=cfg['profile'] or (not op and not latest.get('enabled')):raise storage.Invalid('Настройки изменились')
                    # Reject a suspiciously small snapshot; never delete absent items anyway.
                    _,old=storage.read_state(c,uid);known=sum(anix(x).get('status') in ('planned','watching','completed','paused','dropped') and not anix(x).get('missing') for x in old['categories']['anime']['items']) if old else 0
                    if known and len(rows)<known*.7:raise storage.Invalid('Неполный снимок API')
                    result,_,_=apply(c,uid,rows,secret,'api');c.commit();return
                c.execute('BEGIN IMMEDIATE');run(c,uid,kind,result);c.commit()
            except Exception as e:
                c.rollback();c.execute('BEGIN IMMEDIATE');run(c,uid,'error',{'error':describe(e),'ok':False});c.commit();LOG.warning('Anixart sync: %s',type(e).__name__)
        finally:c.close()

def loop(db_open,secret):
    while True:
        try:tick(db_open,secret)
        except Exception as e:LOG.warning('Anime Watch: %s',type(e).__name__)
        time.sleep(60)

def report_lines(c,uid,since,now):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='f431_anime_config'").fetchone():return []
    cfg=config(c,uid)
    if not cfg.get('initialized') and not cfg.get('profile'):return []
    runs=[(r[0],storage.load(r[1])) for r in c.execute('SELECT kind,payload FROM f431_anime_runs WHERE uid=? AND at>? AND at<=?',(uid,since,now))]
    updates=[r for k,r in runs if k in ('csv','api') and not r.get('baseline')];api_count=sum(k=='api' for k,r in runs);errors=sum(k=='error' for k,r in runs)
    return ['', '🌸 Anixart',f'Успешных проверок API: {api_count} · ошибок: {errors} · CSV: {sum(k=="csv" for k,r in runs)}',f'Новых записей: +{sum(r.get("added",0) for r in updates)} · завершено: +{sum(r.get("completed",0) for r in updates)} · оценок: +{sum(r.get("ratings",0) for r in updates)}', 'Автосинхронизация не включена; данные из CSV.' if not cfg.get('enabled') or not permitted() else 'Серии и значки: нет подтверждённого источника.']
