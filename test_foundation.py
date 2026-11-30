"""Offline regression tests: python -m unittest -v test_foundation.py"""
import base64, copy, hashlib, hmac, json, os, re, sqlite3, tempfile, time, unittest
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch
import storage, steam_monitor, main

UID='123456'; SID='76561198000000000'; TOKEN='test-only-token'; ACCOUNT=UID+':'+SID
# Valid compressed image from the existing v4.1.2 seed, not a fake extension.
POSTER=re.search(r"data:image/jpeg;base64,[A-Za-z0-9+/=]+",Path(__file__).with_name('app.js').read_text())[0]

def fixture():
    g={'id':'game-1','name':'Ведьмак 3: Дикая Охота','status':'current','game':{'appId':'292030','hours':5,'earned':1,'total':2,'story':12,'notes':'Не потерять','dlc':[{'name':'DLC','done':True}],'steamAt':123,'achievements':[{'key':'A','name':'First','done':True},{'key':'B','name':'Second','done':False}],'steamEnabled':True}}
    anime={'id':'anime-1','name':'Берсерк','status':'current','watch':{'seasons':[{'id':'s1','name':'Сезон 1','seen':3,'total':25}],'moments':[{'id':'m1','name':'Момент','season':'s1','episode':4,'hidden':True}]}}
    return {'version':4,'tab':'rating','categories':{'games':{'items':[g],'history':[{'id':'game-1','name':g['name'],'time':1000,'chance':32}],'settings':{'mode':'smart','surprise':15}},'anime':{'items':[anime],'history':[],'settings':{}},'series':{'items':[],'history':[],'settings':{}}},'ratings':[{'id':'rating-1','name':g['name'],'category':'games','tier':1,'poster':POSTER},{'id':'rating-2','name':'Пацаны','category':'series','tier':1,'poster':POSTER}]}

class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'fortune-v4.sqlite3'
        self.env=patch.dict(os.environ,{'STEAM_API_KEY':'fake','STEAM_ID64':SID,'STEAM_OWNER_ID':UID});self.env.start()
        c=sqlite3.connect(self.path);c.executescript('CREATE TABLE states(uid TEXT PRIMARY KEY, rev INTEGER NOT NULL, state TEXT NOT NULL); CREATE TABLE backups(uid TEXT,rev INTEGER,state TEXT,PRIMARY KEY(uid,rev));');c.execute('INSERT INTO states VALUES(?,?,?)',(UID,7,storage.dump(fixture())));c.execute('INSERT INTO backups VALUES(?,?,?)',(UID,6,storage.dump(fixture())));c.commit();c.close()
        storage.initialize(self.path)
    def tearDown(self):self.env.stop();self.temp.cleanup()
    def db(self):return storage.connect(self.path)
    def sync(self,action,uid=UID,**kwargs):
        c=self.db()
        try:return storage.sync(c,uid,{'protocol':42,'action':action,**kwargs},TOKEN)
        finally:c.close()
    def fake_steam(self,earned=1,fail=False):
        def call(path,**kwargs):
            if fail:raise RuntimeError('offline')
            if 'GetOwnedGames' in path:return {'response':{'game_count':1,'games':[{'appid':292030,'name':'The Witcher 3: Wild Hunt','playtime_forever':600}]}}
            return {'playerstats':{'success':True,'achievements':[{'apiname':'A','name':'First','achieved':1,'unlocktime':100},{'apiname':'B','name':'Second','achieved':int(earned==2),'unlocktime':200 if earned==2 else 0}]}}
        return call
    def test_migration_lossless_and_idempotent(self):
        status,r=self.sync('get');self.assertEqual(status,200);self.assertEqual(r['rev'],7);s=r['state'];self.assertEqual(s['categories']['anime']['items'][0]['watch'],fixture()['categories']['anime']['items'][0]['watch']);self.assertEqual(s['ratings'][0]['itemId'],'game-1');self.assertEqual(s['ratings'][0]['poster'],s['ratings'][1]['poster']);self.assertEqual(s['categories']['games']['items'][0]['game']['notes'],'Не потерять');self.assertFalse(s['categories']['games']['items'][0]['game']['steamVerified']);self.assertEqual(self.sync('get')[1],r)
        c=self.db();self.assertEqual(c.execute('SELECT COUNT(*) FROM f42_media').fetchone()[0],1);self.assertEqual(c.execute('SELECT state FROM states WHERE uid=?',(UID,)).fetchone()[0],storage.dump(fixture()));self.assertEqual(storage.inline_media(c,UID,s)['ratings'][0]['poster'],POSTER);c.close()
        old=sqlite3.connect(self.path.parent/'fortune-before-4.2.sqlite3');self.assertEqual(old.execute('SELECT rev FROM states').fetchone()[0],7);old.close()
    def test_old_protocol_and_conflict(self):
        r=self.sync('get')[1];s=r['state'];s['ratings'][0]['tier']=2;self.assertEqual(self.sync('put',rev=7,state=s)[0],200);s['ratings'][0]['tier']=5;self.assertEqual(self.sync('put',rev=7,state=s)[0],409);self.assertEqual(self.sync('get')[1]['state']['ratings'][0]['tier'],2)
        c=self.db();self.assertEqual(storage.sync(c,UID,{'action':'put','rev':8,'state':s},TOKEN)[0],409);c.close();self.assertEqual(self.sync('backup')[1]['state']['ratings'][0]['tier'],1)
    def test_steam_no_conflict_and_no_lost_updates(self):
        initial=self.sync('get')[1];before=copy.deepcopy(initial['state']);before['ratings'][0]['tier']=4;before['categories']['games']['items'][0]['game']['notes']='Новые заметки'
        now=int(time.time());cfg=steam_monitor.config();self.assertTrue(steam_monitor.scan(self.db,self.fake_steam(),now,cfg,pause=lambda _:None));mid=self.sync('get')[1];self.assertEqual(mid['rev'],7);self.assertEqual(mid['state']['categories']['games']['items'][0]['game']['hours'],10)
        status,after=self.sync('put',rev=7,state=before);self.assertEqual(status,200);g=after['state']['categories']['games']['items'][0]['game'];self.assertTrue(g['steamVerified']);self.assertEqual(g['hours'],10);self.assertEqual(g['notes'],'Новые заметки');self.assertEqual(after['state']['ratings'][0]['tier'],4)
        steam_monitor.scan(self.db,self.fake_steam(2),now+86400,cfg,pause=lambda _:None);new=self.sync('get')[1];self.assertEqual(new['rev'],after['rev']);self.assertEqual(new['state']['categories']['games']['items'][0]['game']['earned'],2);self.assertEqual(new['state']['ratings'][0]['tier'],4)
        # Failure never clears a successful snapshot.
        steam_monitor.scan(self.db,self.fake_steam(fail=True),now+172800,cfg,pause=lambda _:None);self.assertEqual(self.sync('get')[1]['state']['categories']['games']['items'][0]['game']['earned'],2);r=steam_monitor.get_status(self.db,UID)[1];self.assertGreater(r['next'],now+172800);self.assertLessEqual(r['next'],now+172800+1200)
        c=self.db();self.assertEqual(c.execute('SELECT COUNT(*) FROM monitor_events WHERE seen>0').fetchone()[0],1);c.close();ev=self.sync('activity')[1]['events'];self.assertTrue(any(x['kind']=='steam_achievement' for x in ev));self.assertTrue(any(x['kind']=='rating' for x in ev))
    def test_media_isolation_invalid_and_dedup(self):
        r=self.sync('get')[1];ref=r['state']['ratings'][0]['poster'];self.assertEqual(self.sync('media',poster=POSTER)[1]['poster'],ref);self.assertEqual(self.sync('media',uid='222',poster=ref)[0],400);self.assertNotEqual(self.sync('media',uid='222',poster=POSTER)[1]['poster'],ref);self.assertEqual(self.sync('media',poster='data:image/svg+xml;base64,AAAA')[0],400);self.assertEqual(self.sync('media',poster='data:image/jpeg;base64,AAAA')[0],400)
    def test_invalid_write_atomic_and_full_backup(self):
        r=self.sync('get')[1];s=r['state'];s['ratings'].append(copy.deepcopy(s['ratings'][0]));self.assertEqual(self.sync('put',rev=7,state=s)[0],400);self.assertEqual(self.sync('get')[1]['rev'],7);storage.daily_backup(self.path);p=next(self.path.parent.glob('fortune-daily-*.sqlite3'));c=sqlite3.connect(p);self.assertEqual(c.execute('PRAGMA quick_check').fetchone()[0],'ok');self.assertEqual(c.execute('SELECT COUNT(*) FROM f42_media').fetchone()[0],1);c.close()
    def test_auto_link_and_account_change(self):
        r=self.sync('get')[1];r['state']['categories']['games']['items'][0]['game']['appId']='';self.sync('put',rev=7,state=r['state']);now=int(time.time());steam_monitor.scan(self.db,self.fake_steam(),now,steam_monitor.config(),pause=lambda _:None);r=self.sync('get')[1];g=r['state']['categories']['games']['items'][0]['game'];self.assertEqual(g['appId'],'292030');self.assertTrue(g['autoApp']);self.assertTrue(g['steamVerified']);self.sync('put',rev=r['rev'],state=r['state']);c=self.db();_,s=storage.read_state(c,UID);self.assertEqual(s['categories']['games']['items'][0]['game']['appId'],'');c.close()
        with patch.dict(os.environ,{'STEAM_ID64':'76561198000000001'}):self.assertFalse(self.sync('get')[1]['state']['categories']['games']['items'][0]['game']['steamVerified'])
    def test_many_posters_and_portable_backup(self):
        r=self.sync('get')[1];s=r['state'];ref=s['ratings'][0]['poster']
        s['ratings']=[{'id':f'r-{i}','name':f'Card {i}','tier':i%6,'category':'series','poster':ref} for i in range(300)]
        status,result=self.sync('put',rev=7,state=s);self.assertEqual(status,200)
        c=self.db();self.assertEqual(c.execute('SELECT COUNT(*) FROM f42_media').fetchone()[0],1)
        self.assertGreater(len(storage.dump(storage.inline_media(c,UID,result['state'])).encode()),2_000_000);self.assertLess(len(storage.dump(result['state']).encode()),100_000);c.close()
    def test_partial_and_empty_steam_responses(self):
        self.sync('get');c=self.db();c.execute('BEGIN IMMEDIATE');storage.record_steam(c,ACCOUNT,'292030',{'hours':10,'total':2,'earned':1,'achievements':[{'key':'a','name':'A','done':True},{'key':'b','name':'B','done':False}]},100);storage.record_steam(c,ACCOUNT,'292030',{'hours':11,'total':0,'earned':0,'achievements':[]},200);c.commit();c.close()
        g=self.sync('get')[1]['state']['categories']['games']['items'][0]['game'];self.assertEqual(g['hours'],11);self.assertEqual(g['earned'],1);self.assertEqual(g['total'],2)
    def test_auth(self):
        fields={'user':json.dumps({'id':int(UID)}),'auth_date':str(int(time.time()))};secret=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest();fields['hash']=hmac.new(secret,'\n'.join(f'{k}={v}' for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest();raw=urlencode(fields)
        with patch.object(main,'TOKEN',TOKEN):
            self.assertEqual(main.auth_user(raw),UID)
            with self.assertRaises(ValueError):main.auth_user(raw+'&auth_date=0')
            with self.assertRaises(ValueError):main.auth_user(raw.replace('123456','222222'))
    def test_weekly_report_persists(self):
        self.sync('get');now=int(time.time());cfg=steam_monitor.config();steam_monitor.scan(self.db,self.fake_steam(),now,cfg,pause=lambda _:None);steam_monitor.scan(self.db,self.fake_steam(2),now+86400,cfg,pause=lambda _:None);out=[];due=steam_monitor.get_status(self.db,UID)[1]['report_due'];self.assertTrue(steam_monitor.send_report(self.db,lambda m,p:out.append(p),due,cfg));self.assertFalse(steam_monitor.send_report(self.db,lambda m,p:out.append(p),due+1,cfg));self.assertEqual(len(out),1);self.assertIn('+1',out[0]['text'])

if __name__=='__main__':unittest.main()
