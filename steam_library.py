"""Steam Library 4.2.3: independent owner-scoped catalog and paced imports.
No collection revisions, no report schedule changes, no API credentials in responses.
"""
import json, logging, re, time
from threading import Lock, Event
from urllib.error import HTTPError
import storage, steam_monitor

LOG=logging.getLogger('fortune.library')
WAKE=Event()
LOCK=Lock()
DAY=86400
REFRESH_COOLDOWN=300
MAX_GAMES=10000
BATCH=12


def initialize(c):
    c.executescript('''
    CREATE TABLE IF NOT EXISTS f421_library_meta(account TEXT PRIMARY KEY, payload TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS f421_library(account TEXT NOT NULL, app TEXT NOT NULL, name TEXT NOT NULL,
        minutes INTEGER NOT NULL, recent INTEGER, last_played INTEGER, icon TEXT NOT NULL,
        visible INTEGER NOT NULL DEFAULT 1, seen INTEGER NOT NULL, checked INTEGER NOT NULL DEFAULT 0,
        due INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'pending', schema_total INTEGER,
        PRIMARY KEY(account,app));
    CREATE INDEX IF NOT EXISTS f421_library_due ON f421_library(account,visible,due);
    ''')
    # Additive migration: preserve every existing snapshot and library row.
    if 'priority' not in {r[1] for r in c.execute('PRAGMA table_info(f421_library)')}:
        c.execute('ALTER TABLE f421_library ADD COLUMN priority INTEGER NOT NULL DEFAULT 0')
    c.commit()


def meta(c,a):
    row=c.execute('SELECT payload FROM f421_library_meta WHERE account=?',(a,)).fetchone()
    return json.loads(row[0]) if row else {}


def put_meta(c,a,m):
    c.execute('INSERT OR REPLACE INTO f421_library_meta VALUES(?,?)',(a,storage.dump(m)))


def number(v, default=None):
    return v if type(v) is int and 0<=v<=2**53-1 else default


def refresh(db,call,cfg,now):
    key,sid,owner=cfg;a=owner+':'+sid
    try:
        raw=call('IPlayerService/GetOwnedGames/v1/',key=key,steamid=sid,include_appinfo=1,include_played_free_games=1).get('response',{})
        games=raw.get('games',[]);count=raw.get('game_count')
        if type(count) is not int or not isinstance(games,list) or count!=len(games) or not 0<=count<=MAX_GAMES:raise ValueError('incomplete library')
        rows={}
        for g in games:
            app=str(g.get('appid',''));name=g.get('name');mins=number(g.get('playtime_forever'))
            if not re.fullmatch(r'[1-9]\d{0,9}',app) or not isinstance(name,str) or not name.strip() or mins is None or app in rows:raise ValueError('invalid library row')
            icon=g.get('img_icon_url','');icon=icon if isinstance(icon,str) and re.fullmatch(r'[a-fA-F0-9]{40}',icon) else ''
            rows[app]=(name.strip()[:300],mins,number(g.get('playtime_2weeks')),number(g.get('rtime_last_played')),icon)
        c=db()
        try:
            c.execute('BEGIN IMMEDIATE');m=meta(c,a)
            # Missing games are marked unavailable, not deleted. A suspicious empty response cannot erase a previous list.
            if not rows and c.execute('SELECT 1 FROM f421_library WHERE account=? AND visible=1 LIMIT 1',(a,)).fetchone():raise ValueError('empty library after nonempty result')
            c.execute('UPDATE f421_library SET visible=0 WHERE account=?',(a,))
            for app,(name,mins,recent,last,icon) in rows.items():
                c.execute('''INSERT INTO f421_library(account,app,name,minutes,recent,last_played,icon,visible,seen,due)
                    VALUES(?,?,?,?,?,?,?,1,?,0) ON CONFLICT(account,app) DO UPDATE SET
                    name=excluded.name,minutes=excluded.minutes,recent=excluded.recent,last_played=excluded.last_played,icon=excluded.icon,
                    visible=1,seen=excluded.seen,due=CASE WHEN f421_library.minutes!=excluded.minutes THEN MIN(f421_library.due,excluded.seen) ELSE f421_library.due END''',
                    (a,app,name,mins,recent,last,icon,now))
            # Do not keep duplicating historical observations just for hours; projection for selected games uses the existing monitor.
            m.update(last=now,next=now+DAY,error='',count=len(rows),requested=False);put_meta(c,a,m);c.commit()
        finally:c.close()
        LOG.info('Steam library: %d visible entries',len(rows));return True
    except Exception as exc:
        c=db()
        try:
            c.execute('BEGIN IMMEDIATE');m=meta(c,a);m.update(next=now+1200,error='Steam не вернул полный список. Старая библиотека сохранена.',requested=False);put_meta(c,a,m);c.commit()
        finally:c.close()
        LOG.warning('Steam library refresh: %s',type(exc).__name__);return False


def player_stats(call,key,sid,app):
    try:
        p=call('ISteamUserStats/GetPlayerAchievements/v1/',key=key,steamid=sid,appid=app,l='russian').get('playerstats',{})
        ach=p.get('achievements')
        if p.get('success') is not True or not isinstance(ach,list):return None
        details=[];seen=set()
        for x in ach:
            k=x.get('apiname');done=x.get('achieved')
            if not isinstance(k,str) or not k or len(k)>150 or k in seen or type(done) is not int or done not in (0,1):return None
            seen.add(k);details.append({'key':k,'name':str(x.get('name') or k)[:180],'done':done==1,'unlocktime':number(x.get('unlocktime'),0)})
        # Avoid absurdly large API responses. No truncation of the count.
        if len(details)>50000:return None
        return {'total':len(details),'earned':sum(x['done'] for x in details),'achievements':details}
    except HTTPError as exc:
        if exc.code in (401,429,500,502,503,504):raise
        return None
    except (ValueError,TypeError,AttributeError):return None


def schema_count(call,key,app):
    try:
        g=call('ISteamUserStats/GetSchemaForGame/v2/',key=key,appid=app,l='russian').get('game',{})
        stats=g.get('availableGameStats',{});ach=stats.get('achievements')
        # Empty/ambiguous schema is not proof of no achievements.
        if isinstance(ach,list) and all(isinstance(x,dict) and isinstance(x.get('name'),str) and x['name'] for x in ach):
            keys={x['name'] for x in ach};return len(keys) if len(keys)==len(ach) else None
    except HTTPError as exc:
        if exc.code in (401,429,500,502,503,504):raise
    except (ValueError,TypeError,AttributeError):pass
    return None


def scan_batch(db,call,cfg,now,pause=time.sleep):
    key,sid,owner=cfg;a=owner+':'+sid
    c=db()
    try:
        rows=c.execute('SELECT app,minutes FROM f421_library WHERE account=? AND visible=1 AND due<=? ORDER BY priority DESC,minutes>0 DESC,checked=0 DESC,minutes DESC,due,app LIMIT ?',(a,now,BATCH)).fetchall()
    finally:c.close()
    for app,mins in rows:
        # Use the request start time so a delayed result cannot supersede a newer monitor snapshot.
        stamp=int(time.time()*1000);result=None;schema=None;status='unavailable';delay=DAY
        try:
            result=player_stats(call,key,sid,app)
            if result is not None and result['total']>0:
                status='ok';delay=7*DAY
            else:
                pause(.5);schema=schema_count(call,key,app)
                if schema==0 or result is not None and result['total']==0 and schema in (None,0):status='no_achievements';delay=7*DAY
                elif schema is not None and schema>0:status='schema_only';delay=DAY
        except HTTPError as exc:
            # API-wide failure: stop this batch, persist cooldown. Do not retry hundreds of titles at once.
            if exc.code in (401,429,500,502,503,504):
                c=db()
                try:
                    c.execute('BEGIN IMMEDIATE');m=meta(c,a);m.update(stats_pause=now+1800,stats_error='Steam временно не принимает запросы статистики. Повтор позже.');put_meta(c,a,m);c.commit()
                finally:c.close()
                return False
        except (OSError,TimeoutError):
            c=db()
            try:
                c.execute('BEGIN IMMEDIATE');m=meta(c,a);m.update(stats_pause=now+1200,stats_error='Steam временно недоступен. Повтор позже.');put_meta(c,a,m);c.commit()
            finally:c.close()
            return False
        c=db()
        try:
            c.execute('BEGIN IMMEDIATE');old,oldstamp=storage.steam_snapshot(c,a,app)
            # If Steam returns zero after a positive snapshot, preserve it and expose the uncertainty.
            if status=='no_achievements' and old.get('total',0)>0:status='unavailable';result=None;delay=DAY
            if status=='ok' and result is not None:
                storage.record_steam(c,a,app,result,stamp)
            elif status=='no_achievements' and result is not None:
                storage.record_steam(c,a,app,result,stamp)
            c.execute('UPDATE f421_library SET checked=?,due=?,status=?,priority=0,schema_total=COALESCE(?,schema_total) WHERE account=? AND app=?',(now,now+delay,status,schema,a,app));m=meta(c,a);m.update(stats_error='',stats_pause=0);put_meta(c,a,m);c.commit()
        finally:c.close()
        pause(.5)
    return bool(rows)


def action(db,uid,req,now=None):
    cfg=steam_monitor.config()
    if not cfg:return 503,{'ok':False,'error':'Настрой STEAM_API_KEY, STEAM_ID64 и STEAM_OWNER_ID в BotHost.'}
    _,sid,owner=cfg
    if uid!=owner:return 403,{'ok':False,'error':'Библиотека доступна только владельцу Steam.'}
    a=owner+':'+sid;now=int(time.time() if now is None else now);op=req.get('action','list');c=db()
    try:
        if op=='refresh':
            c.execute('BEGIN IMMEDIATE');m=meta(c,a)
            if now-m.get('manual',0)>=REFRESH_COOLDOWN:
                m.update(manual=now,next=0,requested=True)
                # Retry previously unconfirmed games, but not fresh failures or API-wide cooldowns.
                c.execute("UPDATE f421_library SET due=MIN(due,?) WHERE account=? AND visible=1 AND status IN ('unavailable','schema_only','pending') AND checked<=?",(now,a,now-1200))
                put_meta(c,a,m);c.commit();WAKE.set();return 200,{'ok':True,'queued':True}
            c.rollback();return 200,{'ok':True,'queued':False,'retry_after':max(0,REFRESH_COOLDOWN-now+m.get('manual',0))}
        if op=='verify':
            app=str(req.get('appid',''))
            if not re.fullmatch(r'[1-9]\d{0,9}',app):return 400,{'ok':False,'error':'Некорректный AppID'}
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT checked,priority FROM f421_library WHERE account=? AND app=? AND visible=1',(a,app)).fetchone()
            if not row:c.rollback();return 404,{'ok':False,'error':'Игра не найдена в библиотеке'}
            if row[1]:c.rollback();return 200,{'ok':True,'queued':True,'already_queued':True}
            if row[0] and now-row[0]<REFRESH_COOLDOWN:
                c.rollback();return 200,{'ok':True,'queued':False,'retry_after':REFRESH_COOLDOWN-now+row[0]}
            c.execute('UPDATE f421_library SET priority=1,due=? WHERE account=? AND app=?',(now,a,app))
            c.commit();WAKE.set();return 200,{'ok':True,'queued':True}
        if op=='detail':
            app=str(req.get('appid',''))
            if not re.fullmatch(r'[1-9]\d{0,9}',app) or not c.execute('SELECT 1 FROM f421_library WHERE account=? AND app=?',(a,app)).fetchone():return 404,{'ok':False,'error':'Игра не найдена в библиотеке'}
            snap,stamp=storage.steam_snapshot(c,a,app)
            return 200,{'ok':True,'achievements':snap.get('achievements',[]),'total':snap.get('total'),'earned':snap.get('earned'),'updated':snap.get('achAt',stamp)}
        if op!='list':return 400,{'ok':False,'error':'Неизвестное действие'}
        m=meta(c,a)
        rows=c.execute('SELECT app,name,minutes,recent,last_played,icon,visible,checked,status,schema_total,priority FROM f421_library WHERE account=? ORDER BY name COLLATE NOCASE,app',(a,)).fetchall()
        # Build links by the existing AppID rules; exact titles and known variants only.
        owned={r[0]:{'name':r[1]} for r in rows if r[6]};_,state=storage.read_state(c,owner)
        linked={}
        for item in (state or {'categories':{'games':{'items':[]}}})['categories']['games']['items']:
            app=storage.app_for(c,a,item) or steam_monitor.choose(item,owned)
            if app:linked.setdefault(app,{'id':item['id'],'status':item.get('status','queue')})
        items=[]
        for app,name,mins,recent,last,icon,visible,checked,status,schema,priority in rows:
            snap,stamp=storage.steam_snapshot(c,a,app);total=snap.get('total');earned=snap.get('earned')
            items.append({'appid':app,'name':name,'minutes':mins,'recent':recent,'last_played':last,'icon':icon,'visible':bool(visible),'checked':checked,'status':status,'queued':bool(priority),'schema_total':schema,'earned':earned,'total':total,'perfect':storage.steam_perfect(snap),'updated':snap.get('achAt',stamp) if total is not None else None,'linked':linked.get(app)})
        return 200,{'ok':True,'items':items,'last':m.get('last'), 'next':m.get('next'), 'error':m.get('error',''),'stats_error':m.get('stats_error',''),'stats_pause':m.get('stats_pause',0),'requested':m.get('requested',False),'steamid':sid}
    finally:c.close()


def tick(db,call,now=None):
    cfg=steam_monitor.config()
    if not cfg:return
    now=int(time.time() if now is None else now);_,sid,owner=cfg;a=owner+':'+sid
    with LOCK:
        c=db()
        try:m=meta(c,a)
        finally:c.close()
        if now>=m.get('next',0):refresh(db,call,cfg,now)
        c=db()
        try:m=meta(c,a)
        finally:c.close()
        if m.get('last') and now>=m.get('stats_pause',0):scan_batch(db,call,cfg,now)


def loop(db,call):
    LOG.info('Steam library worker ready (independent catalog)')
    while True:
        try:tick(db,call)
        except Exception as exc:LOG.warning('Steam library worker: %s',type(exc).__name__)
        WAKE.wait(15);WAKE.clear()
