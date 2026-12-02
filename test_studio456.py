import json, tempfile, unittest, sqlite3, os, threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import advancement as a, studio, storage
from test_foundation import fixture,UID,TOKEN
from rpg_content import ITEMS

class StudioTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'fortune.sqlite3';storage.initialize(self.path)
  self.db=lambda:storage.connect(self.path)
  c=self.db();s=fixture();s['categories']['anime']['items']=[{'id':f'a{i}','name':f'Anime {i}','status':'done','library':{'wheel':False},'watch':{'seasons':[]}} for i in range(50)];storage.sync(c,UID,{'action':'put','protocol':450,'rev':0,'state':s},TOKEN);c.close()
  status,view=a.action(self.db,UID,{'action':'status'});status,self.view=a.action(self.db,UID,{'action':'activate','token':view['preview']['token']});self.assertEqual(status,200)
 def tearDown(self):self.tmp.cleanup()
 def send(self,op,**kw):
  req={'action':op,**kw}
  if op.startswith('studio_') and 'rev' not in kw:req['rev']=self.view['studio']['rev']
  code,v=a.action(self.db,UID,req)
  if code==200:self.view=v
  return code,v
 def test_defaults_and_legacy_wallet(self):
  self.assertEqual(self.view['xp'],5000);self.assertEqual(self.view['FC'],100);self.assertEqual(len(self.view['items']),40);self.assertEqual(len(self.view['awards']),60);self.assertEqual(self.view['studio']['points'],2);self.assertEqual(self.view['studio']['appearance'],studio.DEFAULT)
 def test_validated_appearance_cas(self):
  v={k:n-1 for k,n in studio.OPTIONS.items()};self.assertEqual(self.send('studio_appearance',appearance=v)[0],200)
  self.assertEqual(self.send('studio_appearance',appearance=studio.DEFAULT,rev=0)[0],400);self.assertEqual(self.send('studio_appearance',appearance={**v,'hair':99})[0],400)
  self.assertEqual(self.send('status')[1]['studio']['appearance'],v)
 def test_owner_isolation(self):
  self.send('studio_appearance',appearance={**studio.DEFAULT,'hair':5});c=self.db();self.assertEqual(studio.read(c,'other'),(0,studio.defaults()));c.close()
 def test_stage_and_skill_rules(self):
  self.assertEqual(self.send('studio_stage',stage=2)[0],400);self.assertEqual(self.send('studio_stage',stage=1)[0],200);self.assertEqual(self.send('studio_look',pose='stage-1',event='',prize='')[0],200);self.assertEqual(self.send('studio_look',pose='stage-4',event='',prize='')[0],400)
  self.assertEqual(self.send('studio_skill',skill='seeker-2')[0],400);self.assertEqual(self.send('studio_skill',skill='seeker-1')[0],200);self.assertEqual(self.send('studio_skill',skill='seeker-1')[0],200);self.assertEqual(self.view['studio']['points'],1)
  self.assertEqual(self.send('studio_skill',skill='seeker-2')[0],200);self.assertEqual(self.send('studio_skill',skill='seeker-3')[0],400)
 def test_one_chapter_reward_concurrent(self):
  rev=self.view['studio']['rev'];reqs=[{'action':'studio_claim','rev':rev,'chapter':'awakening','prize':p} for p in studio.PRIZES['awakening']]
  with ThreadPoolExecutor(3) as pool:out=list(pool.map(lambda req:a.action(self.db,UID,req),reqs))
  self.assertEqual(sum(r[0]==200 for r in out),1);self.send('status');claimed=self.view['studio']['chapters'][0]['claimed'];self.assertIn(claimed,studio.PRIZES['awakening']);self.assertEqual(self.send('studio_claim',chapter='awakening',prize=claimed)[0],200);self.assertEqual(len(self.view['studio']['prizes']),1);self.assertEqual(self.view['FC'],100)
  self.assertEqual(self.send('studio_claim',chapter='void',prize='star-seal')[0],400)
 def test_loadout_transaction_and_presets(self):
  self.assertEqual(self.send('studio_loadout',loadout={'head':'cap'},base={})[0],400);self.send('buy',item='cap');self.send('buy',item='scarf');self.assertEqual(self.view['FC'],35)
  self.assertEqual(self.send('studio_loadout',loadout={'head':'cap','back':'scarf'},base={})[0],200)
  self.assertEqual(self.send('studio_loadout',loadout={},base={})[0],400);self.assertEqual(self.send('studio_loadout',loadout={'body':'cap'},base=self.view['loadout'])[0],400)
  self.assertEqual(self.send('studio_preset',slot=1,name='Путник',base=self.view['loadout'])[0],200);self.assertEqual(self.view['presets']['1']['head'],'cap');self.assertEqual(self.view['studio']['names']['1'],'Путник')
  self.send('studio_favorite',item='cap',value=True);self.assertEqual(self.view['studio']['favorites'],['cap'])
 def test_bond_only_new_grants_and_corrections(self):
  c=self.db();c.execute('INSERT INTO r45_inventory VALUES(?,?,?,?)',(UID,'fox',1,'test'));c.execute('UPDATE r45_profile SET loadout=? WHERE uid=?',(json.dumps({'pet':'fox'}),UID));c.commit();c.close()
  c=self.db();a.grant(c,UID,'episode','example','one','anime',500,False,'manual');a.grant(c,UID,'episode','example','one','anime',500,False,'manual');a.grant(c,UID,'episode','example','old','anime',1000,True,'csv');c.commit();self.assertEqual(studio.bond(c,UID)['fox']['xp'],500);self.assertEqual(studio.bond(c,UID)['fox']['level'],2)
  c.execute('INSERT INTO r45_voids VALUES(?,?,?,?,?,?)',(UID,'episode','example','one',1,'test'));c.commit();self.assertEqual(studio.bond(c,UID)['fox']['xp'],0);c.close()
 def test_calendar_no_historical(self):
  self.assertEqual(self.view['studio']['days'],{});c=self.db();a.grant(c,UID,'episode','example','one','anime',5,False,'manual');c.commit();c.close();self.send('status');self.assertEqual(sum(x['count'] for x in self.view['studio']['days'].values()),1)
 def test_additive_backup_and_restore(self):
  self.send('studio_appearance',appearance={**studio.DEFAULT,'hair':7});self.send('studio_skill',skill='seeker-1');p=Path(self.tmp.name)/'backup.sqlite3';storage.backup_database(self.path,p);c=storage.connect(p);self.assertEqual(studio.read(c,UID)[1]['appearance']['hair'],7);self.assertEqual(studio.read(c,UID)[1]['skills'],['seeker-1']);c.close()
  # Simulate the 4.5.5 schema by removing only the new tables, then initialize the upgraded copy.
  c=self.db();
  for t in ('r456_studio','r456_bond','r456_claims','r456_secrets'):c.execute('DROP TABLE '+t)
  c.commit();c.close();storage.initialize(self.path);self.assertTrue((self.path.parent/'fortune-before-4.5.6.sqlite3').exists());self.send('status');self.assertEqual(self.view['xp'],5000);self.assertEqual(self.view['studio']['appearance'],studio.DEFAULT)
 def test_targeted_quest_counts_only_selected_work(self):
  c=self.db();rev,state=storage.read_state(c,UID);state['categories']['anime']['items'] += [{'id':'new-target','name':'New Target','status':'current','watch':{'seasons':[]}},{'id':'new-other','name':'New Other','status':'current','watch':{'seasons':[]}}];storage.sync(c,UID,{'action':'put','protocol':450,'rev':rev,'state':state},TOKEN);c.close()
  self.assertEqual(self.send('quest',kind='anime',item='new-target',cat='series')[0],400)
  self.assertEqual(self.send('quest',kind='anime',item='new-target',cat='anime')[0],200)
  c=self.db();q=a.quest_rows(c,UID)[0];sub=json.loads(q[3])[0];other=a.alias(c,UID,'anime','new-other');self.assertTrue(other and sub!=other)
  a.grant(c,UID,'episode',other,'s:1','anime',5,False,'manual');a.grant(c,UID,'episode',sub,'s:1','anime',5,False,'manual');self.assertEqual(a.quest_progress(c,UID,q),1);c.commit();c.close()
 def test_event_and_secret_validation(self):
  self.assertEqual(self.send('studio_look',pose='idle',prize='star-seal',event='')[0],400);self.assertEqual(self.send('studio_look',pose='idle',prize='',event='bloom')[0],400);self.assertEqual(self.send('studio_look',pose='magic',prize='',event='winter')[0],200)
  self.assertEqual(self.send('studio_secret',secret='full-forest')[0],400);self.send('studio_secret',secret='greeting');self.send('studio_secret',secret='greeting');self.assertEqual(self.view['studio']['secrets'].count('greeting'),1)
if __name__=='__main__':unittest.main()
