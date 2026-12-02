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
    # All real catalog cards must have distinct, non-clipped art, and preview is non-mutating.
    page.locator('[data-r45="tab:wardrobe"]').first.click();page.wait_for_timeout(350)
    models=page.locator('.forge-item-svg').evaluate_all("""nodes=>nodes.map(n=>{const b=n.getBBox(),v=n.viewBox.baseVal;return {id:n.dataset.model,art:n.innerHTML,inside:b.x>=v.x-1&&b.y>=v.y-1&&b.x+b.width<=v.x+v.width+1&&b.y+b.height<=v.y+v.height+1,w:b.width,h:b.height}})""")
    assert len(models)==40 and len(set(re.sub(r'fhmat\d+-','fhmat-',x['art']) for x in models))==40, 'missing/duplicate art'
    assert all(x['inside'] and x['w']>0 and x['h']>0 for x in models),[x['id'] for x in models if not x['inside']]
    saved=page.locator('.r45-slots').inner_text();balance=page.locator('.r45-bal').inner_text()
    for model in models:
     page.locator('[data-r45="inspect:'+model['id']+'"]').evaluate('(el)=>el.click()')
     assert page.locator('.atelier-detail-art .forge-item-svg').count()==1
     assert page.locator('.atelier-detail-art .forge-item-svg').get_attribute('data-model')==model['id']
     page.locator('#atelierTry').click()
     assert page.locator('.forge-preview b').count()==1
     assert page.locator('.r45-slots').inner_text()==saved and page.locator('.r45-bal').inner_text()==balance
    page.locator('[data-r45="clear-preview"]').click()
    print('Atelier: 40 detail dialogs and direct try-on actions, no purchase or equipment mutation')
    for m in models:
     page.locator('[data-r45="preview:'+m['id']+'"]').evaluate('(el)=>el.click()')
     assert page.locator('.forge-preview b').count()==1
     assert page.locator('[data-forge-item="'+m['id']+'"]').get_attribute('class').find('is-preview')>=0
     assert page.locator('.r45-slots').inner_text()==saved
     assert page.locator('.r45-bal').inner_text()==balance
     assert page.locator('.r45-sprite').count()==1
     if m['id'] in ['forest-hand','inferno-hand','void-hand','perfect-blade','compass','lantern','chronicle']:
      assert page.locator('[data-rig-slot=hand]').count()==1
      assert page.locator('[data-rig-grip=true]').count()==1
      assert page.evaluate("""()=>{const w=document.querySelector('[data-rig-slot=hand]'),h=document.querySelector('[data-rig-grip=true]'),[x,y]=w.dataset.anchor.split(' ').map(Number),p=new DOMPoint(x,y).matrixTransform(w.getCTM()).matrixTransform(h.getCTM().inverse()),b=h.getBBox();return p.x>=b.x-1&&p.y>=b.y-1&&p.x<=b.x+b.width+1&&p.y<=b.y+b.height+1}"""),m['id']
    page.locator('[data-r45="clear-preview"]').click()
    for prefix in ('forest','inferno','void'):
     page.locator('[data-r45="preview-set:'+prefix+'"]').evaluate('(el)=>el.click()')
     assert page.locator('.forge-preview b').count()==1
     assert page.locator('[data-rig-slot=hand]').count()==1
     assert page.locator('.r45-slots').inner_text()==saved and page.locator('.r45-bal').inner_text()==balance
    page.locator('[data-r45="clear-preview"]').click()
    out=Path(os.environ.get('RPG_PREVIEW_DIR','/tmp/atelier-previews'));out.mkdir(parents=True,exist_ok=True)
    for w,h in ((320,700),(390,844),(1280,900)):
     page.set_viewport_size({'width':w,'height':h});page.wait_for_timeout(100)
     assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
     for theme in ('overworld','nether','end'):
      page.evaluate('(w)=>document.documentElement.dataset.world=w',theme);page.wait_for_timeout(60)
      assert page.evaluate("Array.from(document.querySelectorAll('.r45-shop article')).every(e=>e.scrollWidth<=e.clientWidth+1)")
      assert page.locator('.forge-item-svg').count()==40
    page.set_viewport_size({'width':1280,'height':900});page.evaluate("document.documentElement.dataset.world='nether'")
    page.locator('.forge-wardrobe-head').scroll_into_view_if_needed();page.locator('.r45-shop').screenshot(path=str(out/'Fortune-Hub-4.5.5-shop.png'))
    page.set_viewport_size({'width':390,'height':844});page.locator('[data-r45="preview:void-hand"]').evaluate('(el)=>el.click()');page.wait_for_timeout(100);page.locator('.r45-hero').screenshot(path=str(out/'Fortune-Hub-4.5.5-mobile.png'))
    # Use the exact production rig in an isolated visual test, without changing actual inventory.
    from rpg_content import ITEMS
    code=(root/'advancement.js').read_text();code=code[code.index('/* Forge 4.5.2'):code.index('function medalIcon(')]
    demo=ctx.new_page();demo.set_content('<html data-world="nether"><style>body{background:#1d212a;color:#eee;font:16px system-ui;margin:28px}.gallery{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}.card{border:1px solid #6d7180;border-radius:12px;padding:12px;background:#282c37}.card svg{display:block;width:100%;height:auto}.card h2{font-size:18px;margin:6px 0 12px}.weapons{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:24px}.weapons h2{font-size:13px}</style><h1>FORTUNE HUB / ADVENTURER 4.5.4</h1><p>Модели из действующего рендера · демонстрационные комплекты</p><div class="gallery"></div><div class="weapons"></div></html>');demo.set_viewport_size({'width':1100,'height':850});demo.evaluate('(src)=>{window.esc=x=>x;const data=null;eval(src+"\\nwindow.renderForge=sprite;window.forgeArt=forgeArt;")}',code)
    demo.evaluate("""items=>{for(const [p,n] of [['forest','Изумрудный страж'],['inferno','Владыка пламени'],['void','Странник пустоты']]){document.documentElement.dataset.world=({forest:'overworld',inferno:'nether',void:'end'})[p];let l=Object.fromEntries(['head','body','hand','back','aura'].map(s=>[s,p+'-'+s]));l.pet=({forest:'fox',inferno:'slime',void:'cat'})[p];document.querySelector('.gallery').insertAdjacentHTML('beforeend',`<div class="card"><h2>${n}</h2>${renderForge(l,{items})}</div>`)}for(const it of items.filter(x=>x.slot==='hand'))document.querySelector('.weapons').insertAdjacentHTML('beforeend',`<div class="card"><h2>${it.name}</h2>${renderForge({hand:it.id},{items})}</div>`)}""",list(ITEMS.values()))
    demo.screenshot(path=str(out/'Fortune-Hub-4.5.5-characters.png'),full_page=True)
    assert not errors,errors
    print('Forge browser passed: 40 distinct models, 40 previews, 3 full-set previews, 7 verified hand anchors, 3 themes × 3 widths, no wallet/equipment mutation')
    assert not errors,errors;print('RPG browser passed: real signed local HTTP, activation, purchase, equip, preset, quest, list, title, 320/390/1280px');b.close()
  finally:srv.shutdown();srv.server_close()
