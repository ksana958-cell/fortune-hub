import unittest
from urllib.error import HTTPError
from test_library import LibraryTests
from test_foundation import UID, ACCOUNT
import steam_library as lib

class DiagnosticTests(LibraryTests):
    def test_single_http500_does_not_block_following_games(self):
        games=[{'appid':9000+i,'name':f'Game {i}','playtime_forever':100-i} for i in range(10)]
        def call(path,**kw):
            if 'GetOwnedGames' in path:return {'response':{'game_count':len(games),'games':games}}
            if kw['appid']=='9003':raise HTTPError('https://api.steampowered.com/',500,'error',{},None)
            return {'playerstats':{'success':True,'achievements':[{'apiname':'A','achieved':1}]}}
        lib.refresh(self.db,call,self.cfg,self.now)
        lib.scan_batch(self.db,call,self.cfg,self.now,pause=lambda _:None)
        rows=self.list()['items'];self.assertEqual(sum(r['perfect'] for r in rows),9)
        bad=next(r for r in rows if r['appid']=='9003');self.assertIn('HTTP 500',bad['diagnostic']);self.assertGreater(bad['checked'],0)
        c=self.db();self.assertGreater(c.execute('SELECT due FROM f421_library WHERE app="9003"').fetchone()[0],self.now);c.close()
    def test_three_500_circuit_breaker_advances(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        def bad(*a,**k):raise HTTPError('https://api.steampowered.com/',500,'error',{},None)
        lib.scan_batch(self.db,bad,self.cfg,self.now,pause=lambda _:None)
        self.assertEqual(sum(r['checked']>0 for r in self.list()['items']),3)
        c=self.db();self.assertGreater(lib.meta(c,ACCOUNT)['stats_pause'],self.now);c.close()
    def test_alternate_requires_complete_schema(self):
        def alt(path,**kw):
            if 'GetPlayerAchievements' in path:raise HTTPError('https://api.steampowered.com/',403,'no stats',{},None)
            if 'GetUserStatsForGame' in path:return {'playerstats':{'steamID':self.cfg[1],'achievements':[{'name':'A','achieved':1},{'name':'B','achieved':1}]}}
            return {'game':{'availableGameStats':{'achievements':[{'name':'A','displayName':'One'},{'name':'B'}]}}}
        notes=[];r=lib.player_stats(alt,*self.cfg[:2],'9000',notes);self.assertEqual(r['earned'],2);self.assertIn('OK',notes[-1]);self.assertEqual(r['achievements'][0]['name'],'One')
        def partial(path,**kw):
            if 'GetUserStatsForGame' in path:return {'playerstats':{'achievements':[{'name':'A','achieved':1}]}}
            return alt(path,**kw)
        self.assertIsNone(lib.player_stats(partial,*self.cfg[:2],'9000'))
    def test_recheck_played(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        c=self.db();c.execute('UPDATE f421_library SET due=?',(self.now+86400,));c.commit();c.close()
        r=lib.action(self.db,UID,{'action':'recheck_played'},self.now)[1];self.assertEqual(r['count'],274)
        self.assertFalse(lib.action(self.db,UID,{'action':'recheck_played'},self.now+1)[1]['queued'])
        self.assertEqual(lib.action(self.db,'222',{'action':'recheck_played'},self.now)[0],403)
        self.assertEqual(sum(x['queued'] for x in self.list()['items']),274)
    def test_one_time_repair(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        c=self.db();c.execute('UPDATE f421_library SET due=?',(self.now+86400,));c.commit();c.close()
        from unittest.mock import patch
        with patch.object(lib,'scan_batch'):
            lib.tick(self.db,self.call,self.now)
            self.assertEqual(sum(x['queued'] for x in self.list()['items']),274)
            c=self.db();c.execute('UPDATE f421_library SET priority=0');c.commit();c.close()
            lib.tick(self.db,self.call,self.now+1)
            self.assertEqual(sum(x['queued'] for x in self.list()['items']),0)
