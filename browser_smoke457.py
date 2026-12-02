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
    html=(root/'index.html').read_text();html=re.sub(r'<script src="https://telegram[^"]*"></script>','<script>window.Telegram={WebApp:{initData:'+json.dumps(auth)+',initDataUnsafe:{user:{id:'+UID+'}},ready(){},expand(){},setHeaderColor(){},setBackgroundColor(){},onEvent(){}}};const nativeFetch=window.fetch;window.fetch=(u,o)=>nativeFetch(typeof u==="string"&&u.startsWith("/api/")?"https://fortune.test"+u:u,o);</script>',html);html=re.sub(r'<script src="/([^?"]+)\?v=457"></script>',lambda m:'<script>'+ (root/m[1]).read_text().replace('</script','<\\/script')+'</script>',html);html=re.sub(r'<link[^>]*href="/([^?"]+)\?v=457"[^>]*>',lambda m:'<style>'+ (root/m[1]).read_text()+'</style>',html)
    page.evaluate("""()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""")
    html=html.replace('/* BEGIN embedded advancement.js */','/* BEGIN embedded advancement.js */').replace('/* END embedded advancement.js */','window.testStudioPNG=FHStudioUI.png;/* END embedded advancement.js */');page.set_content(html,wait_until='domcontentloaded');page.locator('#rpg45 [data-r45=activate]').wait_for(timeout=15000);page.locator('#rpg45 [data-r45=activate]').click();page.locator('[data-r45=profile-edit]').wait_for(timeout=10000);assert '5 000' in page.locator('#rpg45').inner_text() or '5 000' in page.locator('#rpg45').inner_text()
    page.locator('[data-r45="tab:studio"]').first.click();page.locator('#csStudio').wait_for();page.locator('#csStudio [data-cs-appearance=hair]').select_option('3');page.locator('#csStudio [data-cs-appearance=hairColor]').select_option('6');page.locator('[data-cs="appearance-group:face"]').click();page.locator('[data-cs="appearance-choice:eyes:2"]').click();page.locator('[data-cs="appearance-group:hair"]').click();page.locator('[data-cs=appearance-save]').click();page.wait_for_timeout(500);assert page.locator('[data-cs=appearance-save]').is_disabled();assert page.locator('[data-cs-appearance=hair]').input_value()=='3'
    page.locator('[data-cs="stage:1"]').click();page.wait_for_timeout(250);page.locator('[data-cs="tab:gear"]').click();assert page.locator('.cs-item').count()==40
    page.locator('[data-cs="try:cap"]').click();page.locator('[data-cs="try:scarf"]').click();assert page.locator('#csStage [data-rig-slot=head]').count()==1;assert 'Черновик' in page.locator('#csSceneStatus').inner_text();page.locator('[data-cs="compare"]').click();assert page.locator('#csStage svg').count()==2;page.locator('[data-cs="compare"]').click()
    page.locator('[data-cs="favorite:cap"]').click();page.wait_for_timeout(350);page.locator('[data-cs="filter:favorites"]').click();assert page.locator('.cs-item').count()==1;page.locator('[data-cs="buy:cap"]').click();page.wait_for_timeout(350);page.locator('[data-cs="filter:all"]').click();page.locator('[data-cs="buy:scarf"]').click();page.wait_for_timeout(350);page.locator('[data-cs="save-gear"]').click();page.wait_for_timeout(350);assert page.locator('[data-cs="save-gear"]').is_disabled();page.locator('#csPreset1').fill('Лесной путник');page.locator('[data-cs="preset-save:1"]').click();page.wait_for_timeout(350);assert page.locator('#csPreset1').input_value()=='Лесной путник'
    page.locator('[data-cs="tab:skills"]').click();assert page.locator('.cs-skill-tree button').count()==24;page.locator('[data-cs="skill:seeker-1"]').click();page.wait_for_timeout(300);assert page.locator('[data-cs="skill:seeker-1"]').is_disabled()
    page.locator('[data-cs="tab:chronicle"]').click();page.locator('[data-cs="reveal:awakening"]').click();page.locator('[data-cs="claim:awakening:leaf-seal"]').click();page.wait_for_timeout(350);assert 'Печать листа' in page.locator('.cs-atlas').inner_text();page.locator('[data-cs="map:forest"]').first.click();page.wait_for_timeout(250)
    page.locator('[data-cs="tab:photo"]').click();page.locator('#csFormat').select_option('1:1');page.locator('#csPose').select_option('magic');page.wait_for_timeout(200)
    # Browser exports canvas PNG without relying on browser file download support.
    png=page.evaluate("""async()=>{const svg=document.querySelector('#csStage svg');const b=await window.testStudioPNG(svg,'1:1',{passport:true,lines:['Test']});const a=await b.arrayBuffer();return [b.type,b.size,[...new Uint8Array(a).slice(0,8)]]}""");assert png[0]=='image/png' and png[1]>10000 and png[2]==[137,80,78,71,13,10,26,10],png
    # Harmony: draft survives leaving Studio, device quality does not write server settings.
    page.locator('[data-cs="tab:hero"]').click();page.locator('[data-cs="appearance-choice:hair:5"]').click();assert page.locator('[data-cs=appearance-save]').is_enabled()
    page.locator('[data-r45="tab:profile"]').click();page.wait_for_timeout(350);page.locator('[data-r45="tab:studio"]').first.click();page.wait_for_timeout(350)
    assert page.locator('[data-cs-appearance=hair]').input_value()=='5';assert page.locator('[data-cs=appearance-save]').is_enabled();page.locator('[data-cs=appearance-reset]').click();assert page.locator('[data-cs-appearance=hair]').input_value()=='3'
    page.locator('#csQuality').select_option('low');assert page.locator('#csStage').get_attribute('data-quality')=='low';page.locator('[data-r45="tab:profile"]').click();page.wait_for_timeout(250);page.locator('[data-r45="tab:studio"]').first.click();page.wait_for_timeout(250);assert page.locator('#csQuality').input_value()=='low'
    # Real narrow viewport interactions; open drawer through equipment slot and preview without purchase.
    page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(150);page.locator('[data-cs="tab:gear"]').click();page.locator('[data-cs="slot:head"]').click();assert page.locator('#csSheet').is_visible();assert page.locator('#csSheet .cs-item').count()>0
    page.locator('#csSheet [data-cs="try:cap"]').click();assert page.locator('#csStage [data-rig-slot=head]').count()==1;page.locator('[data-cs="sheet-close"]').click();assert not page.locator('#csSheet').is_visible()
    page.locator('[data-cs="tab:hero"]').click();page.evaluate('window.scrollTo(0,0)');page.screenshot(path='/mnt/data/Fortune-Hub-4.5.7-mobile.png',full_page=False)
    # Real UI theme switching; all viewports and all four major pages, plus Studio.
    checks=0
    for world in ('overworld','nether','end'):
     page.set_viewport_size({'width':1280,'height':900});page.evaluate('window.scrollTo(0,0)');page.locator('#worldButton').click();page.locator('.world-choice[data-choice="'+world+'"]').click();page.locator('#cancel').click();assert page.locator('html').get_attribute('data-world')==world
     for w,h in ((320,640),(360,740),(390,844),(600,900),(768,1024),(1024,768),(1280,900),(1920,1080),(844,390)):
      page.set_viewport_size({'width':w,'height':h});page.wait_for_timeout(60)
      for tab in ('fortune','rating','library','achievements'):
       page.locator('.tabs > [data-tab="'+tab+'"]').evaluate('(el)=>el.click()');page.wait_for_timeout(80)
       assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(world,w,tab,page.evaluate('document.documentElement.scrollWidth'))
       checks+=1
      for sub in ('profile','tree','legacy','studio'):
       page.locator('[data-r45="tab:'+sub+'"]').first.evaluate('(el)=>el.click()');page.wait_for_timeout(150)
       assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),(world,w,sub,page.evaluate('document.documentElement.scrollWidth'))
       checks+=1
     page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(120);page.locator('[data-cs="tab:hero"]').evaluate('(el)=>el.click()');page.evaluate('window.scrollTo(0,0)');page.screenshot(path='/mnt/data/Fortune-Hub-4.5.7-'+world+'-mobile.png')
    page.set_viewport_size({'width':1280,'height':900});page.evaluate('window.scrollTo(0,0)');page.screenshot(path='/mnt/data/Fortune-Hub-4.5.7-end-desktop.png');print('Harmony responsive matrix:',checks,'screen/theme checks')
    assert not errors,errors;print('Harmony browser passed: signed HTTP, regression, drafts, device-local quality, drawer and responsive matrix');b.close()
  finally:srv.shutdown();srv.server_close()
