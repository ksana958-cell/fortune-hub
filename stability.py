"""4.4.2 additive event registry. Evidence only; no XP. Transaction owned by caller."""
import json, time, math, os

def tables(c):
    c.execute('CREATE TABLE IF NOT EXISTS f442_events(uid TEXT NOT NULL, kind TEXT NOT NULL, subject TEXT NOT NULL, milestone TEXT NOT NULL, source TEXT NOT NULL, historical INTEGER NOT NULL, observed INTEGER NOT NULL, occurred INTEGER, payload TEXT NOT NULL, PRIMARY KEY(uid,kind,subject,milestone))')
    c.execute('CREATE INDEX IF NOT EXISTS f442_events_recent ON f442_events(uid,observed DESC)')
    c.execute('CREATE TABLE IF NOT EXISTS f442_baseline(uid TEXT PRIMARY KEY, created INTEGER NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS f442_highwater(uid TEXT, kind TEXT, subject TEXT, value INTEGER NOT NULL, PRIMARY KEY(uid,kind,subject))')
    c.execute('CREATE TABLE IF NOT EXISTS f442_diagnostics(uid TEXT, provider TEXT, checked INTEGER, ok INTEGER, message TEXT, PRIMARY KEY(uid,provider))')

def add(c,uid,kind,subject,milestone,source,historical,payload=None,occurred=None,observed=None):
    return c.execute('INSERT OR IGNORE INTO f442_events VALUES(?,?,?,?,?,?,?,?,?)',(uid,kind,subject,str(milestone),source,int(historical),int(time.time()) if observed is None else int(observed),occurred,json.dumps(payload or {},ensure_ascii=False,separators=(',',':')))).rowcount

def high(c,uid,kind,subject,n,source,historical,payload):
    row=c.execute('SELECT value FROM f442_highwater WHERE uid=? AND kind=? AND subject=?',(uid,kind,subject)).fetchone();old=row[0] if row else 0
    if n<=old:return
    add(c,uid,kind,subject,n,source,historical,{**payload,'from':old,'to':n,'delta':n-old})
    c.execute('INSERT OR REPLACE INTO f442_highwater VALUES(?,?,?,?)',(uid,kind,subject,n))

def observe_state(c,uid,state,source='manual',historical=False):
    tables(c)
    first=c.execute('INSERT OR IGNORE INTO f442_baseline VALUES(?,?)',(uid,int(time.time()))).rowcount
    historical=bool(first or historical)
    for cat,group in state['categories'].items():
        if cat not in ('games','anime','series'):continue
        for x in group['items']:
            if (x.get('library') or {}).get('deleted'):continue
            ax=x.get('anixart') or {}; subject=cat+':'+x['id']; origin='anixart' if ax.get('status')=='completed' else source
            # Imported records describe status, not individual episode history.
            hist=historical or source=='csv' or (source=='manual' and ax.get('status')=='completed')
            info={'cat':cat,'name':x['name']}
            if x.get('status')=='done' or ax.get('status')=='completed':
                add(c,uid,'work_completed',subject,'once',origin,hist,info)
            if cat=='games':
                g=x.get('game') or {}
                if type(g.get('story')) in (int,float) and g['story']==100:add(c,uid,'story_completed',subject,'once','manual',historical,info)
                # Manual aggregate is not interchangeable with actual Steam trophy IDs.
                if not g.get('appId') and type(g.get('total')) is int and g['total']>0 and g.get('earned')==g['total']:add(c,uid,'manual_goal',subject,'once','manual',historical,info)
            else:
                for season in (x.get('watch') or {}).get('seasons',[]):
                    if not isinstance(season,dict) or not isinstance(season.get('id'),str):continue
                    seen=season.get('seen',0);total=season.get('total',0);sid=subject+':'+season['id']
                    if type(seen) is not int or seen<0 or seen>10000 or type(total) is not int or total<0 or (total and seen>total):continue
                    high(c,uid,'episodes',sid,seen,'manual',historical,info)
                    if total and seen==total:add(c,uid,'season_completed',sid,'once','manual',historical,info)
                watch=x.get('watch') or {}
                seen_by_id={s.get('id'):s.get('seen',0) for s in watch.get('seasons',[]) if isinstance(s,dict)}
                for moment in watch.get('moments',[]):
                    if isinstance(moment,dict) and isinstance(moment.get('id'),str) and type(moment.get('episode')) is int and moment['episode']>0 and type(seen_by_id.get(moment.get('season'))) is int and seen_by_id[moment['season']]>=moment['episode']:
                        add(c,uid,'moment',subject,moment['id'],'manual',historical,{'name':x['name'],'moment':moment.get('name','')})
    for r in state['ratings']:
        add(c,uid,'rated',r['category']+':'+(r.get('itemId') or r['id']),'once','manual',historical,{'name':r['name']})

def observe_steam(c,account,app,snap,old,baseline=False,observed=None):
    tables(c); uid=account.split(':',1)[0]; subject=account+':'+app
    rows=snap.get('achievements');total=snap.get('total');earned=snap.get('earned')
    if not valid_steam(snap) or not total:return
    first=baseline or not valid_steam(old) or not old.get('total')
    for a in rows:
        if a['done']:
            stamp=a.get('unlocktime');occurred=stamp if type(stamp) is int and 0<stamp<=time.time()+60 else None
            add(c,uid,'steam_achievement',subject,a['key'],'steam',first,{'appid':app,'name':a.get('name','')},occurred,observed)
    if earned==total and snap.get('schema_total') in (None,total):add(c,uid,'steam_perfect',subject,'once','steam',first,{'appid':app,'total':total},observed=observed)

def valid_steam(s):
    total=s.get('total');earned=s.get('earned');a=s.get('achievements')
    return type(total) is int and 0<=total<=100000 and type(earned) is int and 0<=earned<=total and isinstance(a,list) and len(a)==total and all(isinstance(x,dict) and isinstance(x.get('key'),str) and x['key'] and type(x.get('done')) is bool for x in a) and len({x['key'] for x in a})==total and sum(x['done'] for x in a)==earned

def validate_progress(state,old=None):
    def number(v,maxval,integer=False):return type(v) in ((int,) if integer else (int,float)) and math.isfinite(v) and 0<=v<=maxval
    before={(cat,x['id']):x for cat,g in (old or {}).get('categories',{}).items() for x in g['items']}
    for cat,g in state['categories'].items():
        for x in g['items']:
            p=before.get((cat,x['id']),{})
            game=x.get('game') or {};watch=x.get('watch') or {}
            # Unchanged legacy fields are not a blocker for unrelated writes.
            if game!=p.get('game') and game:
                for k,lim,integer in [('hours',100000,False),('story',100,False),('total',100000,True),('earned',100000,True)]:
                    if k in game and not number(game[k],lim,integer):raise ValueError('Некорректный игровой прогресс: '+k)
                if game.get('earned',0)>game.get('total',0):raise ValueError('Получено больше достижений, чем существует')
            if watch!=p.get('watch') and watch:
                ids=set();totals={}
                for s in watch.get('seasons',[]):
                    i=s.get('id');n=s.get('seen',0);t=s.get('total',0)
                    if not isinstance(i,str) or not i or i in ids or not number(n,10000,True) or not number(t,10000,True) or (t and n>t):raise ValueError('Некорректный сезон или число серий')
                    eps=s.get("episodes",[])
                    if not isinstance(eps,list) or len(eps)>10000 or any(not number(e,t or 10000,True) or e<1 for e in eps) or len(set(eps))!=len(eps):raise ValueError("Некорректные номера отдельных серий")
                    ids.add(i);totals[i]=t
                moments=set()
                for m in watch.get('moments',[]):
                    i=m.get('id');s=m.get('season');n=m.get('episode')
                    if not isinstance(i,str) or not i or i in moments or s not in ids or not number(n,10000,True) or n<1 or (totals[s] and n>totals[s]):raise ValueError('Некорректный особый момент')
                    moments.add(i)

def migrate(c):
    import storage
    tables(c)
    for (uid,) in c.execute('SELECT uid FROM f42_users').fetchall():
        if not c.execute('SELECT 1 FROM f442_baseline WHERE uid=?',(uid,)).fetchone():observe_state(c,uid,storage.read_state(c,uid)[1],historical=True)
    # only first migration; do not reclassify newer observations
    c.execute('CREATE TABLE IF NOT EXISTS f442_version(version INTEGER PRIMARY KEY)')
    if c.execute('INSERT OR IGNORE INTO f442_version VALUES(442)').rowcount:
        for account,app,p in c.execute('SELECT account,app,payload FROM f42_steam').fetchall():observe_steam(c,account,app,json.loads(p),{},True)
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='monitor_apps'").fetchone():
            for account,app,p in c.execute('SELECT account,app,snapshot FROM monitor_apps').fetchall():observe_steam(c,account,app,json.loads(p),{},True)

def note(c,uid,provider,status,message):
    tables(c);c.execute('INSERT OR REPLACE INTO f442_diagnostics VALUES(?,?,?,?,?)',(uid,provider,int(time.time()),int(status==200),str(message)[:200]))

def summary(c,uid):
    import storage
    account=storage.account_for(uid)
    if not account:return None
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='f421_library'").fetchone():return None
    rows=c.execute('SELECT l.app,l.minutes,l.status,l.schema_total,s.payload FROM f421_library l LEFT JOIN f42_steam s ON s.account=l.account AND s.app=l.app WHERE l.account=? AND l.visible=1',(account,)).fetchall();earned=perfect=known=0
    for app,_,status,schema,payload in rows:
        s=json.loads(payload) if payload else storage.steam_snapshot(c,account,app)[0]
        if valid_steam(s):known+=int(s['total']>0);earned+=s['earned'];perfect+=int(storage.steam_perfect(s) and not (status=='schema_only' and schema and schema!=s['total']))
    return {'games':len(rows),'known':known,'earned':earned,'perfect':perfect,'hours':round(sum(r[1] for r in rows)/60,2)}

def action(db,uid,req):
    import storage,anime_watch,steam_library,advancement
    c=db()
    try:
        tables(c);c.commit();op=req.get('action')
        if op=='events':
            page=req.get('page',0);page=page if type(page) is int and 0<=page<=100000 else 0
            rows=c.execute('SELECT kind,subject,milestone,source,historical,observed,occurred,payload FROM f442_events WHERE uid=? ORDER BY observed DESC,kind,subject,milestone LIMIT 50 OFFSET ?',(uid,page*50)).fetchall()
            return 200,{'ok':True,'events':[dict(kind=r[0],subject=r[1],milestone=r[2],source=r[3],historical=bool(r[4]),observed=r[5],occurred=r[6],payload=json.loads(r[7])) for r in rows],'total':c.execute('SELECT COUNT(*) FROM f442_events WHERE uid=?',(uid,)).fetchone()[0],'xp_enabled':bool(advancement.activated(c,uid)) and os.getenv('RPG_ENABLED','1')!='0'}
        if op!='status':return 400,{'ok':False,'error':'Неизвестная операция'}
        env=lambda k:bool(os.getenv(k,'').strip());configured={'steam':all(env(k) for k in ('STEAM_API_KEY','STEAM_ID64','STEAM_OWNER_ID')) and storage.account_for(uid) is not None,'anixart':anime_watch.allowed(uid) and anime_watch.permitted(),'shikimori':True,'tmdb':env('TMDB_API_KEY') or env('TMDB_READ_TOKEN'),'kinopoisk':env('KINOPOISK_API_KEY'),'imdb':env('OMDB_API_KEY') or env('TMDB_API_KEY') or env('TMDB_READ_TOKEN'),'animelib':os.getenv('ANIMELIB_METADATA')=='1'}
        observed={p:{'checked':t,'ok':bool(ok),'message':m} for p,t,ok,m in c.execute('SELECT provider,checked,ok,message FROM f442_diagnostics WHERE uid=?',(uid,))}
        account=storage.account_for(uid)
        if account and c.execute("SELECT 1 FROM sqlite_master WHERE name='f421_library_meta'").fetchone():
            m=steam_library.meta(c,account);observed['steam']={'checked':m.get('last'),'ok':not bool(m.get('error') or m.get('stats_error')) if m.get('last') else None,'message':m.get('error') or m.get('stats_error') or 'Последний импорт библиотеки'}
        if anime_watch.allowed(uid) and c.execute("SELECT 1 FROM sqlite_master WHERE name='f431_anime_config'").fetchone():
            cfg=anime_watch.config(c,uid);observed['anixart']={'checked':cfg.get('last_import'),'ok':None,'message':'CSV импортирован; API отдельно не подтверждён' if cfg.get('last_import') else 'Нет импорта'}
            row=c.execute("SELECT at,kind,payload FROM f431_anime_runs WHERE uid=? AND kind IN ('api','probe','error') ORDER BY seq DESC LIMIT 1",(uid,)).fetchone()
            if row:
                v=json.loads(row[2]);observed['anixart']={'checked':row[0],'ok':row[1]=='api' or row[1]=='probe' and v.get('ok') is True,'message':v.get('error') or ('Списки API получены' if row[1]=='api' else 'Последняя диагностика API')}
        return 200,{'ok':True,'providers':{p:{'configured':v,**observed.get(p,{})} for p,v in configured.items()},'steam':summary(c,uid),'xp_enabled':bool(advancement.activated(c,uid)) and os.getenv('RPG_ENABLED','1')!='0'}
    finally:c.close()
