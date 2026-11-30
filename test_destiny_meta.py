import tempfile,unittest,os,json
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import storage,poster_watch,destiny_meta
from test_foundation import fixture,UID,TOKEN
class MetaTest(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db.sqlite3';storage.initialize(self.db);self.env=patch.dict(os.environ,{'ANIXART_OWNER_ID':UID});self.env.start();s=fixture();s['categories']['anime']['items']=[{'id':'one','name':'Title','status':'queue','library':{'wheel':False,'meta':{'source':'shikimori','id':'123'}}},{'id':'two','name':'No identity','status':'queue','library':{'wheel':False,'meta':{'source':'manual'}}}];s['categories']['games']['items']=[];s['ratings']=[];c=self.open();self.assertEqual(storage.sync(c,UID,{'action':'put','protocol':440,'rev':0,'state':s},TOKEN)[0],200);poster_watch.tables(c);c.commit();c.close()
 def tearDown(self):self.env.stop();self.tmp.cleanup()
 def open(self):return storage.connect(self.db)
 def action(self,op):return destiny_meta.action(self.open,UID,{'action':op})
 def fetch(self,src,sid):return {'source':src,'id':sid,'genres':['Drama'],'runtime':24,'seasons':[{'total':12}]}
 def test_cache_uses_linked_id_and_separate_rev(self):
  self.assertEqual(self.action('status')[1]['linked'],1);self.assertFalse(destiny_meta.tick(self.open,UID,self.fetch,now=1));self.action('start');self.assertTrue(destiny_meta.tick(self.open,UID,self.fetch,now=1));r=self.action('status')[1];self.assertEqual(r['ready'],1);self.assertEqual(r['items']['anime']['one']['genres'],['Drama']);self.assertEqual(r['items']['anime']['one']['episodes'],12);c=self.open();self.assertEqual(c.execute('SELECT rev FROM f42_users WHERE uid=?',(UID,)).fetchone()[0],1);c.close();self.assertEqual(destiny_meta.action(self.open,'wrong',{'action':'status'})[0],403)
 def test_mismatch_and_old_cache(self):
  self.action('start');self.assertTrue(destiny_meta.tick(self.open,UID,lambda *a:{'source':'shikimori','id':'999','genres':['Wrong']},now=1));self.assertEqual(self.action('status')[1]['ready'],0);self.assertTrue(destiny_meta.tick(self.open,UID,self.fetch,now=3602));self.assertEqual(self.action('status')[1]['ready'],1)
  def unavailable(*a):raise HTTPError('https://shikimori.io',429,'limit',{},None)
  self.assertTrue(destiny_meta.tick(self.open,UID,unavailable,now=3602+31*86400));r=self.action('status')[1];self.assertEqual(r['errors'],1);self.assertEqual(r['items']['anime']['one']['genres'],['Drama']);self.assertTrue(r['items']['anime']['one']['stale'])
 def test_exact_poster_match_and_identity_invalidation(self):
  c=self.open();raw=c.execute("SELECT payload FROM f42_items WHERE uid=? AND cat='anime' AND id='two'",(UID,)).fetchone()[0];x=json.loads(raw);c.execute('INSERT INTO f432_posters VALUES(?,?,?,?,?,?,?,?,?)',(UID,'two',poster_watch.identity(x),'ready','https://example.test/cover.jpg','456','',1,0));c.commit();c.close();self.assertEqual(self.action('status')[1]['linked'],2);self.action('start');destiny_meta.tick(self.open,UID,self.fetch,now=1);destiny_meta.tick(self.open,UID,self.fetch,now=30);self.assertEqual(self.action('status')[1]['ready'],2)
  c=self.open();x['name']='Changed';c.execute("UPDATE f42_items SET payload=? WHERE uid=? AND cat='anime' AND id='two'",(json.dumps(x),UID));c.commit();c.close();self.assertEqual(self.action('status')[1]['linked'],1);self.assertNotIn('two',self.action('status')[1]['items']['anime'])
