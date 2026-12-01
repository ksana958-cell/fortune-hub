import copy,json,tempfile,unittest,os,time,sqlite3
from pathlib import Path
from unittest.mock import patch
import storage,stability,destiny,steam_library,anime_watch,restore_backup,main
from test_foundation import fixture,UID,TOKEN,SID,ACCOUNT

class StabilityTest(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db.sqlite3';storage.initialize(self.path)
 def tearDown(self):self.tmp.cleanup()
 def open(self):return storage.connect(self.path)
 def sync(self,s=None,rev=0,**kw):
    with self.open() as c:return storage.sync(c,UID,{'action':'put' if s else 'get','protocol':442,'rev':rev,'state':s,**kw},TOKEN)
 def rows(self,kind):
    with self.open() as c:return c.execute('SELECT milestone,historical,payload FROM f442_events WHERE uid=? AND kind=? ORDER BY observed,milestone',(UID,kind)).fetchall()
 def test_baseline_and_highwater(self):
    s=fixture();self.assertEqual(self.sync(s)[0],200);self.assertEqual(self.rows('episodes')[0][:2],('3',1));a=s['categories']['anime']['items'][0];a['watch']['seasons'][0]['seen']=7;self.assertEqual(self.sync(s,1)[0],200);a['watch']['seasons'][0]['seen']=4;self.assertEqual(self.sync(s,2)[0],200);a['watch']['seasons'][0]['seen']=7;self.assertEqual(self.sync(s,3)[0],200);rows=self.rows('episodes');self.assertEqual(len(rows),2);self.assertEqual(sum(json.loads(r[2])['delta'] for r in rows),7);self.assertEqual(len(self.rows('moment')),1)
 def test_invalid_is_atomic(self):
    s=fixture();self.sync(s);a=s['categories']['anime']['items'][0];a['watch']['seasons'][0]['seen']=26;self.assertEqual(self.sync(s,1)[0],400);self.assertEqual(self.sync()[1]['rev'],1);self.assertEqual(len(self.rows('episodes')),1);a['watch']['seasons'][0]['seen']=3;s['categories']['games']['items'][0]['game']['hours']=-1;self.assertEqual(self.sync(s,1)[0],400)
 def test_restore_is_historical(self):
    s=fixture();self.sync(s);s['categories']['anime']['items'][0]['watch']['seasons'][0]['seen']=10;self.sync(s,1,historical=True);self.assertTrue(all(r[1] for r in self.rows('episodes')))
 def test_steam_dedup_validation_and_summary(self):
    self.sync(fixture());stamp=int(time.time()*1000);a={'total':2,'earned':1,'achievements':[{'key':'A','name':'A','done':True},{'key':'B','name':'B','done':False}]};b=copy.deepcopy(a);b['earned']=2;b['achievements'][1]['done']=True
    with patch.dict(os.environ,{'STEAM_API_KEY':'fake','STEAM_ID64':SID,'STEAM_OWNER_ID':UID}):
      with self.open() as c:
        steam_library.initialize(c);steam_library.refresh(self.open,lambda *a,**k:{'response':{'game_count':1,'games':[{'appid':292030,'name':'Game','playtime_forever':600}]}},('fake',SID,UID),int(time.time()));storage.record_steam(c,ACCOUNT,'292030',a,stamp);storage.record_steam(c,ACCOUNT,'292030',b,stamp+1000);storage.record_steam(c,ACCOUNT,'292030',b,stamp+2000);bad=copy.deepcopy(b);bad['earned']=0;storage.record_steam(c,ACCOUNT,'292030',bad,stamp+3000);c.commit();self.assertEqual(stability.summary(c,UID)['perfect'],1);self.assertEqual(stability.summary(c,UID)['earned'],2)
      self.assertEqual(len(self.rows('steam_achievement')),2);self.assertEqual(sum(r[1] for r in self.rows('steam_achievement')),1);self.assertEqual(len(self.rows('steam_perfect')),1);self.assertEqual(stability.action(self.open,UID,{'action':'status'})[1]['steam']['perfect'],1)
 def test_anixart_snapshot_never_invents_episodes(self):
    s=fixture();self.sync(s);row=dict(key='a'*64,name='Historical anime',original='Original',aliases='',status='completed',rating=5,favorite=True,external_id='')
    with self.open() as c:
      anime_watch.tables(c);c.commit();c.execute('BEGIN IMMEDIATE');anime_watch.apply(c,UID,[row],TOKEN,'csv');c.commit();c.execute('BEGIN IMMEDIATE');anime_watch.apply(c,UID,[row],TOKEN,'csv');c.commit()
    self.assertEqual(len(self.rows('work_completed')),1);self.assertEqual(self.rows('work_completed')[0][1],1);self.assertEqual(len(self.rows('episodes')),1)
 def test_migration_from_prior_tables_and_restore(self):
    s=fixture();self.sync(s)
    p=destiny.clean({'version':1,'settings':{'strength':65},'events':[]})
    self.assertEqual(destiny.action(self.open,UID,{'action':'put','cat':'games','rev':0,'profile':p})[0],200)
    with self.open() as c:
      # simulate pre-4.4.2 DB: remove only new tables
      for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'f442_%'").fetchall():c.execute('DROP TABLE '+t)
      before=storage.read_state(c,UID);c.commit()
    backup=self.path.parent/'before.sqlite3';storage.backup_database(self.path,backup)
    with self.open() as c:
      c.execute('BEGIN IMMEDIATE');stability.migrate(c);c.commit();self.assertEqual(storage.read_state(c,UID),before);count=c.execute('SELECT COUNT(*) FROM f442_events').fetchone();c.execute('BEGIN IMMEDIATE');stability.migrate(c);c.commit();self.assertEqual(c.execute('SELECT COUNT(*) FROM f442_events').fetchone(),count)
    after=self.path.parent/'after.sqlite3';storage.backup_database(self.path,after);target=self.path.parent/'restored.sqlite3';restore_backup.restore(after,target)
    with sqlite3.connect(target) as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM f442_events').fetchone(),count);self.assertEqual(c.execute('SELECT rev FROM f44_destiny').fetchone()[0],1);self.assertEqual(storage.read_state(c,UID),before)
    with self.assertRaises(ValueError):restore_backup.restore(after,target)
 def test_destiny_restore_and_extended_history(self):
    p={'version':1,'settings':{'strength':65},'events':[{'id':'ev'+str(i),'a':'a','b':'b','kind':'pair','scope':'long','at':i,'y':1,'v':[0]*6} for i in range(3100)]}
    op=lambda act,**kw:destiny.action(self.open,UID,{'action':act,'cat':'games',**kw})
    self.assertEqual(op('put',rev=0,profile=p)[0],200);p2=copy.deepcopy(p);p2['events']=[];self.assertEqual(op('put',rev=1,profile=p2)[0],200);self.assertEqual(op('backups')[1]['backups'][0]['rev'],1);self.assertEqual(op('restore',rev=1,backup_rev=1)[0],409);self.assertEqual(op('restore',rev=2,backup_rev=1)[1]['profile']['events'],destiny.clean(p)['events']);self.assertEqual(destiny.action(self.open,'999',{'action':'restore','cat':'games','rev':0,'backup_rev':1})[0],400)
 def test_ledger_owner_scope_and_page(self):
    self.sync(fixture());r=stability.action(self.open,UID,{'action':'events'})[1];self.assertFalse(r['xp_enabled']);self.assertGreater(r['total'],0);self.assertEqual(stability.action(self.open,'999',{'action':'events'})[1]['total'],0)

if __name__=='__main__':unittest.main()
