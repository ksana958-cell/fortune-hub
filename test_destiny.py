import json,tempfile,unittest,sqlite3,hashlib,hmac,time,threading
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from unittest.mock import patch
import storage,destiny,main
from test_foundation import fixture,UID,TOKEN
class DestinyTest(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/'db.sqlite3';storage.initialize(self.db)
 def tearDown(self):self.tmp.cleanup()
 def open(self):return storage.connect(self.db)
 def runop(self,op='get',cat='games',uid=UID,rev=0,p=None):return destiny.action(self.open,uid,{'action':op,'cat':cat,'rev':rev,'profile':p})
 def sample(self):return {'version':1,'settings':{'mode':'ai','strength':65,'context':'session-1','genre':'RPG','limit':12},'events':[{'id':'one','a':'a','b':'b','kind':'pair','scope':'long','at':1,'y':1,'v':[0,.4,0,0,0,0]}],'excluded':{'c':1000},'estimates':{'a':600},'presets':[{'name':'Evening','settings':{'mode':'ai'}}]}
 def test_owner_category_restart(self):
    self.assertIsNone(self.runop()[1]['profile']);p=self.sample();code,r=self.runop('put',p=p);self.assertEqual(code,200);self.assertEqual(r['rev'],1);self.assertEqual(self.runop()[1]['profile']['events'][0]['a'],'a');self.assertIsNone(self.runop(cat='anime')[1]['profile']);self.assertIsNone(self.runop(uid='2')[1]['profile'])
 def test_conflict_and_noop(self):
    p=self.sample();self.assertEqual(self.runop('put',p=p)[0],200);self.assertEqual(self.runop('put',p=p)[0],409);self.assertEqual(self.runop('put',rev=1,p=p)[1]['rev'],1);p['events']=[];self.assertEqual(self.runop('put',rev=1,p=p)[1]['rev'],2)
 def test_validation(self):
    for key,v in [('events',[{'bad':'thing'}]),('settings',{'strength':float('nan')}),('settings',{'mode':'fake'}),('estimates',{'a':-1}),('presets',[{'name':'','settings':{}}]),('excluded',{'__proto__':float('inf')})]:
        p=self.sample();p[key]=v;self.assertEqual(self.runop('put',p=p)[0],400)
    self.assertIsNone(self.runop()[1]['profile'])
 def test_collection_revision_unchanged_and_backup(self):
    c=self.open();code,r=storage.sync(c,UID,{'action':'put','protocol':440,'rev':0,'state':fixture()},TOKEN);self.assertEqual(code,200);before=storage.sync(c,UID,{'action':'get','protocol':440},TOKEN)[1];c.close();storage.backup_database(self.db,self.db.parent/'before.sqlite3');self.assertEqual(self.runop('put',p=self.sample())[0],200);c=self.open();after=storage.sync(c,UID,{'action':'get','protocol':440},TOKEN)[1];c.close();self.assertEqual(before,after);storage.backup_database(self.db,self.db.parent/'after.sqlite3');c=sqlite3.connect(self.db.parent/'after.sqlite3');self.assertEqual(c.execute('SELECT rev FROM f44_destiny').fetchone()[0],1);c.close()
 def test_signed_http(self):
    fields={'user':json.dumps({'id':int(UID)}),'auth_date':str(int(time.time()))};secret=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest();fields['hash']=hmac.new(secret,'\n'.join(f'{k}={v}' for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest();init=urlencode(fields)
    with patch.object(main,'TOKEN',TOKEN),patch.object(main,'DB',self.db):
      server=main.ThreadingHTTPServer(('127.0.0.1',0),main.Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base='http://127.0.0.1:'+str(server.server_port)
      def post(data,auth=init):
        req=Request(base+'/api/destiny',data=json.dumps({'initData':auth,**data}).encode(),headers={'Content-Type':'application/json'})
        try:
          with urlopen(req,timeout=5) as f:return f.status,json.load(f)
        except HTTPError as e:return e.code,json.load(e)
      try:
        self.assertEqual(post({'action':'get','cat':'games'},'bad')[0],401);self.assertEqual(post({'action':'get','cat':'games'})[0],200);self.assertEqual(post({'action':'put','cat':'games','rev':0,'profile':self.sample()})[0],200);self.assertEqual(post({'action':'get','cat':'games'})[1]['rev'],1)
        for path in ('/destiny.js?v=440','/destiny.css?v=440'):
          with urlopen(base+path,timeout=5) as f:self.assertEqual(f.status,200);self.assertTrue(f.read())
      finally:server.shutdown();server.server_close();t.join(timeout=3)
