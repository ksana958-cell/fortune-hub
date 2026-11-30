import unittest
from test_library import LibraryTests
import storage, steam_library as lib
from test_foundation import UID, ACCOUNT, TOKEN

class HallTests(LibraryTests):
    def test_perfect_projection_and_new_achievement(self):
        c=self.db();rev,s=storage.read_state(c,UID);item=s['categories']['games']['items'][0];item['status']='queue';item['game']['appId']='';storage.write_state(c,UID,rev,s);c.commit();c.close()
        lib.refresh(self.db,self.call,self.cfg,self.now)
        c=self.db();snap={'total':2,'earned':2,'achievements':[{'key':'A','name':'A','done':True},{'key':'B','name':'B','done':True}]};storage.record_steam(c,ACCOUNT,'292030',snap,100);c.commit()
        rev,raw=storage.read_state(c,UID);projected=storage.project(c,UID,raw);g=projected['categories']['games']['items'][0]['game'];self.assertTrue(g['steamPerfect']);self.assertTrue(g['autoApp']);self.assertEqual(g['appId'],'292030');self.assertEqual(projected['categories']['games']['items'][0]['status'],'queue');self.assertEqual(rev,7);self.assertEqual(raw['ratings'],projected['ratings']);c.close()
        self.assertTrue(next(g for g in self.list()['items'] if g['appid']=='292030')['perfect'])
        c=self.db();storage.record_steam(c,ACCOUNT,'292030',{'total':0,'earned':0,'achievements':[]},200);c.commit();self.assertTrue(storage.project(c,UID,raw)['categories']['games']['items'][0]['game']['steamPerfect']);storage.record_steam(c,ACCOUNT,'292030',{'total':3,'earned':2,'achievements':snap['achievements']+[{'key':'C','name':'C','done':False}]},300);c.commit();self.assertFalse(storage.project(c,UID,raw)['categories']['games']['items'][0]['game']['steamPerfect']);c.close();self.assertFalse(next(g for g in self.list()['items'] if g['appid']=='292030')['perfect'])
    def test_strict_snapshot(self):
        for s in ({},{'total':0,'earned':0,'achievements':[]},{'total':1,'earned':1,'achievements':[]},{'total':2,'earned':2,'achievements':[{'key':'x','done':True}]*2},{'total':1,'earned':1,'achievements':[{'key':'x','done':False}]}):self.assertFalse(storage.steam_perfect(s))
        self.assertTrue(storage.steam_perfect({'total':1,'earned':1,'achievements':[{'key':'x','done':True}]}))
    def test_manual_not_verified(self):
        c=self.db();rev,s=storage.read_state(c,UID);g=s['categories']['games']['items'][0]['game'];g.update(total=1,earned=1,steamPerfect=True,steamVerified=True);storage.write_state(c,UID,rev,s);c.commit();self.assertFalse(storage.project(c,UID,s)['categories']['games']['items'][0]['game']['steamPerfect']);c.close()

# Only the three new tests here, without re-running all inherited tests.
if __name__=='__main__':unittest.main()
