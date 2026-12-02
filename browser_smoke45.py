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
    html=(root/'index.html').read_text();html=re.sub(r'<script src="https://telegram[^"]*"></script>','<script>window.Telegram={WebApp:{initData:'+json.dumps(auth)+',initDataUnsafe:{user:{id:'+UID+'}},ready(){},expand(){},setHeaderColor(){},setBackgroundColor(){},onEvent(){}}};const nativeFetch=window.fetch;window.fetch=(u,o)=>nativeFetch(typeof u==="string"&&u.startsWith("/api/")?"https://fortune.test"+u:u,o);</script>',html);html=re.sub(r'<script src="/([^?"]+)\?v=456"></script>',lambda m:'<script>'+ (root/m[1]).read_text().replace('</script','<\\/script')+'</script>',html);html=re.sub(r'<link[^>]*href="/([^?"]+)\?v=456"[^>]*>',lambda m:'<style>'+ (root/m[1]).read_text()+'</style>',html)
    page.evaluate("""()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""")
    page.set_content(html,wait_until='domcontentloaded');page.locator('#rpg45 [data-r45=activate]').wait_for(timeout=15000);page.locator('#rpg45 [data-r45=activate]').click();page.locator('[data-r45=profile-edit]').wait_for(timeout=10000);assert '5 000' in page.locator('#rpg45').inner_text() or '5 000' in page.locator('#rpg45').inner_text()
    page.locator('[data-r45="tab:wardrobe"]').first.click();page.locator('[data-r45="preview:cap"]').click();assert 'ПРЕДПРОСМОТР' in page.locator('#rpg45').inner_text();page.locator('[data-r45="buy:cap"]').click();page.locator('[data-r45="equip:cap"]').wait_for(timeout=10000);page.locator('[data-r45="equip:cap"]').click();page.wait_for_timeout(300);assert 'Надето' in page.locator('#rpg45').inner_text();page.locator('[data-r45="preset-save:1"]').click();page.wait_for_timeout(250);page.locator('[data-r45="preset-apply:1"]').wait_for();assert page.locator('[data-r45="preset-apply:1"]').is_enabled()
    page.locator('[data-r45="tab:quests"]').click();page.locator('[data-r45="quest:anime"]').click();page.wait_for_timeout(300);assert '0 / 12' in page.locator('#rpg45').inner_text()
    page.locator('[data-r45="tab:tree"]').click();page.locator('[data-r45="branch:anime"]').click();page.locator('[data-r45="tree-mode"]').click();assert page.locator('.r45-list .r45-node').count()==18
    page.locator('[data-r45="tab:profile"]').click();page.locator('[data-r45="profile-edit"]').click();page.locator('#r45Title').select_option('a-completed-50');page.locator('#r45Save').click();page.wait_for_timeout(300);assert 'Знаток историй' in page.locator('.r45-hero').inner_text()
    for w,h in ((320,700),(390,844),(1280,900)):
     page.set_viewport_size({'width':w,'height':h});page.wait_for_timeout(100);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(w,page.evaluate('document.documentElement.scrollWidth'))
    if os.getenv('RPG_PREVIEW_DIR'):
     out=Path(os.environ['RPG_PREVIEW_DIR']);out.mkdir(parents=True,exist_ok=True)
     for theme in ('overworld','nether','end'):
      page.evaluate('(w)=>document.documentElement.dataset.world=w',theme);page.screenshot(path=str(out/f'Fortune-Hub-4.5-{theme}.png'),full_page=True)
     page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(out/'Fortune-Hub-4.5-mobile.png'),full_page=True)
     page.locator('[data-r45="tab:wardrobe"]').first.click();page.wait_for_timeout(250);page.screenshot(path=str(out/'Fortune-Hub-4.5-wardrobe.png'),full_page=True)
    assert not errors,errors;print('RPG browser passed: real signed local HTTP, activation, purchase, equip, preset, quest, list, title, 320/390/1280px');b.close()
  finally:srv.shutdown();srv.server_close()
