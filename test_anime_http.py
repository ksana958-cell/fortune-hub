"""Signed HTTP integration with a synthetic export; no private data fixtures."""
import hashlib,hmac,json,tempfile,time,threading,unittest,os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from unittest.mock import patch
import main,storage,anime_watch,steam_library
from test_foundation import UID,TOKEN,fixture
from test_anime_watch import ROWS,export
class AnimeHTTPTest(unittest.TestCase):
 def test_private_import(self):
  with tempfile.TemporaryDirectory() as d:
   db=Path(d)/'db.sqlite3';storage.initialize(db);c=storage.connect(db);steam_library.initialize(c);anime_watch.tables(c);c.execute('CREATE TABLE f43_version(version INTEGER PRIMARY KEY)');c.execute('INSERT INTO f43_version VALUES(43)');c.commit();c.close()
   def signed(uid):
    fields={'user':json.dumps({'id':int(uid)}),'auth_date':str(int(time.time()))};secret=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest();fields['hash']=hmac.new(secret,'\n'.join(f'{k}={v}' for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest();return urlencode(fields)
   init=signed(UID)
   with patch.object(main,'TOKEN',TOKEN),patch.object(main,'DB',db),patch.dict(os.environ,{'STEAM_OWNER_ID':UID,'ANIXART_OWNER_ID':UID,'ANIXART_PUBLIC_SYNC':'0'}):
    server=main.ThreadingHTTPServer(('127.0.0.1',0),main.Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base='http://127.0.0.1:'+str(server.server_port)
    def post(path,data,auth=init):
     r=Request(base+path,data=json.dumps({'initData':auth,'protocol':440,**data}).encode(),headers={'Content-Type':'application/json'})
     try:
      with urlopen(r,timeout=10) as f:return f.status,json.load(f)
     except HTTPError as e:return e.code,json.load(e)
    try:
     for path in ('/','/health','/anime431.js?v=431','/app.js?v=431'):
      with urlopen(base+path,timeout=5) as f:self.assertEqual(f.status,200);self.assertTrue(f.read())
     self.assertEqual(post('/api/anime-watch',{'action':'status'},'invalid')[0],401)
     self.assertEqual(post('/api/anime-watch',{'action':'status'},signed('987'))[0],403)
     code,r=post('/api/sync',{'action':'put','rev':0,'state':fixture()});self.assertEqual(code,200)
     self.assertEqual(post('/api/anime-watch',{'action':'configure','profile':'9999','mode':'manual','enabled':False})[0],200)
     code,imp=post('/api/anime-watch',{'action':'import','rev':r['rev'],'csv':export(ROWS)});self.assertEqual(code,200);self.assertEqual(imp['result']['total'],5)
     self.assertEqual(post('/api/anime-watch',{'action':'status'})[1]['collection']['rated'],2)
     self.assertEqual(post('/api/sync',{'action':'put','protocol':43,'rev':imp['rev'],'state':fixture()})[0],409)
     code,again=post('/api/anime-watch',{'action':'import','rev':imp['rev'],'csv':export(ROWS)});self.assertEqual(code,200);self.assertEqual(again['rev'],imp['rev']);self.assertEqual(again['result']['added'],0)
    finally:server.shutdown();server.server_close();t.join(timeout=3)
if __name__=='__main__':unittest.main()
