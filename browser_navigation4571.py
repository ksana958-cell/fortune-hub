"""Full browser interaction against a real local signed HTTP backend (no external Steam/Telegram)."""
import os, tempfile, time, json, hmac, hashlib, threading
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch
from playwright.sync_api import sync_playwright
import storage, main, anime_watch, steam_library, destiny, destiny_meta, poster_watch
from test_foundation import fixture,UID,TOKEN,SID
from http.server import ThreadingHTTPServer
root=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as t, patch.dict(os.environ,{'RPG_ENABLED':'1','STEAM_OWNER_ID':UID,'STEAM_ID64':SID,'STEAM_API_KEY':''}):
 p=Path(t)/'db.sqlite3';storage.initialize(p);c=storage.connect(p);anime_watch.tables(c);destiny.tables(c);destiny_meta.tables(c);poster_watch.tables(c);steam_library.initialize(c)
 s=fixture();s['tab']='achievements';s['ratings']=[];s['categories']['anime']['items']=[{'id':f'a{i}','name':f'Anime {i}','status':'done','library':{'wheel':False},'watch':{'seasons':[]}} for i in range(50)];storage.sync(c,UID,{'action':'put','protocol':450,'rev':0,'state':s},TOKEN);c.close()
 fields={'auth_date':str(int(time.time())),'user':json.dumps({'id':int(UID),'first_name':'Test'},separators=(',',':'))};secret=hmac.new(b'WebAppData',TOKEN.encode(),hashlib.sha256).digest();fields['hash']=hmac.new(secret,'\n'.join(f'{k}={v}' for k,v in sorted(fields.items())).encode(),hashlib.sha256).hexdigest();auth=urlencode(fields)
 with patch.object(main,'DB',p),patch.object(main,'TOKEN',TOKEN):
  srv=ThreadingHTTPServer(('127.0.0.1',0),main.Handler);threading.Thread(target=srv.serve_forever,daemon=True).start()
  try:
   with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context(viewport={'width':1280,'height':900},reduced_motion='reduce');page=ctx.new_page();errors=[];page.on('pageerror',lambda e: errors.append(str(e)));page.on('dialog',lambda d:d.accept())
    # Browser policy disallows loopback navigation. Intercept browser API calls and forward them
    # to the actual local HTTP handler with the original signed request; no mock response data.
    import re, urllib.request, urllib.error
    def route(r):
     u=r.request.url
     if not u.startswith('https://fortune.test/api/'):
      return r.fulfill(status=200,body='',content_type='text/plain')
     headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'content-type','Access-Control-Allow-Methods':'POST, OPTIONS'}
     if r.request.method=='OPTIONS':return r.fulfill(status=204,headers=headers)
     req=urllib.request.Request(f'http://127.0.0.1:{srv.server_port}/api/'+u.split('/api/',1)[1],data=r.request.post_data_buffer,headers={'Content-Type':'application/json'})
     try:resp=urllib.request.urlopen(req,timeout=10)
     except urllib.error.HTTPError as ex:resp=ex
     with resp:r.fulfill(status=resp.code,body=resp.read(),content_type='application/json',headers=headers)
    page.route('**/*',route)
    html=(root/'index.html').read_text();html=re.sub(r'<script src="https://telegram[^"]*"></script>','<script>window.Telegram={WebApp:{initData:'+json.dumps(auth)+',initDataUnsafe:{user:{id:'+UID+'}},ready(){},expand(){},setHeaderColor(){},setBackgroundColor(){},onEvent(){}}};const nativeFetch=window.fetch;window.fetch=(u,o)=>nativeFetch(typeof u==="string"&&u.startsWith("/api/")?"https://fortune.test"+u:u,o);</script>',html);html=re.sub(r'<script src="/([^?"]+)\?v=4571"></script>',lambda m:'<script>'+ (root/m[1]).read_text().replace('</script','<\\/script')+'</script>',html);html=re.sub(r'<link[^>]*href="/([^?"]+)\?v=4571"[^>]*>',lambda m:'<style>'+ (root/m[1]).read_text()+'</style>',html)
    page.evaluate("""()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""")
    html=html.replace('/* BEGIN embedded advancement.js */','/* BEGIN embedded advancement.js */').replace('/* END embedded advancement.js */','window.testStudioPNG=FHStudioUI.png;/* END embedded advancement.js */');page.set_content(html,wait_until='domcontentloaded');page.locator('#rpg45 [data-r45=activate]').wait_for(timeout=15000);page.locator('#rpg45 [data-r45=activate]').click();page.locator('[data-r45=profile-edit]').wait_for(timeout=10000);assert '5 000' in page.locator('#rpg45').inner_text() or '5 000' in page.locator('#rpg45').inner_text()
    def select(k):
     page.locator('.r45-nav [data-r45="tab:'+k+'"]').click();page.wait_for_timeout(200)
    def sub(k):
     page.locator('.r45-subnav [data-r45="tab:'+k+'"]').click();page.wait_for_timeout(200)
    def active(k):
     assert page.locator('.r45-nav [aria-pressed=true]').get_attribute('data-r45')=='tab:'+k
     assert page.locator('.r45-nav [aria-pressed=true]').count()==1
    count=0
    for w,h in [(390,844),(1280,900),(320,640)]:
     page.set_viewport_size({'width':w,'height':h})
     select('profile');active('profile');page.locator('[data-r45^="profile-path:"]').first.click();page.locator('#cancel').click();active('profile')
     select('tree');active('tree');assert page.locator('.r45-subnav button').count()==2;sub('quests');active('tree');assert page.get_by_text('Доска приключений').is_visible();sub('tree');active('tree');assert page.locator('.r45-tree,.r45-list').is_visible()
     select('legacy');active('legacy');assert page.locator('#rpgLegacy').is_visible();sub('medals');active('legacy');assert not page.locator('#rpgLegacy').is_visible();assert page.locator('.r4571-medal-grid .r45-node').count()>0
     page.locator('[data-r45="medal-cat:anime"]').click();page.locator('[data-r45="medal-filter:earned"]').click();active('legacy');assert page.locator('.r4571-medal-grid .r45-node').count()>0
     page.locator('.r4571-medal-grid .r45-node').first.click();page.locator('#cancel').click();active('legacy');assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
     sub('relics');active('legacy');assert page.locator('.r4571-relic-grid article').count()==4;assert not page.locator('#csStudio').count();assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
     if count==0:
      page.locator('[data-r45="relic-claim:awakening:leaf-seal"]').click();page.wait_for_timeout(400);assert 'Реликвия получена' in page.locator('.r4571-relic-grid').inner_text();active('legacy')
     sub('legacy');active('legacy');assert page.locator('#rpgLegacy').is_visible()
     select('studio');active('studio');page.locator('[data-cs="tab:skills"]').click();active('studio');assert page.locator('.cs-skill-tree button').count()==24;page.locator('[data-cs="tab:chronicle"]').click();active('studio');assert 'Печать листа' in page.locator('.cs-atlas').inner_text();count+=1
    assert not errors,errors;print('Navigation tests passed:',count,'viewports; profile, development, rewards, studio, filters, relic claim, layout');b.close()
  finally:srv.shutdown();srv.server_close()
