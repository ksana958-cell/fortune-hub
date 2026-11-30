import unittest
from test_library import LibraryTests
from test_foundation import UID, ACCOUNT
import steam_library as lib
from urllib.error import HTTPError

class HallRefreshTests(LibraryTests):
    def test_nine_perfect_first_batch(self):
        # Screenshot counts, simulated API; no fabricated live-account statistics.
        counts=[1,42,50,55,81,43,49,29,36]
        played=[255822,11904,7332,4434,3660,2046,1812,1806,1128]
        games=[{'appid':9000+i,'name':f'Perfect {i}','playtime_forever':mins} for i,mins in enumerate(played)]
        games += [{'appid':100+i,'name':f'Other {i}','playtime_forever':i%10} for i in range(266)]
        def call(path,**kw):
            if 'GetOwnedGames' in path:return {'response':{'game_count':len(games),'games':games}}
            i=int(kw['appid'])-9000
            n=counts[i] if 0<=i<len(counts) else 2
            return {'playerstats':{'success':True,'achievements':[{'apiname':str(k),'achieved':1 if i>=0 else 0} for k in range(n)]}}
        lib.refresh(self.db,call,self.cfg,self.now)
        lib.scan_batch(self.db,call,self.cfg,self.now,pause=lambda _:None)
        r=self.list()['items'];self.assertEqual(sum(g['perfect'] for g in r),9);self.assertEqual(sum(g['checked']>0 for g in r),12)
    def test_manual_priority_and_isolation(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        self.assertEqual(lib.action(self.db,'222',{'action':'verify','appid':'292030'},self.now)[0],403)
        self.assertEqual(lib.action(self.db,UID,{'action':'verify','appid':'99999'},self.now)[0],404)
        self.assertTrue(lib.action(self.db,UID,{'action':'verify','appid':'292030'},self.now)[1]['queued'])
        self.assertTrue(next(g for g in self.list()['items'] if g['appid']=='292030')['queued'])
        order=[]
        def call(path,**kw):order.append(kw['appid']);return self.call(path,**kw)
        lib.scan_batch(self.db,call,self.cfg,self.now,pause=lambda _:None)
        self.assertEqual(order[0],'292030');self.assertFalse(next(g for g in self.list()['items'] if g['appid']=='292030')['queued'])
        self.assertFalse(lib.action(self.db,UID,{'action':'verify','appid':'292030'},self.now+1)[1]['queued'])
    def test_refresh_requeues_failed_not_fresh(self):
        lib.refresh(self.db,self.call,self.cfg,self.now)
        c=self.db();c.execute("UPDATE f421_library SET status='unavailable', checked=?,due=? WHERE account=? AND app='292030'",(self.now-1300,self.now+86400,ACCOUNT));c.commit();c.close()
        self.assertTrue(lib.action(self.db,UID,{'action':'refresh'},self.now)[1]['queued'])
        c=self.db();self.assertEqual(c.execute("SELECT due FROM f421_library WHERE account=? AND app='292030'",(ACCOUNT,)).fetchone()[0],self.now);c.close()
    def test_additive_schema_migration(self):
        c=self.db();c.execute('ALTER TABLE f421_library DROP COLUMN priority');c.commit();lib.initialize(c);lib.initialize(c);self.assertIn('priority',{r[1] for r in c.execute('PRAGMA table_info(f421_library)')});c.close()

if __name__=='__main__':unittest.main()
