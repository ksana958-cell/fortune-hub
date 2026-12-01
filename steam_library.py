"""Steam Library 4.2.4: independent owner-scoped catalog and paced imports.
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
    if 'diagnostic' not in {r[1] for r in c.execute('PRAGMA table_info(f421_library)')}:
        c.execute("ALTER TABLE f421_library ADD COLUMN diagnostic TEXT NOT NULL DEFAULT ''")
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


def _personal_rows(ach, key_field, fallback_names=None):
    if not isinstance(ach,list) or len(ach)>50000:return None
    details=[];seen=set()
    for x in ach:
        if not isinstance(x,dict):return None
        k=x.get(key_field);done=x.get('achieved')
        if not isinstance(k,str) or not k or len(k)>150 or k in seen or type(done) is not int or done not in (0,1):return None
        seen.add(k);details.append({'key':k,'name':str((fallback_names or {}).get(k) or x.get('name') or k)[:180],'done':done==1,'unlocktime':number(x.get('unlocktime'),0)})
    return {'total':len(details),'earned':sum(x['done'] for x in details),'achievements':details}


def player_stats(call,key,sid,app,diagnostic=None):
    # GetPlayerAchievements normally gives a complete personal list. A second official
    # endpoint is usable only if the personal keys exactly cover the current schema.
    notes=diagnostic if diagnostic is not None else []
    try:
        p=call('ISteamUserStats/GetPlayerAchievements/v1/',key=key,steamid=sid,appid=app,l='russian').get('playerstats',{})
        result=_personal_rows(p.get('achievements'),'apiname') if p.get('success') is True and (p.get('steamID') is None or str(p.get('steamID'))==sid) else None
        if result is not None and result['total']>0:
            # Check schema for claimed perfect games when available. API failures never erase a good snapshot.
            if result['earned']==result['total']:
                try:keys=schema_keys(call,key,app);expected=len(keys) if keys is not None else None
                except HTTPError:expected=None;keys=None
                if expected is not None and expected>0 and (expected!=result['total'] or set(keys)!={a['key'] for a in result['achievements']}):
                    notes.append(f'GetPlayerAchievements: список {result["total"]}, схема {expected}');result=None
                else:
                    result['source']='GetPlayerAchievements';result['schema_total']=expected;result['schema_keys']=keys
                    notes.append('GetPlayerAchievements: OK'+(', схема совпадает' if expected==result['total'] else ', схема недоступна'));return result
            else:
                result['source']='GetPlayerAchievements';notes.append('GetPlayerAchievements: OK');return result
        notes.append('GetPlayerAchievements: пустой список' if result is not None else 'GetPlayerAchievements: нет полной статистики')
    except HTTPError as exc:
        notes.append(f'GetPlayerAchievements: HTTP {exc.code}')
        if exc.code in (401,429):raise
        # One alternate endpoint per failed title; the shared queue handles throttling.
        # Batch circuit-breaker still limits consecutive service failures.
    except (ValueError,TypeError,AttributeError):notes.append('GetPlayerAchievements: неверный формат')
    try:
        p=call('ISteamUserStats/GetUserStatsForGame/v2/',key=key,steamid=sid,appid=app).get('playerstats',{})
        if p.get('steamID') is not None and str(p['steamID'])!=sid:
            notes.append('GetUserStatsForGame: другой аккаунт');return None
        alt=_personal_rows(p.get('achievements'),'name')
        if not alt or not alt['total']:
            notes.append('GetUserStatsForGame: нет списка');return result if 'result' in locals() else None
        raw=call('ISteamUserStats/GetSchemaForGame/v2/',key=key,appid=app,l='russian').get('game',{}).get('availableGameStats',{}).get('achievements')
        if not isinstance(raw,list) or not all(isinstance(x,dict) and isinstance(x.get('name'),str) and x['name'] for x in raw):
            notes.append('Резервный метод: схема недоступна');return None
        names={x['name']:x.get('displayName') or x['name'] for x in raw}
        if len(names)!=len(raw) or {x['key'] for x in alt['achievements']}!=set(names):
            notes.append('Резервный метод: неполный список');return None
        for x in alt['achievements']:x['name']=str(names[x['key']])[:180]
        alt['source']='GetUserStatsForGame';alt['schema_total']=len(names);alt['schema_keys']=sorted(names);notes.append('GetUserStatsForGame: OK, сверено со схемой');return alt
    except HTTPError as exc:
        notes.append(f'Резервный метод: HTTP {exc.code}')
        if exc.code in (401,429):raise
    except (ValueError,TypeError,AttributeError):notes.append('Резервный метод: неверный формат')
    return result if 'result' in locals() else None


def schema_keys(call,key,app):
    try:
        g=call('ISteamUserStats/GetSchemaForGame/v2/',key=key,appid=app,l='russian').get('game',{})
        stats=g.get('availableGameStats',{});ach=stats.get('achievements')
        # Empty/ambiguous schema is not proof of no achievements.
        if isinstance(ach,list) and all(isinstance(x,dict) and isinstance(x.get('name'),str) and x['name'] for x in ach):
            keys={x['name'] for x in ach};return sorted(keys) if len(keys)==len(ach) else None
    except HTTPError as exc:
        if exc.code in (401,429):raise
    except (ValueError,TypeError,AttributeError):pass
    return None

def schema_count(call,key,app):
    keys=schema_keys(call,key,app);return len(keys) if keys is not None else None



def scan_batch(db,call,cfg,now,pause=time.sleep):
    key,sid,owner=cfg;a=owner+':'+sid
    c=db()
    try:
        rows=c.execute('SELECT app,minutes FROM f421_library WHERE account=? AND visible=1 AND due<=? ORDER BY priority DESC,minutes>0 DESC,checked=0 DESC,minutes DESC,due,app LIMIT ?',(a,now,BATCH)).fetchall()
    finally:c.close()
    failures=0;ok_count=0;checked_count=0
    for app,mins in rows:
        # Use the request start time so a delayed result cannot supersede a newer monitor snapshot.
        stamp=int(time.time()*1000);result=None;schema=None;status='unavailable';delay=DAY;notes=[]
        try:
            result=player_stats(call,key,sid,app,notes)
            if result is not None and result['total']>0:
                status='ok';delay=7*DAY;schema=result.get('schema_total')
            elif not any('HTTP 5' in n for n in notes):
                pause(.5);schema=schema_count(call,key,app)
                if schema==0 or result is not None and result['total']==0 and schema in (None,0):status='no_achievements';delay=7*DAY
                elif schema is not None and schema>0:status='schema_only';delay=DAY
        except HTTPError as exc:
            # API-wide failure: stop this batch, persist cooldown. Do not retry hundreds of titles at once.
            if exc.code in (401,429):
                c=db()
                try:
                    c.execute('BEGIN IMMEDIATE');m=meta(c,a);m.update(stats_pause=now+1800,stats_error=f'Steam HTTP {exc.code} · AppID {app}. Повтор позже.');put_meta(c,a,m);c.commit()
                finally:c.close()
                LOG.warning('Steam library batch paused: HTTP %s, app %s',exc.code,app)
                return False
        except (OSError,TimeoutError):
            c=db()
            try:
                c.execute('BEGIN IMMEDIATE');m=meta(c,a);m.update(stats_pause=now+1200,stats_error='Steam временно недоступен. Повтор позже.');put_meta(c,a,m);c.commit()
            finally:c.close()
            return False
        server_failure=any('HTTP 5' in n for n in notes) and status!='ok'
        if server_failure:delay=1800;failures+=1
        else:failures=0
        c=db()
        try:
            c.execute('BEGIN IMMEDIATE');old,oldstamp=storage.steam_snapshot(c,a,app)
            # If Steam returns zero after a positive snapshot, preserve it and expose the uncertainty.
            if status=='no_achievements' and old.get('total',0)>0:status='unavailable';result=None;delay=DAY
            if status=='ok' and result is not None:
                storage.record_steam(c,a,app,result,stamp)
            elif status=='no_achievements' and result is not None:
                storage.record_steam(c,a,app,result,stamp)
            c.execute('UPDATE f421_library SET checked=?,due=?,status=?,priority=0,schema_total=COALESCE(?,schema_total),diagnostic=? WHERE account=? AND app=?',(now,now+delay,status,schema,'; '.join(notes)[:500],a,app));m=meta(c,a);m.update(stats_error='',stats_pause=0);put_meta(c,a,m);c.commit()
        finally:c.close()
        checked_count+=1;ok_count+=status=='ok'
        if status!='ok' and mins>0:LOG.info('Steam library app %s: %s (%s)',app,status,'; '.join(notes))
        if failures>=3:
            c=db()
            try:
                c.execute('BEGIN IMMEDIATE');m=meta(c,a);m.update(stats_pause=now+300,stats_error='Steam: несколько HTTP 5xx подряд. Проверенные игры отложены, остальные продолжатся через 5 минут.');put_meta(c,a,m);c.commit()
            finally:c.close()
            break
        pause(.5)
    if rows:LOG.info('Steam library batch: %s checked, %s with personal achievements',checked_count,ok_count)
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
        if op=='recheck_played':
            c.execute('BEGIN IMMEDIATE');m=meta(c,a);last=m.get('played_manual',0)
            if last and now-last<REFRESH_COOLDOWN:
                c.rollback();return 200,{'ok':True,'queued':False,'retry_after':REFRESH_COOLDOWN-now+last}
            count=c.execute('UPDATE f421_library SET due=MIN(due,?),priority=1 WHERE account=? AND visible=1 AND minutes>0',(now,a)).rowcount
            m['played_manual']=now;put_meta(c,a,m);c.commit();WAKE.set();return 200,{'ok':True,'queued':True,'count':count}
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
            a_rows=snap.get('achievements',[]);page=req.get('page');limit=req.get('limit',50)
            if type(page) is int and page>=0 and type(limit) is int and 1<=limit<=100:
                return 200,{'ok':True,'achievements':a_rows[page*limit:(page+1)*limit],'count':len(a_rows),'total':snap.get('total'),'earned':snap.get('earned'),'updated':snap.get('achAt',stamp)}
            return 200,{'ok':True,'achievements':a_rows,'total':snap.get('total'),'earned':snap.get('earned'),'updated':snap.get('achAt',stamp)}
        if op not in ('list','page'):return 400,{'ok':False,'error':'Неизвестное действие'}
        m=meta(c,a)
        rows=c.execute('SELECT app,name,minutes,recent,last_played,icon,visible,checked,status,schema_total,priority,diagnostic FROM f421_library WHERE account=? ORDER BY name COLLATE NOCASE,app',(a,)).fetchall()
        # Build links by the existing AppID rules; exact titles and known variants only.
        owned={r[0]:{'name':r[1]} for r in rows if r[6]};_,state=storage.read_state(c,owner)
        linked={}
        for item in (state or {'categories':{'games':{'items':[]}}})['categories']['games']['items']:
            app=storage.app_for(c,a,item) or steam_monitor.choose(item,owned)
            if app:linked.setdefault(app,{'id':item['id'],'status':item.get('status','queue')})
        snapshots={app:(storage.load(payload),stamp) for app,payload,stamp in c.execute('SELECT app,payload,updated FROM f42_steam WHERE account=?',(a,))}
        items=[]
        for app,name,mins,recent,last,icon,visible,checked,status,schema,priority,diagnostic in rows:
            snap,stamp=snapshots[app] if app in snapshots else storage.steam_snapshot(c,a,app);total=snap.get('total');earned=snap.get('earned')
            items.append({'appid':app,'name':name,'minutes':mins,'recent':recent,'last_played':last,'icon':icon,'visible':bool(visible),'checked':checked,'status':status,'queued':bool(priority),'diagnostic':diagnostic,'schema_total':schema,'earned':earned,'total':total,'perfect':storage.steam_perfect(snap) and not (status=='schema_only' and schema and schema!=total), 'source':snap.get('source',''),'updated':snap.get('achAt',stamp) if total is not None else None,'linked':linked.get(app)})
        if op=='page':
            rows=[g for g in items if g['visible']];unknown=lambda g:g['status'] in ('pending','unavailable','schema_only') or g['total'] is None and g['status']!='no_achievements'
            summary={'total':len(rows),'known':sum(g['total'] is not None and g['total']>0 for g in rows),'unknown':sum(unknown(g) for g in rows),'perfect':sum(g['perfect'] for g in rows),'hidden':len(items)-len(rows)}
            f=req.get('filter');q=str(req.get('query',''))[:150].casefold();rows=[g for g in ([g for g in items if not g['visible']] if f=='hidden' else rows) if (not q or q in g['name'].casefold() or q==g['appid']) and (f=='perfect' and g['perfect'] or f=='unknown' and unknown(g) or f not in ('perfect','unknown'))]
            sort=req.get('sort');rows.sort(key=lambda g:(-g['minutes'],g['name'].casefold()) if sort=='hours' else (-(g['earned']/g['total'] if g['total'] and g['earned'] is not None else -1),g['name'].casefold()) if sort=='progress' else (-(g['last_played'] or 0),g['name'].casefold()) if sort=='recent' else (g['name'].casefold(),g['appid']))
            limit=req.get('limit',24);limit=limit if type(limit) is int and 1<=limit<=50 else 24;page=req.get('page',0);page=min(max(0,page if type(page) is int else 0),max(0,(len(rows)-1)//limit))
            return 200,{'ok':True,'items':rows[page*limit:(page+1)*limit],'total':len(rows),'page':page,'summary':summary,'stats_error':m.get('stats_error',''),'error':m.get('error',''),'last':m.get('last')}
        return 200,{'ok':True,'items':items,'last':m.get('last'), 'next':m.get('next'), 'error':m.get('error',''),'stats_error':m.get('stats_error',''),'stats_pause':m.get('stats_pause',0),'requested':m.get('requested',False),'steamid':sid}
    finally:c.close()


def tick(db,call,now=None):
    cfg=steam_monitor.config()
    if not cfg:return
    now=int(time.time() if now is None else now);_,sid,owner=cfg;a=owner+':'+sid
    with LOCK:
        c=db()
        try:
            c.execute('BEGIN IMMEDIATE');m=meta(c,a)
            if not m.get('repair430'):
                c.execute('UPDATE f421_library SET due=MIN(due,?),priority=1 WHERE account=? AND visible=1 AND minutes>0',(now,a))
                m['repair424']=True;m['repair430']=True;put_meta(c,a,m)
            c.commit()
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
