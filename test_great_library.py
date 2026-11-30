import unittest,tempfile,os,time,threading,concurrent.futures,copy
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
import storage,steam_library,catalog,main
from steam_queue import SteamQueue
from test_foundation import fixture,UID,SID,TOKEN,ACCOUNT

class GreatLibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db.sqlite3';self.env=patch.dict(os.environ,{'STEAM_API_KEY':'fake','STEAM_ID64':SID,'STEAM_OWNER_ID':UID});self.env.start();storage.initialize(self.path)
        c=self.db();steam_library.initialize(c);c.execute('INSERT INTO states VALUES(?,?,?)',(UID,7,storage.dump(fixture())));c.commit();storage.sync(c,UID,{'action':'get','protocol':42},TOKEN);c.close();self.cfg=('fake',SID,UID);self.now=int(time.time())
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def db(self):return storage.connect(self.path)
    def test_paged_library_and_owner(self):
        rows=[{'appid':100+i,'name':f'Game {i:03}','playtime_forever':i*60} for i in range(275)]
        self.assertTrue(steam_library.refresh(self.db,lambda *a,**k:{'response':{'game_count':len(rows),'games':rows}},self.cfg,self.now))
        q={'action':'page','page':0,'limit':24,'filter':'steam','sort':'hours'}
        status,a=steam_library.action(self.db,UID,q);self.assertEqual(status,200);self.assertEqual(len(a['items']),24);self.assertEqual(a['total'],275);self.assertEqual(a['items'][0]['appid'],'374');self.assertEqual(a['summary']['unknown'],275)
        _,b=steam_library.action(self.db,UID,{**q,'page':1});self.assertFalse({x['appid'] for x in a['items']}&{x['appid'] for x in b['items']});self.assertEqual(steam_library.action(self.db,'999',q)[0],403)
    def test_paged_achievements(self):
        steam_library.refresh(self.db,lambda *a,**k:{'response':{'game_count':1,'games':[{'appid':292030,'name':'Game','playtime_forever':1}]}},self.cfg,self.now)
        ach=[{'key':str(i),'name':str(i),'done':True} for i in range(1201)];c=self.db();storage.record_steam(c,ACCOUNT,'292030',{'total':len(ach),'earned':len(ach),'achievements':ach},self.now*1000);c.commit();c.close()
        _,r=steam_library.action(self.db,UID,{'action':'detail','appid':'292030','page':24,'limit':50});self.assertEqual(r['count'],1201);self.assertEqual(len(r['achievements']),1);self.assertEqual(r['achievements'][0]['key'],'1200')
    def test_migration_and_backup(self):
        c=self.db();rev,s=storage.read_state(c,UID);s['ratings'].append({'id':'orphan','name':'New watched title','category':'series','tier':1,'poster':'','itemId':''});storage.write_state(c,UID,rev,s);c.commit();storage.backup_database(self.path,self.path.parent/'before.sqlite3');c.execute('BEGIN IMMEDIATE');self.assertTrue(storage.migrate43(c,UID));c.commit();r,t=storage.read_state(c,UID);self.assertEqual(r,rev+1);x=next(x for x in t['categories']['series']['items'] if x['name']=='New watched title');self.assertFalse(x['library']['wheel']);self.assertEqual(x['status'],'queue');self.assertEqual(t['ratings'][-1]['itemId'],x['id']);c.execute('BEGIN IMMEDIATE');self.assertFalse(storage.migrate43(c,UID));c.commit();c.close();old=storage.connect(self.path.parent/'before.sqlite3');self.assertEqual(storage.read_state(old,UID)[0],rev);old.close()
    def test_metadata_roundtrip_and_duplicate(self):
        c=self.db();rev,s=storage.read_state(c,UID);x=s['categories']['games']['items'][0];x['library']={'wheel':False,'favorite':True,'archived':False,'meta':{'source':'steam','id':'292030','genres':['RPG'],'poster':'https://example.com/poster.jpg'}}
        code,r=storage.sync(c,UID,{'protocol':43,'action':'put','rev':rev,'state':s},TOKEN);self.assertEqual(code,200);self.assertTrue(r['state']['categories']['games']['items'][0]['library']['favorite']);d=copy.deepcopy(r['state']);y=copy.deepcopy(d['categories']['games']['items'][0]);y['id']='duplicate-game';d['categories']['games']['items'].append(y);code,_=storage.sync(c,UID,{'protocol':43,'action':'put','rev':r['rev'],'state':d},TOKEN);self.assertEqual(code,400);self.assertEqual(storage.read_state(c,UID)[0],r['rev']);c.close()
    def test_alternate_after_http500(self):
        def call(path,**p):
            if 'GetPlayerAchievements' in path:raise HTTPError('https://api.steampowered.com/',500,'error',{},None)
            if 'GetUserStatsForGame' in path:return {'playerstats':{'steamID':SID,'achievements':[{'name':'one','achieved':1}]}}
            return {'game':{'availableGameStats':{'achievements':[{'name':'one'}]}}}
        notes=[];v=steam_library.player_stats(call,'fake',SID,'123',notes);self.assertEqual(v['earned'],1);self.assertEqual(v['source'],'GetUserStatsForGame');self.assertIn('HTTP 500',notes[0])
    def test_incomplete_primary_cannot_mark_perfect(self):
        def call(path,**p):
            if 'GetPlayerAchievements' in path:return {'playerstats':{'success':True,'achievements':[{'apiname':'A','achieved':1}]}}
            if 'GetUserStatsForGame' in path:return {'playerstats':{'achievements':[{'name':'A','achieved':1}]}}
            return {'game':{'availableGameStats':{'achievements':[{'name':'A'},{'name':'B'}]}}}
        self.assertIsNone(steam_library.player_stats(call,'fake',SID,'123'))
    def test_shared_queue_serial_and_cache(self):
        active=0;peak=0;hits=[];lock=threading.Lock()
        def transport(path,**p):
            nonlocal active,peak
            with lock:active+=1;peak=max(peak,active);hits.append(path)
            time.sleep(.015)
            with lock:active-=1
            return {'path':path}
        q=SteamQueue(transport,interval=0)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(lambda i:q('test'+str(i%2)),range(4)))
        self.assertEqual(peak,1);self.assertEqual(len(hits),2)
    def test_tmdb_seasons_and_imdb_link(self):
        with patch.object(catalog,'tmdb',return_value={'id':5,'name':'Show','first_air_date':'2022-01-02','seasons':[{'season_number':0,'episode_count':3},{'season_number':1,'episode_count':10}],'external_ids':{'imdb_id':'tt1234567'},'poster_path':'/abc.jpg'}):
            d=catalog.detail('tmdb','5');self.assertEqual(d['seasons'][0]['total'],10);self.assertEqual(len(d['seasons']),1);self.assertEqual(d['links']['IMDb'],'https://www.imdb.com/title/tt1234567/');self.assertEqual(d['year'],2022)
    def test_shiki_graphql_fixture(self):
        data={'data':{'animes':[{'id':'1','name':'Title','russian':'Название','episodes':12,'genres':[{'russian':'Драма'}],'poster':{'mainUrl':'https://example.com/x.jpg'}}]}}
        with patch.object(catalog,'http',return_value=data):
            r=catalog.search('shikimori','Название')[0];self.assertEqual(r['seasons'][0]['total'],12);self.assertEqual(r['genres'],['Драма'])
    def test_kinopoisk_and_imdb_optional_keys(self):
        with patch.dict(os.environ,{'KINOPOISK_API_KEY':'','OMDB_API_KEY':''}):
            for provider in ('kinopoisk','imdb'):
                code,r=catalog.action({'action':'search','source':provider,'query':'title'});self.assertEqual(code,400);self.assertFalse(r['ok'])
    def test_catalog_disabled_and_invalid_id(self):
        with patch.dict(os.environ,{'ANIMELIB_METADATA':'0'}):self.assertEqual(catalog.action({'source':'animelib','action':'search','query':'anything'})[0],400)
        self.assertEqual(catalog.action({'source':'tmdb','action':'detail','id':'https://localhost'})[0],400)
        self.assertEqual(main.catalog_action('not-owner',{'source':'tmdb','action':'search','query':'foo'})[0],403)

if __name__=='__main__':unittest.main()
