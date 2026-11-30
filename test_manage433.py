import copy, tempfile, unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import storage, main, anime_watch, poster_watch
from test_foundation import fixture, UID, TOKEN
from test_anime_watch import ROWS, export

class ManageTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db';storage.initialize(self.db)
        c=self.open();anime_watch.tables(c);poster_watch.tables(c);c.commit();c.close()
        self.put(0,fixture())
    def tearDown(self): self.tmp.cleanup()
    def open(self): return storage.connect(self.db)
    def read(self):
        with closing(self.open()) as c:return storage.read_state(c,UID)
    def put(self,rev,state):
        with closing(self.open()) as c:return storage.sync(c,UID,{'protocol':433,'action':'put','rev':rev,'state':state},TOKEN)
    def test_rename_trash_restore_and_rating(self):
        rev,s=self.read();x=s['categories']['series']['items'][0];ident=x['id'];r=next(r for r in s['ratings'] if r['itemId']==ident);x['name']=r['name']='New name';x['watch']={'seasons':[{'id':'s','name':'Season','total':12,'seen':5}]};x['library'].update(deleted=True,archived=False,wheel=True)
        code,_=self.put(rev,s);self.assertEqual(code,200);rev,s=self.read();x=s['categories']['series']['items'][0];self.assertTrue(x['library']['archived']);self.assertFalse(x['library']['wheel']);self.assertEqual(x['watch']['seasons'][0]['seen'],5);self.assertEqual(x['id'],ident);self.assertEqual(next(r for r in s['ratings'] if r['itemId']==ident)['name'],'New name');self.assertEqual(len(s['categories']['series']['items']),1)
        x['library'].update(deleted=False,archived=False,wheel=False);self.assertEqual(self.put(rev,s)[0],200)
        rev,s=self.read();self.assertFalse(s['categories']['series']['items'][0]['library']['deleted']);self.assertEqual(s['categories']['series']['items'][0]['id'],ident)
        with closing(self.open()) as c:self.assertTrue({'trashed','restored','renamed'}<={r[0] for r in c.execute('SELECT kind FROM f42_activity WHERE uid=?',(UID,))})
    def test_anixart_reimport_does_not_restore(self):
        rows,_=anime_watch.parse_csv(export(ROWS));rev,s=self.read();anime_watch.merge(s,rows,'all',True);self.assertEqual(self.put(rev,s)[0],200)
        rev,s=self.read();x=next(x for x in s['categories']['anime']['items'] if x.get('anixart') and x['anixart']['status']=='planned');ident=x['id'];x['name']='Personal name';x['library'].update(deleted=True,archived=True,wheel=False);self.assertEqual(self.put(rev,s)[0],200)
        rev,s=self.read();n=len(s['categories']['anime']['items']);result=anime_watch.merge(s,rows,'all');self.assertEqual(result['added'],0);self.assertEqual(len(s['categories']['anime']['items']),n);self.assertEqual(self.put(rev,s)[0],200);_,s=self.read();x=next(x for x in s['categories']['anime']['items'] if x['id']==ident);self.assertEqual(x['name'],'Personal name');self.assertTrue(x['library']['deleted']);self.assertFalse(x['library']['wheel']);
        with closing(self.open()) as c:self.assertNotIn(ident,[x['id'] for x in poster_watch.items(c,UID)])
    def test_old_client_and_stale_write(self):
        rev,s=self.read();old=copy.deepcopy(s);s['categories']['series']['items'][0]['library']['deleted']=True;self.assertEqual(self.put(rev,s)[0],200)
        with patch.object(main,'DB',self.db),patch.object(main,'TOKEN',TOKEN):self.assertEqual(main.sync_action(UID,{'protocol':431,'action':'put','rev':rev+1,'state':old})[0],409)
        self.assertEqual(self.put(rev,old)[0],409)
    def test_invalid_deleted_field(self):
        rev,s=self.read();s['categories']['series']['items'][0]['library']['deleted']='yes';self.assertEqual(self.put(rev,s)[0],400)
