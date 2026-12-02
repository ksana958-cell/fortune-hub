"""Character Studio 4.5.6. Additive, owner-scoped state; caller owns transaction.
No wallet/XP writes. Story prizes are independent cosmetic entitlements.
"""
import json, datetime, time
from rpg_content import ITEMS, QUESTS
SCHEMA=1
OPTIONS={'hair':8,'hairColor':10,'face':4,'eyes':8,'skin':8,'brows':4,'expression':5,'mark':7,'outfit':3}
DEFAULT={k:0 for k in OPTIONS}
STAGES=[(1,'Новичок'),(10,'Путешественник'),(30,'Мастер'),(60,'Легенда'),(100,'Владыка миров')]
PETS={'fox':'Лисёнок-хранитель','slime':'Лавовый слизень','cat':'Кот летописца'}
BOND=[0,500,2000,5000,10000]
BRANCHES={'seeker':('Искатель',['Стойка стража','Осмотр клинка','Стальной отблеск','Рыцарская печать','Победный жест','Золотая стойка']), 'chronicler':('Хронист',['Чтение','Магический жест','Руны','Лунный свет','Печать знания','Звёздная медитация']), 'storyteller':('Рассказчик',['Приветствие','Удивление','Тёплый свет','Театральная печать','Радость','Кинематографичная стойка']), 'wanderer':('Странник',['Осмотр компаса','Общение со спутником','Светлячки','Печать пути','Туман','Стойка исследователя'])}
SKILLS={f'{b}-{i+1}':{'id':f'{b}-{i+1}','branch':b,'name':n,'parent':f'{b}-{i}' if i else None,'effect':i,'tier':i+1} for b,(_,names) in BRANCHES.items() for i,n in enumerate(names)}
CHAPTERS=[('awakening','Пробуждение путешественника',5,'В лесной деревне найден осколок Артефакта судьбы. Каждая история возвращает ему свет.'),('fire','Испытание пламенем',10,'Багровая кузница распознаёт твои трофеи. В её огне проступают руны второго осколка.'),('void','За пределами пустоты',20,'На островах Энда хранится память о мирах, которые ты уже исследовал.'),('legacy','Наследие трёх миров',30,'Артефакт снова цел. Впереди — новый дом путешественника.')]
PRIZES={'awakening':['leaf-seal','sun-light','forest-pose'],'fire':['ember-seal','lava-light','guard-pose'],'void':['star-seal','moon-light','mage-pose'],'legacy':['world-seal','dawn-light','legend-pose']}
PRIZE_NAMES={'leaf-seal':'Печать листа','sun-light':'Солнечный свет','forest-pose':'Лесная стойка','ember-seal':'Печать огня','lava-light':'Лавовый свет','guard-pose':'Стойка стража','star-seal':'Печать звёзд','moon-light':'Лунный свет','mage-pose':'Стойка мага','world-seal':'Печать миров','dawn-light':'Свет рассвета','legend-pose':'Стойка легенды'}
SECRETS=['greeting','pet','all-worlds','full-forest','full-inferno','full-void','map-forest','map-nether','map-end','first-photo','first-skill','first-chest']
EVENTS=[{'id':'winter','name':'Зимняя сказка','text':'Заверши главу I, чтобы открыть зимнюю атмосферу.' ,'chapter':'awakening'}, {'id':'spirits','name':'Ночь духов','text':'Заверши главу II, чтобы открыть огонь духов.','chapter':'fire'}, {'id':'bloom','name':'Цветение миров','text':'Заверши главу III, чтобы открыть цветение.','chapter':'void'}]
def dump(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def tables(c):
 c.execute('CREATE TABLE IF NOT EXISTS r456_studio(uid TEXT PRIMARY KEY, rev INTEGER NOT NULL, payload TEXT NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS r456_bond(uid TEXT, kind TEXT, subject TEXT, milestone TEXT, pet TEXT, PRIMARY KEY(uid,kind,subject,milestone))')
 c.execute('CREATE TABLE IF NOT EXISTS r456_claims(uid TEXT, chapter TEXT, prize TEXT, at INTEGER, PRIMARY KEY(uid,chapter), UNIQUE(uid,prize))')
 c.execute('CREATE TABLE IF NOT EXISTS r456_secrets(uid TEXT, secret TEXT, at INTEGER, PRIMARY KEY(uid,secret))')

def defaults():return {'version':SCHEMA,'appearance':DEFAULT.copy(),'stage':0,'favorites':[],'names':{},'skills':[],'quality':'auto','pose':'idle','prize':'','event':'','activeSkill':''}
def read(c,uid):
 r=c.execute('SELECT rev,payload FROM r456_studio WHERE uid=?',(uid,)).fetchone()
 return (r[0],{**defaults(),**json.loads(r[1])}) if r else (0,defaults())
def secret(c,uid,k):c.execute('INSERT OR IGNORE INTO r456_secrets VALUES(?,?,?)',(uid,k,int(time.time())))
def on_grant(c,uid,kind,subject,milestone,historical):
 if historical:return
 r=c.execute('SELECT loadout FROM r45_profile WHERE uid=?',(uid,)).fetchone()
 pet=json.loads(r[0]).get('pet') if r else None
 if pet in PETS:c.execute('INSERT OR IGNORE INTO r456_bond VALUES(?,?,?,?,?)',(uid,kind,subject,str(milestone),pet))
def appearance(v):
 if not isinstance(v,dict) or set(v)!=set(OPTIONS) or any(type(v[k]) is not int or not 0<=v[k]<OPTIONS[k] for k in OPTIONS):raise ValueError('Некорректная внешность')
 return v.copy()
def allowed_stage(level):return max(i for i,(l,_) in enumerate(STAGES) if level>=l)
def bond(c,uid):
 # Join the original, non-voided grant, rather than a mutable current loadout.
 sums=dict(c.execute('''SELECT b.pet,SUM(x.xp) FROM r456_bond b JOIN r45_xp x ON x.uid=b.uid AND x.kind=b.kind AND x.subject=b.subject AND x.milestone=b.milestone WHERE b.uid=? AND x.historical=0 AND NOT EXISTS(SELECT 1 FROM r45_voids v WHERE v.uid=x.uid AND v.kind=x.kind AND v.subject=x.subject AND v.milestone=x.milestone) GROUP BY b.pet''',(uid,)))
 return {p:{'name':n,'xp':sums.get(p,0),'level':max(i+1 for i,t in enumerate(BOND) if sums.get(p,0)>=t)} for p,n in PETS.items()}
def snapshot(c,uid,st):
 import advancement as a
 rev,p=read(c,uid);level=a.level(st['xp']);claims=dict(c.execute('SELECT chapter,prize FROM r456_claims WHERE uid=?',(uid,)));secrets=[x[0] for x in c.execute('SELECT secret FROM r456_secrets WHERE uid=?',(uid,))]
 # Known observation dates, not fabricated historical dates. UTC stable across devices.
 rows=c.execute("SELECT strftime('%Y-%m-%d',at,'unixepoch') day,COUNT(*),SUM(xp) FROM r45_effective WHERE uid=? AND historical=0 GROUP BY day ORDER BY day DESC",(uid,)).fetchall()
 days={d:{'count':n,'xp':x} for d,n,x in rows if d};longest=run=0;last=None
 for day in sorted(days):
  dt=datetime.date.fromisoformat(day);run=run+1 if last and (dt-last).days==1 else 1;longest=max(longest,run);last=dt
 stage=min(p['stage'],allowed_stage(level));pose=p['pose']
 if pose.startswith('stage-') and pose not in {f'stage-{i}' for i in range(1,allowed_stage(level)+1)}:pose=f'stage-{stage}' if stage else 'idle'
 return {'rev':rev,**p,'pose':pose,'stage':stage,'stageMax':allowed_stage(level),'stages':[{'level':l,'name':n} for l,n in STAGES],'pets':bond(c,uid),'bondThresholds':BOND,'branches':{k:v[0] for k,v in BRANCHES.items()},'skillCatalog':list(SKILLS.values()),'points':max(0,level//5-len(p['skills'])),'chapters':[{'id':k,'name':n,'level':l,'text':t,'open':level>=l or k in claims,'claimed':claims.get(k),'prizes':[{'id':v,'name':PRIZE_NAMES[v]} for v in PRIZES[k]]} for k,n,l,t in CHAPTERS],'prizes':[{'id':v,'name':PRIZE_NAMES[v]} for v in claims.values()],'secrets':secrets,'secretTotal':len(SECRETS),'events':[{**e,'open':any(k==e['chapter'] and level>=l for k,n,l,t in CHAPTERS) or e['chapter'] in claims} for e in EVENTS],'days':dict(list(days.items())[:84]),'activeDays':len(days),'record':longest,'calendarBasis':'UTC · дата регистрации новых событий, календарь 84 дня, рекорд за всё время'}
def action(c,uid,op,req):
 import advancement as a
 rev,p=read(c,uid); st=a.stats(c,uid); level=a.level(st['xp']); snap=snapshot(c,uid,st)
 if type(req.get('rev')) is not int or req['rev']!=rev:raise ValueError('Студия изменилась на другом устройстве. Обнови данные и повтори.')
 row=c.execute('SELECT loadout,presets FROM r45_profile WHERE uid=?',(uid,)).fetchone();load,pre=map(json.loads,row)
 owned={x[0] for x in c.execute('SELECT item FROM r45_inventory WHERE uid=?',(uid,))}
 if op=='appearance':p['appearance']=appearance(req.get('appearance'))
 elif op=='settings':
  if req.get('quality') not in ('auto','high','low','off'):raise ValueError('Качество')
  p['quality']=req['quality']
 elif op=='stage':
  v=req.get('stage');
  if type(v)is not int or not 0<=v<=allowed_stage(level):raise ValueError('Стадия закрыта')
  p['stage']=v
 elif op=='favorite':
  k=req.get('item');
  if not isinstance(k,str) or k not in ITEMS or type(req.get('value'))is not bool:raise ValueError('Неизвестный предмет')
  p['favorites']=sorted((set(p['favorites'])|{k}) if req['value'] else (set(p['favorites'])-{k}))
 elif op=='loadout':
  if req.get('base')!=load:raise ValueError('Экипировка изменилась на другом устройстве')
  v=req.get('loadout');
  if not isinstance(v,dict) or not set(v)<=set(a.SLOTS) or any(not isinstance(i,str) or i and (i not in owned or ITEMS[i]['slot']!=k) for k,i in v.items()):raise ValueError('Сначала приобрети все примеренные предметы')
  c.execute('UPDATE r45_profile SET loadout=? WHERE uid=?',(dump(v),uid));load=v
 elif op=='preset':
  i=req.get('slot');name=req.get('name');
  if type(i)is not int or not 1<=i<=5 or not isinstance(name,str) or not name.strip() or len(name)>48:raise ValueError('Имя комплекта: 1–48 символов')
  if req.get('base')!=load:raise ValueError('Экипировка изменилась на другом устройстве')
  p['names'][str(i)]=name.strip();pre[str(i)]=load;c.execute('UPDATE r45_profile SET presets=? WHERE uid=?',(dump(pre),uid))
 elif op=='skill':
  k=req.get('skill');s=SKILLS.get(k) if isinstance(k,str) else None
  if not s:raise ValueError('Неизвестный навык')
  if k not in p['skills']:
   if not snap['points'] or s['parent'] and s['parent'] not in p['skills']:raise ValueError('Не хватает очков или предыдущего навыка')
   p['skills'].append(k);secret(c,uid,'first-skill')
 elif op=='claim':
  ch=req.get('chapter');pr=req.get('prize');v=next((x for x in snap['chapters'] if x['id']==ch),None)
  if not v or not v['open'] or pr not in PRIZES[ch]:raise ValueError('Награда недоступна')
  old=v['claimed'];
  if old and old!=pr:raise ValueError('Награда уже выбрана')
  c.execute('INSERT OR IGNORE INTO r456_claims VALUES(?,?,?,?)',(uid,ch,pr,int(time.time())));secret(c,uid,'first-chest')
 elif op=='look':
  pose=req.get('pose','idle');prize=req.get('prize','');event=req.get('event','')
  if pose not in ('idle','greet','inspect','read','magic','compass','joy','victory','levelup','pet','surprise') and pose not in {f'stage-{i}' for i in range(1,allowed_stage(level)+1)}:raise ValueError('Поза закрыта')
  if prize and prize not in {x['id'] for x in snap['prizes']}:raise ValueError('Реликвия закрыта')
  if event and event not in {x['id'] for x in snap['events'] if x['open']}:raise ValueError('Событие закрыто')
  skill=req.get('skill',p['activeSkill'])
  if skill and skill not in p['skills']:raise ValueError('Навык закрыт')
  p.update(pose=pose,prize=prize,event=event,activeSkill=skill)
 elif op=='secret':
  k=req.get('secret');allowed={'greeting','first-photo'}
  if load.get('pet') in owned:allowed.add('pet')
  for k1,world in [('forest','overworld'),('inferno','nether'),('void','end')]:
   if all(load.get(s)==k1+'-'+s for s in ('head','body','hand','back','aura')):allowed.add('full-'+k1)
  if len({ITEMS[i]['world'] for i in load.values() if i in ITEMS})==3:allowed.add('all-worlds')
  for ch,location in [('awakening','forest'),('fire','nether'),('void','end')]:
   if any(x['id']==ch and x['open'] for x in snap['chapters']):allowed.add('map-'+location)
  if k not in allowed:raise ValueError('Секрет ещё закрыт')
  secret(c,uid,k)
 else:raise ValueError('Неизвестное действие студии')
 c.execute('INSERT INTO r456_studio VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET rev=excluded.rev,payload=excluded.payload',(uid,rev+1,dump(p)))
