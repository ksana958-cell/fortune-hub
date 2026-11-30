import hashlib,hmac,json,tempfile,time,threading,unittest,os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from unittest.mock import patch
import main,storage,steam_library
from test_foundation import UID,TOKEN,fixture
class HTTP43Test(unittest.TestCase):
 def test_http_and_protocol(self):
    with tempfile.TemporaryDirectory() as d:
      db=Path(d)/'db.sqlite3';storage.initialize(db);c=storage.connect(db);steam_library.initialize(c);c.execute('CREATE TABLE f43_version(version INTEGER PRIMARY KEY)');c.execute('INSERT INTO f43_version VALUES(43)');c.commit();c.close()
      fields={'user':json.dumps({'id':int(UID)}),'auth_date':str(int(time.time()))};secret=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest();fields['hash']=hmac.new(secret,'\n'.join(f'{k}={v}' for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest();init=urlencode(fields)
      with patch.object(main,'TOKEN',TOKEN),patch.object(main,'DB',db),patch.dict(os.environ,{'STEAM_OWNER_ID':UID}):
        server=main.ThreadingHTTPServer(('127.0.0.1',0),main.Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base='http://127.0.0.1:'+str(server.server_port)
        def post(path,data):
          r=Request(base+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json'})
          try:
            with urlopen(r,timeout=5) as f:return f.status,json.load(f)
          except HTTPError as e:return e.code,json.load(e)
        try:
          for path in ('/','/health','/app.js?v=430','/library43.js?v=430','/library43.css?v=430'):
            with urlopen(base+path,timeout=5) as f:self.assertEqual(f.status,200);self.assertTrue(f.read())
          self.assertEqual(post('/api/sync',{'initData':'invalid','protocol':43,'action':'get'})[0],401)
          code,r=post('/api/sync',{'initData':init,'protocol':43,'action':'get'});self.assertEqual(code,200)
          state=fixture();code,r=post('/api/sync',{'initData':init,'protocol':434,'action':'put','rev':r['rev'],'state':state});self.assertEqual(code,200)
          self.assertEqual(post('/api/sync',{'initData':init,'protocol':42,'action':'put','rev':r['rev'],'state':state})[0],409)
          with patch.object(main.catalog,'action',return_value=(200,{'ok':True,'items':[]})):
            self.assertEqual(post('/api/catalog',{'initData':init,'protocol':43,'action':'search','source':'tmdb','query':'test'})[0],200)
        finally:server.shutdown();server.server_close();t.join(timeout=3)
if __name__=='__main__':unittest.main()
