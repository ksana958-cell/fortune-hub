import copy, csv, io, os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import storage, anime_watch as ax, main, steam_monitor
from test_foundation import fixture,UID,TOKEN,SID

def export(rows):
    s=io.StringIO();w=csv.writer(s);w.writerow(ax.HEADER)
    for i,(name,original,status,fav,rating) in enumerate(rows,1):w.writerow([i,name,original,'Alias', 'Добавлено' if fav else 'Не добавлено',status,str(rating)+' из 5' if rating else 'Не оценено'])
    return s.getvalue()
ROWS=[('Аниме 1','Anime 1','В планах',True,5),('Аниме 1','Anime 1 Season 2','Просмотрено',False,4),('Аниме 3','Anime 3','Отложено',False,None),('Аниме 4','Anime 4','Смотрю',False,None),('Аниме 5','Anime 5','Брошено',False,None)]

class AnimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'db.sqlite3';storage.initialize(self.path)
        self.env=patch.dict(os.environ,{'STEAM_OWNER_ID':UID,'STEAM_API_KEY':'fake','STEAM_ID64':SID,'ANIXART_PUBLIC_SYNC':'0'},clear=False);self.env.start()
        c=self.db();ax.tables(c);c.commit();storage.sync(c,UID,{'protocol':431,'action':'put','rev':0,'state':fixture()},TOKEN);c.close()
    def tearDown(self):self.env.stop();self.tmp.cleanup()
    def db(self):return storage.connect(self.path)
    def act(self,op,**kw):return ax.action(self.db,UID,{'action':op,**kw},TOKEN)
    def read(self):
        c=self.db();r=storage.read_state(c,UID);c.close();return r
    def imp(self,rows=ROWS):return self.act('import',csv=export(rows),rev=self.read()[0])
    def mode(self,m):return self.act('configure',profile='9999',mode=m,enabled=False)
    def test_import_identity_and_preserve(self):
        old=self.read()[1];status,r=self.imp();self.assertEqual(status,200);self.assertEqual(r['result']['added'],5);self.assertEqual(r['result']['rated'],2);self.assertEqual(r['result']['favorites'],1)
        rev,s=self.read();items=s['categories']['anime']['items'];self.assertEqual(len(items),6);self.assertEqual(len({x['id'] for x in items}),6);self.assertEqual(old['categories']['games'],s['categories']['games']);self.assertEqual(old['ratings'],s['ratings']);self.assertEqual(old['categories']['anime']['items'][0],items[0]);self.assertEqual(sum(x.get('anixart',{}).get('status')=='completed' for x in items),1);self.assertEqual(sum(x.get('library',{}).get('wheel') is True for x in items if x.get('anixart')),0)
        self.assertEqual(self.imp()[1]['result']['added'],0);self.assertEqual(self.read()[0],rev)
    def test_malformed_and_multiline(self):
        s=','.join(ax.HEADER)+'\n1,"Title "Quote"","Original","Alternative\n, with comma",Добавлено,В планах,5 из 5\n';rows,n=ax.parse_csv(s);self.assertEqual(n,1);self.assertEqual(rows[0]['name'],'Title "Quote"');self.assertIn('\n',rows[0]['aliases']);self.assertEqual(rows[0]['rating'],5)
        with self.assertRaises(storage.Invalid):ax.parse_csv(s.replace('В планах','Неизвестно'))
    def test_stale_revision(self):
        r=self.read()[0];self.imp();before=self.read();self.assertEqual(self.act('import',csv=export(ROWS),rev=r)[0],400);self.assertEqual(self.read(),before)
    def test_modes(self):
        self.mode('new');self.imp();s=self.read()[1];self.assertFalse(any(x.get('library',{}).get('wheel') for x in s['categories']['anime']['items'] if x.get('anixart')))
        self.imp(ROWS+[('New','New','В планах',False,None)]);s=self.read()[1];self.assertEqual([x['name'] for x in s['categories']['anime']['items'] if x.get('anixart') and x['library']['wheel']],['New'])
        self.mode('all');self.imp(ROWS+[('New','New','В планах',False,None)]);s=self.read()[1];self.assertEqual(sum(x.get('library',{}).get('wheel',False) for x in s['categories']['anime']['items']),2)
        self.imp([('New','New','Просмотрено',False,None)]);s=self.read()[1];x=next(x for x in s['categories']['anime']['items'] if x['name']=='New');self.assertEqual(x['status'],'done');self.assertFalse(x['library']['wheel']);self.assertEqual(len(s['categories']['anime']['items']),7)
    def test_exact_repeat_rating_and_local_progress(self):
        self.imp([('Берсерк','Berserk','Смотрю',True,5)]);rev,s=self.read();x=s['categories']['anime']['items'][0];self.assertEqual(x['id'],'anime-1');self.assertEqual(x['watch']['seasons'][0]['seen'],3)
        self.imp([('Берсерк','Berserk','Просмотрено',False,4)]);_,s=self.read();x=s['categories']['anime']['items'][0];self.assertEqual(x['watch']['seasons'][0]['seen'],3);self.assertEqual(x['anixart']['rating'],4);self.assertEqual(x['status'],'done')
    def test_owner_only_and_opt_in(self):
        self.assertEqual(ax.action(self.db,'987',{'action':'status'},TOKEN)[0],403);self.assertEqual(self.act('configure',profile='9999',mode='manual',enabled=True)[0],400);self.mode('manual');self.assertEqual(self.act('refresh')[0],400)
    def test_api_pagination_mapping(self):
        def call(path):
            if path=='/profile/9999':return {'profile':{'id':9999}}
            lid,page=map(int,path.split('/')[-2:]);items=[{'id':lid*10+page,'title_ru':f'Title {lid}-{page}','title_original':f'Original {lid}-{page}'}];return {'content':items,'total_count':2,'current_page':page,'total_page_count':2}
        rows=ax.read_remote('9999',call,lambda _:None);self.assertEqual(len(rows),10);self.assertEqual([r['status'] for r in rows[2:6]],['planned','planned','completed','completed'])
        def bad(path):
            if path=='/profile/9999':return {'profile':{'id':9999}}
            return {'content':[],'total_count':2,'current_page':0,'total_page_count':2}
        with self.assertRaises(ValueError):ax.read_remote('9999',bad,lambda _:None)
    def test_api_keeps_csv_private_fields(self):
        self.imp();rows,_=ax.parse_csv(export(ROWS));r=rows[0].copy();r.update(external_id='123',favorite=None,rating_known=False,rating=None,aliases='');c=self.db();c.execute('BEGIN IMMEDIATE');ax.apply(c,UID,[r],TOKEN,'api');c.commit();c.close();_,s=self.read();x=next(x for x in s['categories']['anime']['items'] if x.get('anixart',{}).get('external_id')=='123');self.assertEqual(x['anixart']['rating'],5);self.assertTrue(x['anixart']['favorite']);self.assertEqual(x['anixart']['aliases'],'Alias');self.assertEqual(len(s['categories']['anime']['items']),6)
    def test_report_and_rollback(self):
        self.imp();self.imp(ROWS+[('New','New','Просмотрено',False,4)]);c=self.db();lines='\n'.join(ax.report_lines(c,UID,0,int(time.time())+1));self.assertIn('Новых записей: +1',lines);self.assertIn('завершено: +1',lines);self.assertIn('оценок: +1',lines);self.assertIn('CSV: 2',lines);c.close();before=self.read();self.assertEqual(self.act('import',csv='bad',rev=before[0])[0],400);self.assertEqual(before,self.read())
    def test_old_client_and_backup(self):
        self.imp();rev,s=self.read()
        with patch.object(main,'DB',self.path),patch.object(main,'TOKEN',TOKEN):self.assertEqual(main.sync_action(UID,{'protocol':43,'action':'put','rev':rev,'state':s})[0],409)
        storage.backup_database(self.path,self.path.parent/'before.sqlite3');c=storage.connect(self.path.parent/'before.sqlite3');self.assertEqual(storage.read_state(c,UID),(rev,s));c.close()
    def test_api_error_does_not_change_data(self):
        self.imp();self.mode('manual');before=self.read()
        with patch.dict(os.environ,{'ANIXART_PUBLIC_SYNC':'1'}):
            self.act('refresh')
            with patch.object(ax,'read_remote',side_effect=ValueError('bad')):ax.tick(self.db,TOKEN)
        self.assertEqual(before,self.read());self.assertEqual(self.act('status')[1]['runs'][0]['kind'],'error')
    def test_large_anime_collection_no_truncation(self):
        rows=[(f'Anime {i}',f'Original {i}','В планах',False,None) for i in range(1200)];r=self.imp(rows);self.assertEqual(r[0],200);self.assertEqual(r[1]['result']['total'],1200);self.assertEqual(len(self.read()[1]['categories']['anime']['items']),1201)

if __name__=='__main__':unittest.main()
