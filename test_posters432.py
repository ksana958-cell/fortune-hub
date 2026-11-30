import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import storage,poster_watch,catalog
from test_foundation import fixture,UID,TOKEN

def row(i,name,original,poster='https://example.com/cover.jpg'):
    return {'id':str(i),'name':name,'russian':name,'original':original,'poster':poster}
class PosterTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.db=Path(self.t.name)/'db';storage.initialize(self.db)
        self.env=patch.dict(os.environ,{'STEAM_OWNER_ID':UID,'ANIXART_OWNER_ID':UID});self.env.start()
        c=self.open();poster_watch.tables(c);s=fixture();s['categories']['anime']['items']=[{'id':'one','name':'Тайтл','status':'done','anixart':{'original':'Title','status':'completed'},'library':{'meta':{'source':'manual','name':'Тайтл'},'wheel':False}},{'id':'two','name':'Тайтл 2','status':'queue','anixart':{'original':'Title 2nd Season','status':'planned'},'library':{'meta':{'source':'manual','name':'Тайтл 2'},'wheel':True}}];storage.write_state(c,UID,7,s);c.commit();c.close()
    def tearDown(self):self.env.stop();self.t.cleanup()
    def open(self):return storage.connect(self.db)
    def status(self):return poster_watch.action(self.open,UID,{'action':'status'})[1]
    def test_exact_season(self):
        c=self.open();a,b=poster_watch.items(c,UID);c.close();rs=[row(1,'Тайтл','Title'),row(2,'Тайтл 2','Title 2nd Season')];self.assertEqual(poster_watch.match(b,rs)[0][1],'2');self.assertIsNone(poster_watch.match(b,rs[:1])[0]);self.assertIsNone(poster_watch.match(a,[*rs,row(3,'Тайтл','Title')])[0]);self.assertIsNone(poster_watch.match(a,[row(1,'Тайтл','Title','javascript:alert(1)')])[0])
    def test_persistent_and_revision(self):
        c=self.open();before=storage.read_state(c,UID);c.close()
        self.assertTrue(poster_watch.tick(self.open,UID,lambda x:(('https://example.com/'+x['id']+'.jpg','1'),''),100));self.assertEqual(self.status()['counts']['ready'],1)
        self.assertTrue(poster_watch.tick(self.open,UID,lambda x:(('https://example.com/'+x['id']+'.jpg','2'),''),101));self.assertEqual(self.status()['counts']['ready'],2)
        c=self.open();self.assertEqual(storage.read_state(c,UID),before);c.close();self.assertFalse(poster_watch.tick(self.open,UID,now=102));self.assertEqual(poster_watch.action(self.open,'wrong',{'action':'status'})[0],403)
    def test_retry_pause_and_review(self):
        def fail(x):raise HTTPError('https://example.com',429,'rate',{},None)
        self.assertTrue(poster_watch.tick(self.open,UID,fail,100));self.assertEqual(self.status()['counts']['retry'],1);self.assertFalse(poster_watch.tick(self.open,UID,now=101));self.assertTrue(poster_watch.tick(self.open,UID,lambda x:(None,'Ambiguous'),401));self.assertEqual(self.status()['counts']['review'],1)
        poster_watch.action(self.open,UID,{'action':'pause'});self.assertFalse(poster_watch.tick(self.open,UID,now=402));poster_watch.action(self.open,UID,{'action':'retry'});self.assertEqual(self.status()['counts']['pending'],2)
    def test_manual_poster_wins(self):
        def edit(x):
            c=self.open();rev,s=storage.read_state(c,UID);s['categories']['anime']['items'][0]['library']['meta']['poster']='https://example.com/manual.jpg';storage.write_state(c,UID,rev+1,s);c.commit();c.close();return (('https://example.com/auto.jpg','1'),'')
        poster_watch.tick(self.open,UID,edit,100);s=self.status();self.assertNotIn('one',s['posters']);self.assertEqual(s['counts']['ready'],1)
    def test_known_catalog_id(self):
        x={'name':'Anything','library':{'meta':{'source':'shikimori','id':'12'}}}
        with patch.object(catalog,'detail',return_value=row(12,'','')) as call:
            self.assertEqual(poster_watch.lookup(x)[0][1],'12');call.assert_called_once_with('shikimori','12')
    def test_identity_change(self):
        poster_watch.tick(self.open,UID,lambda x:(('https://example.com/auto.jpg','1'),''),100)
        c=self.open();rev,s=storage.read_state(c,UID);s['categories']['anime']['items'][0]['name']='Changed';storage.write_state(c,UID,rev+1,s);c.commit();c.close();self.assertNotIn('one',self.status()['posters']);self.assertEqual(self.status()['counts']['pending'],2)
if __name__=='__main__':unittest.main()
