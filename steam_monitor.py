"""Persistent daily Steam checks and weekly owner-only Telegram reports."""
import json, os, re, time, unicodedata, logging
from datetime import datetime, timedelta, timezone
from threading import Lock

LOG = logging.getLogger('fortune.steam')
MSK = timezone(timedelta(hours=3))
LOCK = Lock()
# Exact title aliases only; explicit AppID always wins.
CATALOG = {
 'Ведьмак 3: Дикая Охота': ['292030'], 'The Witcher 3: Wild Hunt': ['292030'],
 'Red Dead Redemption 2': ['1174180'], 'God of War (2018)': ['1593500'], 'God of War': ['1593500'],
 'God of War: Ragnarök': ['2322010'], 'God of War Ragnarok': ['2322010'], 'Fallout 4': ['377160'],
 'Death Stranding': ['1850570','1190460'], "Death Stranding Director’s Cut": ['1850570'],
 'Death Stranding 2: On the Beach': ['3280350'], 'Assassin’s Creed I': ['15100'],
 'Assassin’s Creed II': ['33230'], 'Assassin’s Creed Brotherhood': ['48190'],
 'Assassin’s Creed Revelations': ['201870'], 'Assassin’s Creed III Remastered': ['911400'],
 'Far Cry 3': ['220240'], 'Dying Light': ['239140'], 'Resident Evil 2 Remake': ['883710'],
 'Resident Evil 3 Remake': ['952060'], 'Resident Evil 4 Remake': ['2050650'], 'Dishonored + DLC': ['205100','217980'],
 'Dishonored': ['205100','217980'], 'Dishonored Definitive Edition': ['205100','217980'], 'Dishonored RHCP': ['217980'], 'The Witcher 3: Wild Hunt — Remastered': ['292030'],
}

def norm(s):
    s=unicodedata.normalize('NFKD',str(s)).casefold()
    return ''.join(c for c in s if c.isalnum())

LOOKUP={norm(k):v for k,v in CATALOG.items()}

def config():
    key=os.getenv('STEAM_API_KEY','').strip(); sid=os.getenv('STEAM_ID64','').strip(); owner=os.getenv('STEAM_OWNER_ID','').strip()
    return (key,sid,owner) if key and re.fullmatch(r'\d{17}',sid) and re.fullmatch(r'[1-9]\d*',owner) else None

def tables(c):
    c.execute('CREATE TABLE IF NOT EXISTS monitor_meta (account TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS monitor_apps (account TEXT, app TEXT, snapshot TEXT, PRIMARY KEY(account,app))')
    c.execute('CREATE TABLE IF NOT EXISTS monitor_events (account TEXT, app TEXT, ach TEXT, title TEXT, name TEXT, seen INTEGER, PRIMARY KEY(account,app,ach))')
    c.execute('CREATE TABLE IF NOT EXISTS monitor_runs (account TEXT, day TEXT, payload TEXT, PRIMARY KEY(account,day))')
    c.commit()

def meta(c, account):
    row=c.execute('SELECT payload FROM monitor_meta WHERE account=?',(account,)).fetchone()
    return json.loads(row[0]) if row else {}

def setmeta(c,account,m):
    c.execute('INSERT OR REPLACE INTO monitor_meta VALUES(?,?)',(account,json.dumps(m,ensure_ascii=False)))

def items_for(c,owner):
    row=c.execute('SELECT state FROM states WHERE uid=?',(owner,)).fetchone()
    if not row:return None
    return json.loads(row[0]).get('categories',{}).get('games',{}).get('items',[])

def choose(item,owned):
    g=item.get('game') or {}; app=str(g.get('appId') or '')
    if re.fullmatch(r'\d{1,10}',app):return app
    n=norm(item.get('name','')); ids=LOOKUP.get(n,[])
    if ids:return next((i for i in ids if i in owned),ids[0])
    matches=[a for a,v in owned.items() if norm(v.get('name',''))==n]
    return matches[0] if len(matches)==1 else ''

def next_daily(now):
    dt=datetime.fromtimestamp(now,MSK)
    return int((dt+timedelta(days=1)).replace(hour=9,minute=0,second=0,microsecond=0).timestamp())

def first_weekly(now):
    dt=datetime.fromtimestamp(now,MSK)
    return int((dt+timedelta(days=7)).replace(hour=10,minute=0,second=0,microsecond=0).timestamp())

def get_status(db_open,uid):
    cfg=config()
    if not cfg:return 200,{'ok':True,'configured':False,'items':[],'error':'Настрой три переменные Steam в BotHost.'}
    _,sid,owner=cfg
    if uid!=owner:return 403,{'ok':False,'error':'Мониторинг доступен только владельцу Steam.'}
    a=owner+':'+sid; c=db_open()
    try:
        tables(c); m=meta(c,a)
        rows=c.execute('SELECT day,payload FROM monitor_runs WHERE account=? ORDER BY day DESC LIMIT 7',(a,)).fetchall()
        return 200,{'ok':True,'configured':True,'last':m.get('last'), 'next':m.get('next'), 'report_due':m.get('report_due'), 'last_report':m.get('last_report'), 'report_error':m.get('report_error',''), 'items':m.get('items',[]),'error':m.get('error',''),'days':[{'day':d,**{k:v for k,v in json.loads(p).items() if k!='items'}} for d,p in rows]}
    finally:c.close()

def scan(db_open,steam_call,now,cfg,pause=time.sleep):
    key,sid,owner=cfg; account=owner+':'+sid; day=datetime.fromtimestamp(now,MSK).date().isoformat()
    c=db_open(); tables(c)
    try: items=items_for(c,owner); m=meta(c,account)
    finally:c.close()
    if items is None:
        # Do not initialize a blank collection or mark today completed before first synced state.
        return False
    try:
        raw=steam_call('IPlayerService/GetOwnedGames/v1/',key=key,steamid=sid,include_appinfo=1,include_played_free_games=1).get('response',{})
        if 'game_count' not in raw and 'games' not in raw:raise ValueError('library unavailable')
        owned={str(x['appid']):x for x in raw.get('games',[]) if 'appid' in x}; lib_ok=True
    except Exception:
        owned={};lib_ok=False
    targets=[(str(x.get('id','')),str(x.get('name',''))[:150],choose(x,owned)) for x in items if isinstance(x,dict)]
    results={}; statuses=[]
    for ident,title,app in targets:
        if not app:statuses.append({'name':title,'appid':'','status':'unlinked'});continue
        if app in results:continue
        if not lib_ok:results[app]={'status':'error'};continue
        if app not in owned:results[app]={'status':'not_visible'};continue
        hours=round(max(0,owned[app].get('playtime_forever',0))/60,2)
        try:
            player=steam_call('ISteamUserStats/GetPlayerAchievements/v1/',key=key,steamid=sid,appid=app,l='russian').get('playerstats',{})
            ach=player.get('achievements')
            if not player.get('success') or not isinstance(ach,list):raise ValueError('achievements unavailable')
            details=[{'key':str(x.get('apiname',''))[:150],'name':str(x.get('name') or x.get('apiname',''))[:180],'done':x.get('achieved')==1} for x in ach if x.get('apiname')]
            results[app]={'status':'ok' if details else 'no_achievements','hours':hours,'achievements':details,'total':len(details),'earned':sum(x['done'] for x in details)}
        except Exception:
            results[app]={'status':'hours_only','hours':hours}
        pause(.15)
    # Persist observations and merge only Steam fields into latest state under one transaction.
    c=db_open();tables(c)
    try:
        c.execute('BEGIN IMMEDIATE'); row=c.execute('SELECT rev,state FROM states WHERE uid=?',(owner,)).fetchone()
        current=json.loads(row[1]) if row else None
        live=current.get('categories',{}).get('games',{}).get('items',[]) if current else []
        live_by_id={str(x.get('id','')):x for x in live if isinstance(x,dict)}
        title_by_app={}; changes=0; changed=False
        for ident,title,app in targets:
            if not app:continue
            r=results[app]; statuses.append({'name':title,'appid':app,**{k:v for k,v in r.items() if k!='achievements'}})
            item=live_by_id.get(ident)
            if not item or choose(item,owned)!=app:continue
            title_by_app.setdefault(app,title)
            g=item.get('game')
            if not isinstance(g,dict):g={};item['game']=g
            before=dict(g)
            if not g.get('appId'):g['appId']=app
            if 'hours' in r:g['hours']=r['hours']
            if r['status']=='ok':
                g.update(total=r['total'],earned=r['earned'],achievements=r['achievements'][:1000])
                if any(g.get(k)!=before.get(k) for k in ('appId','hours','total','earned','achievements')) or not g.get('steamAt'):g['steamAt']=now*1000
            changed|=g!=before
        for app,r in results.items():
            if r['status']!='ok' or app not in title_by_app:continue
            old=c.execute('SELECT snapshot FROM monitor_apps WHERE account=? AND app=?',(account,app)).fetchone()
            oldkeys={a['key'] for a in json.loads(old[0]).get('achievements',[]) if a['done']} if old else set()
            for ach in r['achievements']:
                if not ach['done']:continue
                seen=now if old and ach['key'] not in oldkeys else 0
                cur=c.execute('INSERT OR IGNORE INTO monitor_events VALUES(?,?,?,?,?,?)',(account,app,ach['key'],title_by_app[app],ach['name'],seen))
                if seen and cur.rowcount:changes+=1
            c.execute('INSERT OR REPLACE INTO monitor_apps VALUES(?,?,?)',(account,app,json.dumps(r,ensure_ascii=False)))
        save_error=''
        if changed and row:
            raw=json.dumps(current,ensure_ascii=False,separators=(',',':'))
            if len(raw.encode())<=2_000_000:
                rev=row[0];c.execute('INSERT OR REPLACE INTO backups VALUES(?,?,?)',(owner,rev,row[1]));c.execute('DELETE FROM backups WHERE uid=? AND rev NOT IN (SELECT rev FROM backups WHERE uid=? ORDER BY rev DESC LIMIT 3)',(owner,owner));c.execute('UPDATE states SET rev=?,state=? WHERE uid=?',(rev+1,raw,owner))
            else:
                save_error='Коллекция превысила 2 МБ: результаты проверок сохранены, но карточки не обновлены.'
                LOG.warning('Steam monitor: state exceeds 2 MB; observations saved separately')
        stat={'time':now,'checked':len(results),'ok_count':sum(r['status']=='ok' for r in results.values()),'hours_only':sum(r['status'] in ('hours_only','no_achievements') for r in results.values()),'unavailable':sum(r['status'] in ('error','not_visible') for r in results.values()),'unlinked':sum(not a for _,_,a in targets),'new':changes,'library_ok':lib_ok}
        m=meta(c,account);m.update(last=now,next=next_daily(now),items=statuses,error=save_error or ('' if lib_ok else 'Steam не вернул библиотеку. Проверь ключ и приватность.'))
        if not m.get('report_due'):m['report_due']=first_weekly(now);m['report_since']=now
        setmeta(c,account,m);c.execute('INSERT OR REPLACE INTO monitor_runs VALUES(?,?,?)',(account,day,json.dumps(stat)))
        c.execute('DELETE FROM monitor_runs WHERE account=? AND day NOT IN (SELECT day FROM monitor_runs WHERE account=? ORDER BY day DESC LIMIT 90)',(account,account));c.commit()
        LOG.info('Steam daily check: %s games, %s with achievements, %s new',stat['checked'],stat['ok_count'],changes)
        return True
    finally:c.close()

def send_report(db_open,telegram,now,cfg):
    _,sid,owner=cfg; account=owner+':'+sid;c=db_open();tables(c)
    try:
        m=meta(c,account);due=m.get('report_due',0)
        if not due or now<due or now<m.get('retry_report',0):return False
        since=m.get('report_since',0)
        rows=c.execute('SELECT title,COUNT(*) FROM monitor_events WHERE account=? AND seen>? AND seen<=? GROUP BY app,title ORDER BY COUNT(*) DESC',(account,since,now)).fetchall()
        start_day=datetime.fromtimestamp(since,MSK).date().isoformat(); end_day=datetime.fromtimestamp(now,MSK).date().isoformat()
        runs=[json.loads(r[0]) for r in c.execute('SELECT payload FROM monitor_runs WHERE account=? AND day>=? AND day<=?',(account,start_day,end_day))]
        runs=[r for r in runs if since<r.get('time',0)<=now]
        total=sum(n for _,n in rows); latest=m.get('items',[]); unique={x['appid']:x for x in latest if x.get('appid')}; good=sum(x['status']=='ok' for x in unique.values()); partial=sum(x['status'] in ('hours_only','no_achievements') for x in unique.values()); missed=sum(x['status'] in ('error','not_visible') for x in unique.values()); unlinked=sum(not x.get('appid') for x in latest)
        lines=['🏆 Fortune Hub · отчёт Steam',f'Проверок: {len(runs)} · новых достижений: +{total}',f'Последняя проверка: {good} игр с достижениями, {partial} только часы, {missed} недоступно.' ]
        if unlinked:lines.append(f'Без AppID: {unlinked}.')
        if rows:
            lines.extend(f'• {title}: +{n}' for title,n in rows[:8])
            if len(rows)>8:lines.append(f'И ещё {len(rows)-8} игр.')
        elif good:lines.append('Новых подтверждённых достижений нет.')
        else:lines.append('Не удалось подтвердить достижения; проверь подключение Steam.')
        if any(not r.get('library_ok') or r.get('unavailable') or r.get('hours_only') for r in runs):lines.append('Часть данных могла быть недоступна.')
        try:telegram('sendMessage',{'chat_id':int(owner),'text':'\n'.join(lines)})
        except Exception:
            m['report_error']='Не удалось отправить отчёт. Следующая попытка позже.';m['retry_report']=now+900;setmeta(c,account,m);c.commit();return False
        m['last_report']=now;m['report_since']=now;m['report_due']=first_weekly(now);m['report_error']='';m.pop('retry_report',None);setmeta(c,account,m);c.commit();return True
    finally:c.close()

def tick(db_open,steam_call,telegram,now=None):
    cfg=config()
    if not cfg:return
    now=int(time.time() if now is None else now);_,sid,owner=cfg;a=owner+':'+sid
    with LOCK:
        c=db_open();tables(c)
        try:m=meta(c,a)
        finally:c.close()
        if now>=m.get('next',0):scan(db_open,steam_call,now,cfg)
        send_report(db_open,telegram,now,cfg)

def loop(db_open,steam_call,telegram):
    LOG.info('Steam monitor ready: daily 09:00 MSK; report every 7 days')
    while True:
        try:tick(db_open,steam_call,telegram)
        except Exception as e:LOG.warning('Steam monitor: %s',type(e).__name__)
        time.sleep(60)
