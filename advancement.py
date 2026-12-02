"""4.5: additive, opt-in RPG ledger. All mutations run in caller's SQLite transaction."""
import hashlib,json,math,time,re,unicodedata,uuid,os
from collections import defaultdict
import studio
RULE=1
CATS=('games','anime','series')
SLOTS=('head','body','hand','back','aura','pet','background','frame')
RARITIES=('common','uncommon','rare','epic','legendary','mythic')
def dump(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(v):return hashlib.sha256(dump(v).encode()).hexdigest()
def now():return int(time.time())
def norm(v):return ' '.join(unicodedata.normalize('NFKC',str(v)).casefold().split())
def level(x):return math.isqrt(1+max(0,x)//50)
def perfect_bonus(n):return ( (25+min(175,2*n))*min(n,10)+5)//10 if n>0 else 0
def tables(c):
    studio.tables(c)
    # No executescript: it would commit the caller's transaction.
    for sql in [
      'CREATE TABLE IF NOT EXISTS r45_profile(uid TEXT PRIMARY KEY, activated INTEGER NOT NULL, title TEXT NOT NULL DEFAULT \'\', settings TEXT NOT NULL DEFAULT \'{}\', loadout TEXT NOT NULL DEFAULT \'{}\', presets TEXT NOT NULL DEFAULT \'{}\', showcase TEXT NOT NULL DEFAULT \'[]\')',
      'CREATE TABLE IF NOT EXISTS r45_entities(uid TEXT, subject TEXT, cat TEXT, name TEXT, PRIMARY KEY(uid,subject))',
      'CREATE TABLE IF NOT EXISTS r45_aliases(uid TEXT, source TEXT, sid TEXT, subject TEXT, PRIMARY KEY(uid,source,sid))',
      'CREATE TABLE IF NOT EXISTS r45_names(uid TEXT, cat TEXT, name TEXT, subject TEXT, PRIMARY KEY(uid,cat,name,subject))',
      'CREATE TABLE IF NOT EXISTS r45_review(uid TEXT, cat TEXT, item TEXT, name TEXT, candidates TEXT, PRIMARY KEY(uid,cat,item))',
      'CREATE TABLE IF NOT EXISTS r45_audit(seq INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT, at INTEGER, action TEXT, payload TEXT)',
      'CREATE TABLE IF NOT EXISTS r45_seasons(uid TEXT, subject TEXT, alias TEXT, canonical TEXT, PRIMARY KEY(uid,subject,alias))',
      'CREATE TABLE IF NOT EXISTS r45_xp(uid TEXT, kind TEXT, subject TEXT, milestone TEXT, cat TEXT, xp INTEGER, historical INTEGER, source TEXT, at INTEGER, occurred INTEGER, rule INTEGER, PRIMARY KEY(uid,kind,subject,milestone))',
      'CREATE TABLE IF NOT EXISTS r45_wallet(uid TEXT, tx TEXT, currency TEXT, delta INTEGER, at INTEGER, reason TEXT, PRIMARY KEY(uid,tx,currency))',
      'CREATE TABLE IF NOT EXISTS r45_awards(uid TEXT, award TEXT, at INTEGER, historical INTEGER, rule INTEGER, PRIMARY KEY(uid,award))',
      'CREATE TABLE IF NOT EXISTS r45_inventory(uid TEXT, item TEXT, at INTEGER, origin TEXT, PRIMARY KEY(uid,item))',
      'CREATE TABLE IF NOT EXISTS r45_quests(uid TEXT, id TEXT, kind TEXT, target INTEGER, subjects TEXT, start INTEGER, baseline TEXT, reward INTEGER, status TEXT, name TEXT, PRIMARY KEY(uid,id))',
      'CREATE INDEX IF NOT EXISTS r45_xp_subject ON r45_xp(uid,kind,subject)',
      'CREATE INDEX IF NOT EXISTS r45_xp_at ON r45_xp(uid,at)',
      'CREATE TABLE IF NOT EXISTS r45_redirects(uid TEXT, old TEXT, root TEXT, PRIMARY KEY(uid,old))',
      'CREATE TABLE IF NOT EXISTS r45_voids(uid TEXT, kind TEXT, subject TEXT, milestone TEXT, at INTEGER, reason TEXT, PRIMARY KEY(uid,kind,subject,milestone))',
      'CREATE TABLE IF NOT EXISTS r45_perfect(uid TEXT, subject TEXT, app TEXT, schema_hash TEXT, keys TEXT, checked INTEGER, PRIMARY KEY(uid,subject))',
    ]:c.execute(sql)
    c.execute('CREATE VIEW IF NOT EXISTS r45_effective AS SELECT x.uid,x.kind,COALESCE(d.root,x.subject) AS subject,x.milestone,x.cat,x.xp,x.historical,x.source,x.at,x.occurred,x.rule FROM r45_xp x LEFT JOIN r45_redirects d ON d.uid=x.uid AND d.old=x.subject WHERE NOT EXISTS (SELECT 1 FROM r45_voids v WHERE v.uid=x.uid AND v.kind=x.kind AND v.subject=x.subject AND v.milestone=x.milestone)')
def activated(c,uid):return c.execute('SELECT activated FROM r45_profile WHERE uid=?',(uid,)).fetchone()
def audit(c,uid,action,payload):c.execute('INSERT INTO r45_audit(uid,at,action,payload) VALUES(?,?,?,?)',(uid,now(),action,dump(payload)))
def alias(c,uid,source,sid):
    row=c.execute('SELECT subject FROM r45_aliases WHERE uid=? AND source=? AND sid=?',(uid,source,sid)).fetchone();return row[0] if row else None
def strong_keys(cat,x):
    m=(x.get('library') or {}).get('meta') or {}; a=x.get('anixart') or {}; g=x.get('game') or {}; keys=[]
    app=str(g.get('appId') or '')
    if cat=='games' and app.isdigit():keys.append(('steam',app))
    if cat=='anime':
        if a.get('external_id'):keys.append(('anixart',str(a['external_id'])))
        for k in [a.get('key')]+list(a.get('prior_keys') or []):
            if isinstance(k,str) and re.fullmatch('[a-f0-9]{64}',k):keys.append(('anixart_csv',k))
    src=m.get('source'); mid=m.get('id'); allowed={'games':('steam',),'anime':('shikimori','animelib'),'series':('tmdb','kinopoisk','imdb')}[cat]
    if src in allowed and isinstance(mid,str) and mid:keys.append((src,mid))
    return list(dict.fromkeys(keys))
def entity(c,uid,cat,x):
    ident=str(x['id']); name=str(x['name']); local=(cat,ident); strong=strong_keys(cat,x); keys=[local]+strong
    found={a for p,k in keys if (a:=alias(c,uid,p,k))}
    candidates={r[0] for r in c.execute('SELECT subject FROM r45_names WHERE uid=? AND cat=? AND name=?',(uid,cat,norm(name)))}
    # A name alone is never automatic proof. Known strong IDs with distinct IDs of same provider may be separate seasons.
    if not found and candidates:
        distinct=bool(strong) and all(any(c.execute('SELECT 1 FROM r45_aliases WHERE uid=? AND subject=? AND source=? AND sid<>?',(uid,q,p,k)).fetchone() for p,k in strong) for q in candidates)
        if not distinct:found=set() # leave pending below
        else:candidates=set()
    if len(found)==1 and strong:
        existing=next(iter(found))
        # Never attach a second incompatible external ID to the same entity silently.
        if any(p!='anixart_csv' and c.execute('SELECT 1 FROM r45_aliases WHERE uid=? AND subject=? AND source=? AND sid<>?',(uid,existing,p,k)).fetchone() for p,k in strong):
            c.execute('INSERT OR REPLACE INTO r45_review VALUES(?,?,?,?,?)',(uid,cat,ident,name,dump([])));return None
    if len(found)>1 or (not found and candidates):
        c.execute('INSERT OR REPLACE INTO r45_review VALUES(?,?,?,?,?)',(uid,cat,ident,name,dump(sorted(found|candidates))));return None
    subject=next(iter(found),None)
    if not subject:
        subject='work:'+uuid.uuid4().hex;c.execute('INSERT INTO r45_entities VALUES(?,?,?,?)',(uid,subject,cat,name))
    for p,k in keys:c.execute('INSERT OR IGNORE INTO r45_aliases VALUES(?,?,?,?)',(uid,p,k,subject))
    c.execute('INSERT OR IGNORE INTO r45_names VALUES(?,?,?,?)',(uid,cat,norm(name),subject));c.execute('DELETE FROM r45_review WHERE uid=? AND cat=? AND item=?',(uid,cat,ident));return subject

def merge_entities(c,uid,target,other):
    if target==other:return
    aa=c.execute('SELECT cat FROM r45_entities WHERE uid=? AND subject=?',(uid,target)).fetchone();bb=c.execute('SELECT cat FROM r45_entities WHERE uid=? AND subject=?',(uid,other)).fetchone()
    if not aa or aa!=bb:raise ValueError('Нельзя объединить разные категории')
    providers={'steam','anixart','shikimori','animelib','tmdb','kinopoisk','imdb'}
    for provider in providers:
        a={r[0] for r in c.execute('SELECT sid FROM r45_aliases WHERE uid=? AND subject=? AND source=?',(uid,target,provider))};b={r[0] for r in c.execute('SELECT sid FROM r45_aliases WHERE uid=? AND subject=? AND source=?',(uid,other,provider))}
        if a and b and a!=b:raise ValueError('Разные ID одного каталога. Слияние запрещено, чтобы не смешать сезоны.')
    # Cannot infer correspondence between differently named seasons. Preserve both until a human fixes the mapping.
    a={r[0] for r in c.execute('SELECT canonical FROM r45_seasons WHERE uid=? AND subject=?',(uid,target))};b={r[0] for r in c.execute('SELECT canonical FROM r45_seasons WHERE uid=? AND subject=?',(uid,other))}
    if a and b and a!=b:raise ValueError('Сначала сопоставь названия/номера сезонов; неоднозначное слияние запрещено')
    for sa,ca in c.execute('SELECT alias,canonical FROM r45_seasons WHERE uid=? AND subject=?',(uid,other)).fetchall():
        old=c.execute('SELECT canonical FROM r45_seasons WHERE uid=? AND subject=? AND alias=?',(uid,target,sa)).fetchone()
        if old and old[0]!=ca:raise ValueError('Конфликт сезонов')
        c.execute('INSERT OR IGNORE INTO r45_seasons VALUES(?,?,?,?)',(uid,target,sa,ca))
    c.execute('UPDATE r45_aliases SET subject=? WHERE uid=? AND subject=?',(target,uid,other))
    for cat,name in c.execute('SELECT cat,name FROM r45_names WHERE uid=? AND subject=?',(uid,other)).fetchall():c.execute('INSERT OR IGNORE INTO r45_names VALUES(?,?,?,?)',(uid,cat,name,target))
    c.execute('DELETE FROM r45_names WHERE uid=? AND subject=?',(uid,other))
    c.execute('UPDATE r45_redirects SET root=? WHERE uid=? AND root=?',(target,uid,other));c.execute('INSERT INTO r45_redirects VALUES(?,?,?)',(uid,other,target))
    # Duplicate original ledger rows remain intact. Append a separate compensating record.
    seen=set();voided=0
    rows=c.execute('SELECT x.kind,x.subject,x.milestone,x.xp FROM r45_xp x LEFT JOIN r45_redirects d ON d.uid=x.uid AND d.old=x.subject WHERE x.uid=? AND COALESCE(d.root,x.subject)=? AND NOT EXISTS (SELECT 1 FROM r45_voids v WHERE v.uid=x.uid AND v.kind=x.kind AND v.subject=x.subject AND v.milestone=x.milestone) ORDER BY x.historical DESC,x.at,x.subject',(uid,target)).fetchall()
    for kind,subject,milestone,xp in rows:
        key=(kind,milestone)
        if key in seen:
            c.execute('INSERT OR IGNORE INTO r45_voids VALUES(?,?,?,?,?,?)',(uid,kind,subject,milestone,now(),'canonical_merge'));voided+=xp
        seen.add(key)
    audit(c,uid,'merge_identity',{'root':target,'merged':other,'voided_xp':voided})
    reconcile_wallet(c,uid)

def grant(c,uid,kind,subject,milestone,cat,xp,historical,source,occurred=None):
    # A logical event is permanent even when a canonical identity is later merged.
    if c.execute('SELECT 1 FROM r45_xp x LEFT JOIN r45_redirects d ON d.uid=x.uid AND d.old=x.subject WHERE x.uid=? AND x.kind=? AND COALESCE(d.root,x.subject)=? AND x.milestone=?',(uid,kind,subject,str(milestone))).fetchone():return 0
    n=c.execute('INSERT OR IGNORE INTO r45_xp VALUES(?,?,?,?,?,?,?,?,?,?,?)',(uid,kind,subject,str(milestone),cat,xp,int(historical),source,now(),occurred,RULE)).rowcount
    if n:studio.on_grant(c,uid,kind,subject,milestone,historical)
    return n

def reconcile_wallet(c,uid):
    for historical,rate,cap in [(0,10,None),(1,50,800)]:
        xp=c.execute('SELECT COALESCE(SUM(xp),0) FROM r45_effective WHERE uid=? AND historical=?',(uid,historical)).fetchone()[0]
        want=max(0,xp//rate);want=min(want,cap) if cap else want;reason='legacy_xp' if historical else 'new_xp'
        got=c.execute('SELECT COALESCE(SUM(delta),0) FROM r45_wallet WHERE uid=? AND currency=\'FC\' AND reason=?',(uid,reason)).fetchone()[0]
        if want!=got:c.execute('INSERT INTO r45_wallet VALUES(?,?,?,?,?,?)',(uid,reason+':'+uuid.uuid4().hex,'FC',want-got,now(),reason))
def wallet_net(c,uid,currency):return c.execute('SELECT COALESCE(SUM(delta),0) FROM r45_wallet WHERE uid=? AND currency=?',(uid,currency)).fetchone()[0]
def balance(c,uid,currency):return max(0,wallet_net(c,uid,currency))
def season_key(c,uid,subject,s):
    ident=s.get('id'); name=norm(s.get('name','')); m=re.fullmatch(r'catalog-season-(\d+)',str(ident)) or re.fullmatch(r'(?:сезон|season)\s*(\d+)',name)
    key='season:'+str(int(m[1])) if m else 'named:'+name
    if not name and not m:return None
    old=c.execute('SELECT canonical FROM r45_seasons WHERE uid=? AND subject=? AND alias=?',(uid,subject,ident)).fetchone()
    known=c.execute('SELECT canonical FROM r45_seasons WHERE uid=? AND subject=? AND alias=?',(uid,subject,'name:'+name)).fetchone() if name else None
    if old:key=old[0]
    elif known:
        if m and known[0]!=key:return None
        key=known[0]
    if known and known[0]!=key:return None
    c.execute('INSERT OR IGNORE INTO r45_seasons VALUES(?,?,?,?)',(uid,subject,ident,key))
    if name:c.execute('INSERT OR IGNORE INTO r45_seasons VALUES(?,?,?,?)',(uid,subject,'name:'+name,key))
    return key

def observe_state(c,uid,state,source='manual',historical=False,force=False):
    if not force and (not activated(c,uid) or os.getenv('RPG_ENABLED','1')=='0'):return
    hist=bool(historical or source in ('csv','api','restore')) # Anixart lacks occurrence timestamps
    for cat in CATS:
        for x in state['categories'][cat]['items']:
            if (x.get('library') or {}).get('deleted') and not force:continue
            subject=entity(c,uid,cat,x)
            if not subject:continue
            if cat=='games':
                if (x.get('game') or {}).get('story')==100:grant(c,uid,'story',subject,'once',cat,100,hist,source)
                continue
            completed=x.get('status')=='done' or (x.get('anixart') or {}).get('status')=='completed'
            ax=(x.get('anixart') or {}).get('status')=='completed'
            if completed:grant(c,uid,'completed',subject,'once',cat,100,hist or ax,'csv_or_anixart' if ax else source)
            seenkeys=set()
            for s in (x.get('watch') or {}).get('seasons',[]):
                sk=season_key(c,uid,subject,s);n=s.get('seen',0);total=s.get('total',0)
                if not sk or sk in seenkeys or type(n)is not int or not 0<=n<=10000 or type(total)is not int or not 0<=total<=10000 or total and n>total:continue
                seenkeys.add(sk)
                # Legacy 'seen' explicitly means consecutive episodes 1..n. Sparse marks are optional and separate.
                eps=set(range(1,n+1));eps.update(e for e in s.get('episodes',[]) if type(e)is int and 1<=e<=(total or 10000))
                # Only first-time observations. Avoid one SELECT per existing episode on every sync.
                old={r[0] for r in c.execute('SELECT milestone FROM r45_effective WHERE uid=? AND kind=\'episode\' AND subject=? AND substr(milestone,1,?)=?',(uid,subject,len(sk)+1,sk+':'))}
                for e in sorted(eps):
                    mark=f'{sk}:{e}'
                    if mark not in old:grant(c,uid,'episode',subject,mark,cat,5 if cat=='anime' else 10,hist,source)
                if cat=='series' and total and len(eps)==total:grant(c,uid,'season',subject,sk,cat,40,hist,source)
    if not force:finish(c,uid,hist)

def strict_perfect(s):
    import stability
    a=s.get('achievements') or []; keys=s.get('schema_keys')
    return bool(stability.valid_steam(s) and s['total']>0 and s['earned']==s['total'] and isinstance(keys,list) and len(keys)==s['total'] and all(isinstance(k,str) for k in keys) and set(keys)=={x['key'] for x in a} and s.get('schema_total')==s['total'])
def steam_subject(c,uid,app):
    return entity(c,uid,'games',{'id':'steam-'+app,'name':'AppID '+app,'game':{'appId':app}})
def observe_steam(c,account,app,snap,force=False):
    import stability
    uid=account.split(':',1)[0]; p=activated(c,uid)
    if not force and (not p or os.getenv('RPG_ENABLED','1')=='0'):return
    if not stability.valid_steam(snap) or not snap['total']:return
    subject=steam_subject(c,uid,app)
    if not subject:return
    start=p[0] if p else now(); done=[a for a in snap['achievements'] if a['done']]
    done.sort(key=lambda a:(a.get('unlocktime') or 0,a['key']))
    old={r[0] for r in c.execute('SELECT milestone FROM r45_effective WHERE uid=? AND kind=\'steam_achievement\' AND subject=?',(uid,subject))};n=len(old)
    for a in done:
        if a['key'] in old:continue
        at=a.get('unlocktime');valid=type(at)is int and 0<at<=now();hist=force or not valid or at<start
        grant(c,uid,'steam_achievement',subject,a['key'],'games',5 if n<100 else 1 if n<500 else 0,hist,'steam_verified',at if valid else None);n+=1
    if strict_perfect(snap):
        keys=sorted(snap['schema_keys']);c.execute('INSERT OR REPLACE INTO r45_perfect VALUES(?,?,?,?,?,?)',(uid,subject,app,digest(keys),dump(keys),now()))
        hist=force or not all(type(a.get('unlocktime'))is int and 0<a['unlocktime']<=now() for a in done) or max(a['unlocktime'] for a in done)<start
        grant(c,uid,'perfect',subject,'once','games',perfect_bonus(len(keys)),hist,'steam_verified')
    if not force:finish(c,uid,not any(type(a.get("unlocktime")) is int and start<=a["unlocktime"]<=now() for a in done))

def bootstrap(c,uid):
    import storage
    rev,state=storage.read_state(c,uid)
    if state:observe_state(c,uid,state,'legacy',True,True)
    account=storage.account_for(uid)
    if account:
        rows=dict(c.execute('SELECT app,payload FROM f42_steam WHERE account=?',(account,)))
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='monitor_apps'").fetchone():
            for app,p in c.execute('SELECT app,snapshot FROM monitor_apps WHERE account=?',(account,)):rows.setdefault(app,p)
        for app,p in rows.items():observe_steam(c,account,app,json.loads(p),True)
        # Old verified trophy observations remain valid if the API later omits a snapshot.
        for subj,k,payload,occurred in c.execute("SELECT subject,milestone,payload,occurred FROM f442_events WHERE uid=? AND kind='steam_achievement' ORDER BY observed,milestone",(uid,)).fetchall():
            if not subj.startswith(account+':'):continue
            app=subj.rsplit(':',1)[-1]
            if not app.isdigit():continue
            subject=steam_subject(c,uid,app)
            if not subject:continue
            n=c.execute("SELECT COUNT(*) FROM r45_effective WHERE uid=? AND kind='steam_achievement' AND subject=?",(uid,subject)).fetchone()[0]
            grant(c,uid,'steam_achievement',subject,k,'games',5 if n<100 else 1 if n<500 else 0,True,'steam_legacy',occurred)
    finish(c,uid,True)

def stats(c,uid):
    paths={k:0 for k in CATS};paths.update(dict(c.execute('SELECT cat,SUM(xp) FROM r45_effective WHERE uid=? GROUP BY cat',(uid,))))
    counts={}
    for cat,kind,n in c.execute('SELECT cat,kind,COUNT(*) FROM r45_effective WHERE uid=? GROUP BY cat,kind',(uid,)):counts[cat+':'+kind]=n
    return {'xp':sum(paths.values()),'paths':paths,'counts':counts,'FC':balance(c,uid,'FC'),'QM':balance(c,uid,'QM'),'debt':max(0,-wallet_net(c,uid,'FC')),'historical_xp':c.execute('SELECT COALESCE(SUM(xp),0) FROM r45_effective WHERE uid=? AND historical=1',(uid,)).fetchone()[0]}
from rpg_content import ITEMS,AWARDS,QUESTS,award_condition

def metric(st,a):
    if a['metric']=='all:level':return level(st['xp'])
    if a['metric']=='all:path':return min(level(v) for v in st['paths'].values())
    return st['counts'].get(a['metric'],0)
def quest_progress(c,uid,q):
    id,kind,target,subjects,start,baseline,reward,status,name=q
    def root(s):
        row=c.execute('SELECT root FROM r45_redirects WHERE uid=? AND old=?',(uid,s)).fetchone();return row[0] if row else s
    base={dump([root(v[0]),v[1]]) for v in json.loads(baseline)}; subjects={root(v) for v in json.loads(subjects)}
    if kind=='marathon':
        rows=c.execute("SELECT subject FROM r45_effective WHERE uid=? AND kind='perfect'",(uid,));return len(subjects&{x[0] for x in rows})
    spec=QUESTS[kind][0];k=spec.split(':')[-1];cat=spec.split(':')[0] if ':' in spec else None
    rows=c.execute('SELECT subject,milestone,cat,at,occurred FROM r45_effective WHERE uid=? AND kind=? AND historical=0 AND at>=?',(uid,k,start))
    return sum(1 for s,m,ca,at,occ in rows if (not cat or ca==cat) and (not subjects or s in subjects) and dump([s,m]) not in base and (occ is None or occ>=start))
def quest_rows(c,uid):return c.execute('SELECT id,kind,target,subjects,start,baseline,reward,status,name FROM r45_quests WHERE uid=? ORDER BY start DESC,rowid DESC',(uid,)).fetchall()
def finish(c,uid,legacy=False):
    reconcile_wallet(c,uid);st=stats(c,uid)
    for a in AWARDS:
        if metric(st,a)>=a['target']:c.execute('INSERT OR IGNORE INTO r45_awards VALUES(?,?,?,?,?)',(uid,a['id'],now(),int(legacy),RULE))
    awarded={r[0] for r in c.execute('SELECT award FROM r45_awards WHERE uid=?',(uid,))}
    for x in ITEMS.values():
        u=x['unlock'];allowed=u=='legacy' and st['historical_xp']>0 or u.startswith('legacy:') and c.execute('SELECT 1 FROM r45_effective WHERE uid=? AND cat=? AND historical=1 AND xp>0',(uid,u.split(':')[1])).fetchone() is not None or u.startswith('level:') and level(st['xp'])>=int(u.split(':')[1]) or u.startswith('path:') and level(st['paths'].get(u.split(':')[1],0))>=int(u.split(':')[2]) or u in awarded
        if u and allowed:c.execute('INSERT OR IGNORE INTO r45_inventory VALUES(?,?,?,?)',(uid,x['id'],now(),'unlock:'+u))
    for q in quest_rows(c,uid):
        if q[7]!='active' or quest_progress(c,uid,q)<q[2]:continue
        c.execute("UPDATE r45_quests SET status='done' WHERE uid=? AND id=?",(uid,q[0]))
        if q[6]:c.execute('INSERT OR IGNORE INTO r45_wallet VALUES(?,?,?,?,?,?)',(uid,'quest:'+q[0],'QM',q[6],now(),'quest'))
        if q[1]=='marathon' and q[2]>=10:
            # A prestigious, non-purchasable trophy requires at least ten substantial verified games.
            apps=set(json.loads(q[3]));eligible={s for s,keys in c.execute('SELECT subject,keys FROM r45_perfect WHERE uid=?',(uid,)) if len(json.loads(keys))>=10}
            if apps<=eligible:c.execute('INSERT OR IGNORE INTO r45_inventory VALUES(?,?,?,?)',(uid,'tunic',now(),'marathon'))
    return st

def preview(c,uid):
    c.execute('SAVEPOINT r45_preview')
    try:
        bootstrap(c,uid);s=stats(c,uid);s['pending']=c.execute('SELECT COUNT(*) FROM r45_review WHERE uid=?',(uid,)).fetchone()[0];s['steam_pending']=steam_pending(c,uid)
        # Fingerprint source data, not random internal IDs generated during dry run.
        import storage
        rev,state=storage.read_state(c,uid); account=storage.account_for(uid)
        steam=list(c.execute('SELECT app,updated FROM f42_steam WHERE account=? ORDER BY app',(account,))) if account else []
        s['token']=digest([rev,steam,s]);return s
    finally:c.execute('ROLLBACK TO r45_preview');c.execute('RELEASE r45_preview')
def steam_pending(c,uid):
    import storage,stability
    account=storage.account_for(uid)
    if not account:return 0
    return sum(1 for (p,) in c.execute('SELECT payload FROM f42_steam WHERE account=?',(account,)) if (snap:=json.loads(p)) and stability.valid_steam(snap) and snap['total']>0 and snap['earned']==snap['total'] and not strict_perfect(snap))

def offers():
    core=['trophies','anime','season','perfect'];extras=['trophies10','anime24','series8','stories'];week=int((now()+3*86400)//604800);ids=core+[extras[week%4],extras[(week+1)%4]]
    descriptions={'steam_achievement':'достижений Steam','anime:episode':'новых серий аниме','season':'сезонов сериала','perfect':'подтверждённых идеальных игр','series:episode':'новых серий сериала','story':'завершённых сюжетов'}
    return [dict(id=k,name=QUESTS[k][3],description=str(QUESTS[k][1])+' '+descriptions[QUESTS[k][0]],reward=QUESTS[k][2]) for k in ids]

def view(c,uid):
    p=activated(c,uid)
    if not p:return {'active':False,'enabled':os.getenv('RPG_ENABLED','1')!='0','preview':preview(c,uid)}
    s=stats(c,uid); row=c.execute('SELECT title,settings,loadout,presets,showcase FROM r45_profile WHERE uid=?',(uid,)).fetchone()
    awarded={a:{'at':t,'historical':bool(h)} for a,t,h in c.execute('SELECT award,at,historical FROM r45_awards WHERE uid=?',(uid,))}
    awards=[]
    for a in AWARDS:
        val=metric(s,a);condition,hint=award_condition(a);out={**a,'progress':val,'earned':a['id'] in awarded,'condition':condition,'hint':hint}
        if out['earned']:out.update(awarded[a['id']]);out['needs_review']=val<a['target']
        elif a['hidden']:out.update(name='Скрытое достижение',target=None,progress=None)
        awards.append(out)
    quests=[dict(id=q[0],kind=q[1],target=q[2],reward=q[6],status=q[7],name=q[8],progress=min(q[2],quest_progress(c,uid,q))) for q in quest_rows(c,uid)]
    review=[dict(cat=ca,item=i,name=n,candidates=[{'id':k,'name':r[0] if (r:=c.execute('SELECT name FROM r45_entities WHERE uid=? AND subject=?',(uid,k)).fetchone()) else k} for k in json.loads(v)]) for ca,i,n,v in c.execute('SELECT cat,item,name,candidates FROM r45_review WHERE uid=?',(uid,))]
    return {'active':True,'studio':studio.snapshot(c,uid,s),'enabled':os.getenv('RPG_ENABLED','1')!='0','offers':offers(),**s,'steam_pending':steam_pending(c,uid),'level':level(s['xp']),'levels':{k:level(v) for k,v in s['paths'].items()},'title':row[0],'settings':json.loads(row[1]),'loadout':json.loads(row[2]),'presets':json.loads(row[3]),'showcase':json.loads(row[4]),'items':list(ITEMS.values()),'owned':[r[0] for r in c.execute('SELECT item FROM r45_inventory WHERE uid=?',(uid,))],'awards':awards,'quests':quests,'review':review,'history':[dict(currency=k,delta=d,at=t,reason=r) for k,d,t,r in c.execute('SELECT currency,delta,at,reason FROM r45_wallet WHERE uid=? ORDER BY at DESC,rowid DESC LIMIT 50',(uid,))]}
def action(db,uid,req):
    import storage
    c=db()
    try:
        c.execute('BEGIN IMMEDIATE');tables(c);op=req.get('action');p=activated(c,uid)
        if op=='activate':
            if not p:
                if not storage.read_state(c,uid)[1]:raise ValueError('Сначала синхронизируй коллекцию')
                if os.getenv('RPG_ENABLED','1')=='0':raise ValueError('Активация отключена на сервере')
                pre=preview(c,uid)
                if req.get('token')!=pre['token']:raise ValueError('Данные изменились. Обнови предварительный расчёт.')
                c.execute('INSERT INTO r45_profile(uid,activated) VALUES(?,?)',(uid,now()));bootstrap(c,uid);audit(c,uid,'activate',{'xp':pre['xp'],'FC':pre['FC']})
        elif op=='ledger':
            page=req.get('page',0)
            if not p or type(page)is not int or not 0<=page<=100000:raise ValueError('Некорректная страница')
            rows=[dict(kind=k,subject=sub,milestone=m,cat=ca,xp=x,historical=bool(h),source=src,at=t,occurred=occ,voided=bool(v),name=n or sub) for k,sub,m,ca,x,h,src,t,occ,v,n in c.execute('SELECT x.kind,x.subject,x.milestone,x.cat,x.xp,x.historical,x.source,x.at,x.occurred,v.at,e.name FROM r45_xp x LEFT JOIN r45_voids v ON v.uid=x.uid AND v.kind=x.kind AND v.subject=x.subject AND v.milestone=x.milestone LEFT JOIN r45_entities e ON e.uid=x.uid AND e.subject=x.subject WHERE x.uid=? ORDER BY x.at DESC,x.rowid DESC LIMIT 50 OFFSET ?',(uid,page*50))]
            total=c.execute('SELECT COUNT(*) FROM r45_xp WHERE uid=?',(uid,)).fetchone()[0];c.commit();return 200,{'ok':True,'rows':rows,'total':total}
        elif op!='status':
            if not p or os.getenv('RPG_ENABLED','1')=='0':raise ValueError('Сначала активируй RPG')
            owned={r[0] for r in c.execute('SELECT item FROM r45_inventory WHERE uid=?',(uid,))}; item=req.get('item')
            if isinstance(op,str) and op.startswith('studio_'):
                studio.action(c,uid,op[7:],req)
            elif op=='buy':
                x=ITEMS.get(item) if isinstance(item,str) else None
                if not x or not x['price'] or x['rarity']=='mythic':raise ValueError('Предмет нельзя купить')
                if item not in owned:
                    if balance(c,uid,x['currency'])<x['price']:raise ValueError('Недостаточно валюты')
                    c.execute('INSERT INTO r45_wallet VALUES(?,?,?,?,?,?)',(uid,'buy:'+item,x['currency'],-x['price'],now(),item));c.execute('INSERT INTO r45_inventory VALUES(?,?,?,?)',(uid,item,now(),'purchase'))
            elif op=='equip':
                slot=req.get('slot');
                if slot not in SLOTS or item and (item not in owned or ITEMS[item]['slot']!=slot):raise ValueError('Предмет не принадлежит тебе или не подходит слоту')
                v=json.loads(c.execute('SELECT loadout FROM r45_profile WHERE uid=?',(uid,)).fetchone()[0]);v[slot]=item or '';c.execute('UPDATE r45_profile SET loadout=? WHERE uid=?',(dump(v),uid))
            elif op in ('preset_save','preset_apply'):
                n=req.get('slot');
                if type(n)is not int or not 1<=n<=5:raise ValueError('Номер комплекта 1–5')
                load,pre=c.execute('SELECT loadout,presets FROM r45_profile WHERE uid=?',(uid,)).fetchone();v=json.loads(pre)
                if op=='preset_save':v[str(n)]=json.loads(load);c.execute('UPDATE r45_profile SET presets=? WHERE uid=?',(dump(v),uid))
                elif str(n) in v:c.execute('UPDATE r45_profile SET loadout=? WHERE uid=?',(dump({k:i for k,i in v[str(n)].items() if i in owned}),uid))
            elif op=='profile':
                awards={r[0] for r in c.execute('SELECT award FROM r45_awards WHERE uid=?',(uid,))};title=req.get('title','');show=req.get('showcase',[])
                if title and title not in awards or not isinstance(show,list) or len(show)>4 or any(i not in awards for i in show):raise ValueError('Награда ещё не открыта')
                cfg={'sound':req.get('sound') is True,'motion':req.get('motion') is not False,'auto_theme':req.get('auto_theme') is True};c.execute('UPDATE r45_profile SET title=?,showcase=?,settings=? WHERE uid=?',(title,dump(list(dict.fromkeys(show))),dump(cfg),uid))
            elif op=='quest':
                kind=req.get('kind');qs=quest_rows(c,uid);subjects=[]
                if kind=='marathon':
                    if any(q[1]=='marathon' and q[7]=='active' for q in qs):raise ValueError('Уже есть масштабное испытание')
                    apps=req.get('apps'); name=str(req.get('name','Великий марафон'))[:100].strip()
                    if not isinstance(apps,list) or not 1<=len(apps)<=100 or any(not isinstance(a,str) or not re.fullmatch(r'\d{1,10}',a) for a in apps):raise ValueError('Выбери игры с AppID')
                    account=storage.account_for(uid);known=set()
                    if account:
                        if c.execute("SELECT 1 FROM sqlite_master WHERE name='f421_library'").fetchone():known={a for a, in c.execute('SELECT app FROM f421_library WHERE account=?',(account,))}
                        _,state=storage.read_state(c,uid)
                        if state:known.update(str((x.get('game') or {}).get('appId')) for x in state['categories']['games']['items'])
                    if not set(apps)<=known:raise ValueError('Выбери игры из своей библиотеки')
                    subjects=list(dict.fromkeys(steam_subject(c,uid,a) for a in apps));target=len(subjects);reward=0
                    if None in subjects:raise ValueError('Неоднозначный AppID')
                    if any(q[1]=='marathon' and set(json.loads(q[3]))==set(subjects) for q in qs):raise ValueError('Такой марафон уже был создан')
                else:
                    if kind not in QUESTS:raise ValueError('Неизвестное испытание')
                    if sum(q[1]!='marathon' and q[7]=='active' for q in qs)>=3 or any(q[1]!='marathon' and q[7]=='active' and QUESTS[q[1]][0]==QUESTS[kind][0] for q in qs):raise ValueError('Уже есть активное испытание или достигнут лимит')
                    spec,target,reward,name=QUESTS[kind]
                    # Optional title-specific Destiny quest, using canonical identity and the existing reward rule.
                    if 'item' in req:
                        cat=req.get('cat');expected='games' if spec in ('steam_achievement','perfect','story') else 'anime' if spec=='anime:episode' else 'series'
                        ident=req.get('item')
                        if cat!=expected or not isinstance(ident,str):raise ValueError('Произведение не подходит испытанию')
                        _,state=storage.read_state(c,uid)
                        work=next((x for x in (state or {}).get('categories',{}).get(cat,{}).get('items',[]) if x['id']==ident and not (x.get('library') or {}).get('deleted') and x.get('status')!='done'),None)
                        if not work:raise ValueError('Произведение не найдено или завершено')
                        if spec in ('steam_achievement','perfect') and not str((work.get('game') or {}).get('appId','')).isdigit():raise ValueError('Привяжи Steam AppID')
                        sub=entity(c,uid,cat,work)
                        if not sub:raise ValueError('Сначала разреши совпадение в библиотеке')
                        subjects=[sub];name=(name+' · '+work['name'])[:180]
                baseline=[list(r) for r in c.execute('SELECT subject,milestone FROM r45_effective WHERE uid=? AND kind=?',(uid,QUESTS[kind][0].split(':')[-1] if kind!='marathon' else 'perfect'))]
                # New ordinary quests cannot reuse events observed before acceptance; marathon is a fixed collection goal.
                c.execute('INSERT INTO r45_quests VALUES(?,?,?,?,?,?,?,?,?,?)',(uid,uuid.uuid4().hex,kind,target,dump(subjects),now(),dump(baseline),reward,'active',name))
            elif op=='abandon':
                c.execute("UPDATE r45_quests SET status='abandoned' WHERE uid=? AND id=? AND status='active'",(uid,str(req.get('id'))))
            elif op=='review':
                cat=req.get('cat');ident=req.get('id');sub=req.get('subject');rr=c.execute('SELECT candidates FROM r45_review WHERE uid=? AND cat=? AND item=?',(uid,cat,ident)).fetchone()
                if not rr or sub not in json.loads(rr[0]):raise ValueError('Выбери предложенную сущность')
                _,state=storage.read_state(c,uid);x=next((x for x in state['categories'][cat]['items'] if x['id']==ident),None)
                if not x:raise ValueError('Карточка недоступна')
                keys=[(cat,ident)]+strong_keys(cat,x)
                for other in {alias(c,uid,p,k) for p,k in keys}-{None,sub}:merge_entities(c,uid,sub,other)
                if any(p!='anixart_csv' and c.execute('SELECT 1 FROM r45_aliases WHERE uid=? AND subject=? AND source=? AND sid<>?',(uid,sub,p,k)).fetchone() for p,k in strong_keys(cat,x)):raise ValueError('Разные внешние ID; слияние запрещено')
                for p,k in keys:c.execute('INSERT OR IGNORE INTO r45_aliases VALUES(?,?,?,?)',(uid,p,k,sub))
                audit(c,uid,'resolve_identity',{'cat':cat,'item':ident,'subject':sub});observe_state(c,uid,state,'review',True)
            else:raise ValueError('Неизвестное действие')
            finish(c,uid)
        result=view(c,uid);c.commit();return 200,{'ok':True,**result}
    except (ValueError,TypeError,KeyError) as e:c.rollback();return 400,{'ok':False,'error':str(e)}
    finally:c.close()
def report_lines(c,uid,since,until):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE name='r45_profile'").fetchone() or not activated(c,uid):return []
    s=stats(c,uid);xp=c.execute('SELECT COALESCE(SUM(xp),0) FROM r45_effective WHERE uid=? AND historical=0 AND at>? AND at<=?',(uid,since,until)).fetchone()[0];n=c.execute('SELECT COUNT(*) FROM r45_awards WHERE uid=? AND historical=0 AND at>? AND at<=?',(uid,since,until)).fetchone()[0]
    return ['','✦ Fortune RPG',f'Новый опыт: +{xp} XP · уровень {level(s["xp"])} · наград: {n}',f'Баланс: {s["FC"]} FC · {s["QM"]} QM']
