import os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import storage, steam_library as lib, steam_monitor, main
from test_foundation import fixture, UID, SID, TOKEN, ACCOUNT

class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db.sqlite3';self.env=patch.dict(os.environ,{'STEAM_API_KEY':'fake','STEAM_ID64':SID,'STEAM_OWNER_ID':UID});self.env.start();storage.initialize(self.path)
        c=self.db();lib.initialize(c);c.execute('INSERT INTO states VALUES(?,?,?)',(UID,7,storage.dump(fixture())));c.commit();c.close()
        self.now=int(time.time());self.cfg=steam_monitor.config()
        c=self.db();storage.sync(c,UID,{'action':'get','protocol':42},TOKEN);c.close()
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def db(self):return storage.connect(self.path)
    def owned(self,n=275):return [{'appid':292030 if i==0 else i+10000,'name':'The Witcher 3: Wild Hunt' if i==0 else f'Game {i}','playtime_forever':60*i,'rtime_last_played':123} for i in range(n)]
    def call(self,path,**kwargs):
        if 'GetOwnedGames' in path:return {'response':{'game_count':275,'games':self.owned()}}
        return {'playerstats':{'success':True,'achievements':[{'apiname':'A','achieved':1,'name':'First','unlocktime':123},{'apiname':'B','achieved':0,'name':'Second'}]}}
    def list(self):return lib.action(self.db,UID,{'action':'list'},self.now)[1]
    def test_import_275_not_queue(self):
        self.assertTrue(lib.refresh(self.db,self.call,self.cfg,self.now));r=self.list();self.assertEqual(len(r['items']),275);self.assertEqual(sum(g['minutes'] for g in r['items']),sum(i*60 for i in range(275)));self.assertEqual(next(g for g in r['items'] if g['appid']=='292030')['linked']['id'],'game-1')
        for i in range(24):lib.scan_batch(self.db,self.call,self.cfg,self.now,pause=lambda _:None)
        r=self.list();self.assertEqual(sum(g['checked']>0 for g in r['items']),275);self.assertEqual(sum(g['earned'] for g in r['items']),275)
        c=self.db();rev,s=storage.read_state(c,UID);self.assertEqual(rev,7);self.assertEqual(len(s['categories']['games']['items']),1);c.close()
    def test_partial_and_empty_response(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        for bad in ({'response':{}},{'response':{'game_count':0}},{'response':{'game_count':2,'games':self.owned(1)}}):
            self.assertFalse(lib.refresh(self.db,lambda *a,**k:bad,self.cfg,self.now+1));self.assertEqual(len([x for x in self.list()['items'] if x['visible']]),275)
    def test_owner_only_and_cooldown(self):
        self.assertEqual(lib.action(self.db,'222',{'action':'list'})[0],403);self.assertTrue(lib.action(self.db,UID,{'action':'refresh'},self.now)[1]['queued']);self.assertFalse(lib.action(self.db,UID,{'action':'refresh'},self.now+1)[1]['queued'])
    def test_new_and_missing_titles(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        games=self.owned(2);games.append({'appid':999,'name':'New game','playtime_forever':0});lib.refresh(self.db,lambda *a,**k:{'response':{'game_count':3,'games':games}},self.cfg,self.now+1);r=self.list();self.assertEqual(len([x for x in r['items'] if x['visible']]),3);self.assertEqual(len(r['items']),276)
    def test_unknown_does_not_zero(self):
        lib.refresh(self.db,lambda *a,**k:{'response':{'game_count':1,'games':self.owned(1)}},self.cfg,self.now);lib.scan_batch(self.db,self.call,self.cfg,self.now,pause=lambda _:None)
        lib.scan_batch(self.db,lambda *a,**k:{'playerstats':{'success':False}},self.cfg,self.now+8*86400,pause=lambda _:None);g=self.list()['items'][0];self.assertEqual(g['earned'],1);self.assertEqual(g['status'],'unavailable')
    def test_schema_not_fake_user_achievement(self):
        lib.refresh(self.db,lambda *a,**k:{'response':{'game_count':1,'games':self.owned(1)}},self.cfg,self.now)
        def call(path,**k):
            if 'GetPlayerAchievements' in path:raise HTTPError('https://api.steampowered.com/',403,'no stats',{},None)
            return {'game':{'availableGameStats':{'achievements':[{'name':'one'},{'name':'two'}]}}}
        lib.scan_batch(self.db,call,self.cfg,self.now,pause=lambda _:None);g=self.list()['items'][0];self.assertEqual(g['schema_total'],2);self.assertIsNone(g['earned']);self.assertEqual(g['status'],'schema_only')
    def test_429_pause(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        def call(*a,**k):raise HTTPError('https://api.steampowered.com/',429,'limited',{},None)
        self.assertFalse(lib.scan_batch(self.db,call,self.cfg,self.now,pause=lambda _:None));c=self.db();self.assertGreater(lib.meta(c,ACCOUNT)['stats_pause'],self.now);c.close()
    def test_independent_timestamps(self):
        c=self.db();storage.record_steam(c,ACCOUNT,'292030',{'total':1,'earned':1,'achievements':[{'key':'x','name':'x','done':True}]},200);storage.record_steam(c,ACCOUNT,'292030',{'hours':12},100);g,_=storage.steam_snapshot(c,ACCOUNT,'292030');self.assertEqual(g['hours'],12);self.assertEqual(g['earned'],1);c.close()
    def test_detail_and_account_isolation(self):
        lib.refresh(self.db,self.call,self.cfg,self.now);self.assertEqual(lib.action(self.db,UID,{'action':'detail','appid':'292030'})[0],200)
        self.assertEqual(lib.action(self.db,UID,{'action':'detail','appid':'99999'})[0],404)
        with patch.dict(os.environ,{'STEAM_ID64':'76561198000000001'}):self.assertEqual(self.list()['items'],[])

if __name__=='__main__':unittest.main()
