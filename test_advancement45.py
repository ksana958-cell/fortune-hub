import copy, os, tempfile, time, unittest, sqlite3, concurrent.futures
from pathlib import Path
from unittest.mock import patch
import advancement as r, storage, steam_library, anime_watch
from test_foundation import fixture,UID,SID,TOKEN,ACCOUNT

class RPGTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db.sqlite3';storage.initialize(self.path)
  self.env=patch.dict(os.environ,{'STEAM_OWNER_ID':UID,'STEAM_ID64':SID,'RPG_ENABLED':'1'});self.env.start()
  c=self.db();anime_watch.tables(c);c.commit();c.close()
  self.state=fixture();self.state['ratings']=[];self.state['categories']['anime']['items']=[];self.write(self.state)
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def db(self):return storage.connect(self.path)
 def act(self,action,**kw):return r.action(self.db,UID,{'action':action,**kw})
 def write(self,state,source='manual',historical=False):
  c=self.db();c.execute('BEGIN IMMEDIATE');rev,_=storage.read_state(c,UID);storage.write_state(c,UID,(rev or 0)+1,state,source,historical);c.commit();c.close()
 def activate(self):
  pre=self.act('status')[1]['preview'];return self.act('activate',token=pre['token'])[1]
 def anime(self,id='a1',name='Anime 1',seen=0,total=12,done=False,episodes=None,**extra):
  s={'id':'s1','name':'Сезон 1','seen':seen,'total':total};
  if episodes is not None:s['episodes']=episodes
  return {'id':id,'name':name,'status':'done' if done else 'current','watch':{'seasons':[s]},**extra}
 def steam(self,n,keys=None,at=100,app='123',earned=None):
  data={'total':n,'earned':n if earned is None else earned,'achievements':[{'key':f'k{i}','name':f'A{i}','done':i<(n if earned is None else earned),'unlocktime':at} for i in range(n)]}
  if keys is not None:data.update(schema_total=len(keys),schema_keys=keys)
  c=self.db();c.execute('BEGIN IMMEDIATE');storage.record_steam(c,ACCOUNT,app,data,storage.nowms());c.commit();c.close()
 def test_activation_dry_run_and_replay(self):
  self.state['categories']['anime']['items']=[self.anime(seen=12,done=True)];self.write(self.state)
  pre=self.act('status')[1]['preview'];self.assertEqual(pre['xp'],160);self.assertEqual(pre['FC'],3)
  c=self.db();self.assertEqual(c.execute('SELECT COUNT(*) FROM r45_xp').fetchone()[0],0);c.close()
  self.assertEqual(self.act('activate',token='wrong')[0],400);d=self.activate();self.assertEqual(d['xp'],160);self.assertEqual(d['FC'],3)
  self.write(self.state);self.assertEqual(self.act('activate',token=pre['token'])[1]['xp'],160)
 def test_sparse_and_recreated(self):
  self.activate();x=self.anime(episodes=[5,10]);self.state['categories']['anime']['items']=[x];self.write(self.state);self.assertEqual(self.act('status')[1]['xp'],10)
  x['watch']['seasons'][0]['episodes']=[5];self.write(self.state);x['watch']['seasons'][0]['episodes']=[5,10];self.write(self.state);self.assertEqual(self.act('status')[1]['xp'],10)
  x['id']='new-id';x['watch']['seasons'][0]['id']='new-season';self.write(self.state);d=self.act('status')[1];self.assertEqual(d['xp'],10);self.assertEqual(len(d['review']),1)
  review=d['review'][0];self.assertEqual(self.act('review',cat='anime',id='new-id',subject=review['candidates'][0]['id'])[0],200);self.assertEqual(self.act('status')[1]['xp'],10)
 def test_external_id_recreation(self):
  self.activate();x=self.anime(seen=3,library={'meta':{'source':'shikimori','id':'123'}});self.state['categories']['anime']['items']=[x];self.write(self.state);x['id']='new';x['watch']['seasons'][0]['id']='season-new';self.write(self.state);self.assertEqual(self.act('status')[1]['xp'],15)
 def test_perfect_schema_and_dlc(self):
  self.activate();self.steam(1);d=self.act('status')[1];self.assertEqual(d['xp'],5);self.assertEqual(d['counts'].get('games:perfect',0),0)
  self.steam(1,['wrong']);self.assertEqual(self.act('status')[1]['xp'],5)
  self.steam(1,['k0']);self.assertEqual(self.act('status')[1]['xp'],8)
  self.steam(2,['k0','k1']);self.assertEqual(self.act('status')[1]['xp'],13);self.assertEqual(self.act('status')[1]['counts']['games:perfect'],1)
 def test_wallet_and_parallel_purchase(self):
  self.state['categories']['anime']['items']=[self.anime(id=f'a{i}',name=f'Anime {i}',done=True) for i in range(25)];self.write(self.state);d=self.activate();self.assertEqual(d['FC'],50);xp=d['xp']
  with concurrent.futures.ThreadPoolExecutor(4) as ex:res=list(ex.map(lambda _:self.act('buy',item='cap'),range(4)))
  self.assertTrue(all(x[0]==200 for x in res));d=self.act('status')[1];self.assertEqual(d['FC'],25);self.assertEqual(d['xp'],xp);self.assertEqual(d['owned'].count('cap'),1);self.assertEqual(self.act('buy',item='scarf')[0],400)
  self.assertEqual(self.act('buy',item='three-wings')[0],400);self.assertEqual(self.act('equip',slot='body',item='cap')[0],400)
  self.assertEqual(self.act('equip',slot='head',item='cap')[1]['loadout']['head'],'cap');self.act('preset_save',slot=1);self.act('equip',slot='head',item='');self.assertEqual(self.act('preset_apply',slot=1)[1]['loadout']['head'],'cap')
 def test_quests_new_only(self):
  self.state['categories']['anime']['items']=[self.anime(seen=12)];self.write(self.state);self.activate();self.act('quest',kind='anime');d=self.act('status')[1];self.assertEqual(d['quests'][0]['progress'],0)
  self.state['categories']['anime']['items'].append(self.anime('a2','New',seen=12));self.write(self.state);d=self.act('status')[1];self.assertEqual(d['QM'],2);self.assertEqual(d['quests'][0]['status'],'done');self.act('quest',kind='anime');self.write(self.state);d=self.act('status')[1];self.assertEqual(d['QM'],2);self.assertEqual(d['quests'][0]['progress'],0)
 def test_historical_csv_and_backup(self):
  self.activate();x=self.anime(done=True);self.state['categories']['anime']['items']=[x];self.write(self.state,'csv');d=self.act('status')[1];self.assertEqual(d['historical_xp'],100);self.assertEqual(d['FC'],2);self.write(self.state,'csv');self.assertEqual(self.act('status')[1]['xp'],100)
  backup=self.path.with_name('backup.sqlite3');storage.backup_database(self.path,backup);c=storage.connect(backup);self.assertEqual(r.stats(c,UID)['xp'],100);self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok');c.close()
 def test_economy_bounds(self):
  self.assertEqual([r.perfect_bonus(n) for n in (1,9,10,42,81,500)],[3,39,45,109,187,200]);self.assertEqual(r.level(25800),22);self.assertEqual(r.level(499950),100);self.assertEqual(len(r.ITEMS),40);self.assertEqual(len(r.AWARDS),60)
 def test_canonical_merge_compensates_without_rewriting(self):
  self.activate();a=self.anime('a1','First name',seen=10,done=True,library={'meta':{'source':'shikimori','id':'12'}});b=self.anime('a2','Other name',seen=10,done=True,library={'meta':{'source':'animelib','id':'different-slug'}});self.state['categories']['anime']['items']=[a,b];self.write(self.state);self.assertEqual(self.act('status')[1]['xp'],300)
  # Explicitly link the local card with the other provider, then resolve the ambiguity.
  a['library']['meta']={'source':'animelib','id':'different-slug'};self.state['categories']['anime']['items']=[a];self.write(self.state);d=self.act('status')[1];self.assertEqual(len(d['review']),1)
  target=d['review'][0]['candidates'][0]['id'];self.assertEqual(self.act('review',cat='anime',id='a1',subject=target)[0],200);d=self.act('status')[1];self.assertEqual(d['xp'],150);self.assertEqual(d['FC'],15)
  c=self.db();self.assertEqual(c.execute('SELECT COUNT(*) FROM r45_xp').fetchone()[0],22);self.assertEqual(c.execute('SELECT COUNT(*) FROM r45_voids').fetchone()[0],11);c.close();self.write(self.state);self.assertEqual(self.act('status')[1]['xp'],150)
 def test_historical_cap_and_large_achievement_budget(self):
  self.state['categories']['anime']['items']=[self.anime(f'a{i}',f'Anime {i}',done=True) for i in range(500)];self.write(self.state);d=self.activate();self.assertEqual(d['xp'],50000);self.assertEqual(d['FC'],800)
  self.steam(501,[f'k{i}' for i in range(501)],at=int(time.time()));d=self.act('status')[1];self.assertEqual(d['xp'],51100);self.assertEqual(d['FC'],910)
 def test_feature_flag_and_stale_client(self):
  with patch.dict(os.environ,{'RPG_ENABLED':'0'}):
   pre=self.act('status')[1]['preview'];self.assertEqual(self.act('activate',token=pre['token'])[0],400)
  self.activate();c=self.db();rev,_=storage.read_state(c,UID);self.assertEqual(storage.sync(c,UID,{'action':'put','protocol':442,'rev':rev,'state':self.state},TOKEN)[0],409);c.close()
 def test_restore_with_wallet_and_equipment(self):
  import restore_backup
  self.state['categories']['anime']['items']=[self.anime(f'a{i}',f'Anime {i}',done=True) for i in range(50)];self.write(self.state);self.activate();self.act('buy',item='cap');self.act('equip',slot='head',item='cap');self.act('preset_save',slot=1)
  b=self.path.with_name('b.sqlite3');storage.backup_database(self.path,b);out=self.path.with_name('restored.sqlite3');restore_backup.restore(b,out);c=storage.connect(out);v=r.view(c,UID);self.assertEqual(v['FC'],75);self.assertEqual(v['loadout']['head'],'cap');self.assertEqual(v['presets']['1']['head'],'cap');c.close()
 def test_old_protocol_and_isolation(self):
  self.activate();self.assertFalse(r.action(self.db,'other',{'action':'status'})[1]['active']);self.assertEqual(r.action(self.db,'other',{'action':'buy','item':'cap'})[0],400)
 def test_steam_schema_mismatch_fetch(self):
  def call(path,**kw):
   if 'GetPlayerAchievements' in path:return {'playerstats':{'success':True,'achievements':[{'apiname':'A','achieved':1}]}}
   if 'GetSchema' in path:return {'game':{'availableGameStats':{'achievements':[{'name':'B'}]}}}
   return {'playerstats':{'achievements':[]}}
  got=steam_library.player_stats(call,'test',SID,'123');self.assertFalse(r.strict_perfect(got or {}))
if __name__=='__main__':unittest.main()
