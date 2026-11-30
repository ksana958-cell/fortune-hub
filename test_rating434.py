import copy,tempfile,unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
import storage,main
from test_foundation import fixture,UID,TOKEN
class Rating434Test(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db';storage.initialize(self.db)
  self.assertEqual(self.put(0,fixture())[0],200)
 def tearDown(self):self.tmp.cleanup()
 def put(self,rev,s):
  with closing(storage.connect(self.db)) as c:return storage.sync(c,UID,{'protocol':434,'action':'put','rev':rev,'state':s},TOKEN)
 def read(self):
  with closing(storage.connect(self.db)) as c:return storage.read_state(c,UID)
 def test_external_poster_and_identity_round_trip(self):
  rev,s=self.read();r=s['ratings'][0];r['poster']='https://cdn.example.org/poster.jpg';ident=r['itemId'];self.assertEqual(self.put(rev,s)[0],200);rev,s=self.read();self.assertEqual(s['ratings'][0]['poster'],r['poster']);self.assertEqual(s['ratings'][0]['itemId'],ident)
  with closing(storage.connect(self.db)) as c:self.assertEqual(storage.inline_media(c,UID,s)['ratings'][0]['poster'],r['poster'])
 def test_invalid_posters_are_atomic(self):
  rev,s=self.read()
  for url in ('https://user:pass@cdn.example.org/a.jpg','https:///a.jpg','http://cdn.example.org/a.jpg','https://cdn.example.org/a b.jpg','javascript:alert(1)'):
   bad=copy.deepcopy(s);bad['ratings'][0]['poster']=url;self.assertEqual(self.put(rev,bad)[0],400);self.assertEqual(self.read(),(rev,s))
 def test_old_client_blocked(self):
  rev,s=self.read()
  with patch.object(main,'DB',self.db),patch.object(main,'TOKEN',TOKEN):self.assertEqual(main.sync_action(UID,{'protocol':433,'action':'put','rev':rev,'state':s})[0],409)
