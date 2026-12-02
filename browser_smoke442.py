"""Offline actual UI: wheel first, Destiny import and restore, >1000 achievement rows."""
from pathlib import Path
import json,re
from playwright.sync_api import sync_playwright
from test_foundation import fixture
root=Path(__file__).resolve().parent
s=fixture();s['tab']='games';s['categories']['games']['items']=[{'id':'g1','name':'Game One','status':'queue','library':{'wheel':True},'game':{'appId':'123','total':1201,'earned':1201,'achievements':[{'key':f'ach{i}','name':f'Achievement {i}','done':True} for i in range(1201)],'steamVerified':True,'steamPerfect':True}},{'id':'g2','name':'Game Two','status':'queue','library':{'wheel':True}},{'id':'g3','name':'Game Three','status':'queue','library':{'wheel':True}}];s['ratings']=[]
html=(root/'index.html').read_text();html=re.sub(r'<script src="https://telegram[^"]*"></script>','',html);html=re.sub(r'<script src="/([^?"]+)\?v=456"></script>',lambda m:'<script>'+ (root/m[1]).read_text().replace('</script','<\\/script')+'</script>',html);html=re.sub(r'<link[^>]*href="/([^?"]+)\?v=456"[^>]*>',lambda m:'<style>'+ (root/m[1]).read_text()+'</style>',html)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context(viewport={'width':390,'height':844},reduced_motion='reduce');page=ctx.new_page();errors=[];page.on('pageerror',lambda e: (errors.append(str(e)), print('PAGE ERROR',e)));page.on('dialog',lambda d:d.accept());page.route('**/*',lambda r:r.fulfill(status=200,body='',content_type='text/plain'))
 page.evaluate("""seed=>{const m=new Map([['fortune-hub-v1',JSON.stringify(seed)]]);Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""",s)
 page.set_content(html,wait_until='domcontentloaded');page.locator('#dMode').wait_for();page.wait_for_timeout(600)
 for w,h in ((320,700),(390,844)):
  page.set_viewport_size({'width':w,'height':h});page.wait_for_timeout(100);assert page.evaluate('document.querySelector("#spin").getBoundingClientRect().bottom < innerHeight-65')
 page.locator('#dMode').select_option('ai');page.locator('#dDiary').click();page.locator('#dImport').click();doc={'format':'fortune-destiny','cat':'games','profile':{'version':1,'settings':{'strength':0,'mode':'ai'},'events':[{'id':'e1','a':'g2','b':'g3','kind':'pair','scope':'long','at':1,'y':1,'v':[0]*6}]}}
 page.locator('#dImportFile').set_input_files({'name':'model.json','mimeType':'application/json','buffer':json.dumps(doc).encode()},timeout=3000);page.locator('#dImportApply').click();page.wait_for_timeout(100)
 page.locator('#dHistory').wait_for(timeout=4000);assert page.locator('.d44-metrics strong').first.inner_text()=='1';page.locator('#dHistory').click();assert '1 ответов' in page.locator('#modal').inner_text();page.locator('#cancel').click();page.locator('#dBackups').click();page.locator('#dRestoreLocal').wait_for();page.locator('#cancel').click();page.locator('#cancel').click();
 page.locator('[data-tab=achievements]').click();page.locator('[data-ach-cat=games]').click();page.locator('details[data-ach-key="games:g1"] > summary').click();page.locator('details[data-ach-key="games:g1"] .steam-ach > summary').click();page.locator('[data-ach-full=g1]').click();assert '1201/1201' in page.locator('#modal').inner_text();assert page.locator('#stabilityFullAch .achievement-row').count()==50;page.locator('#stLocalNext').click();assert 'Achievement 50' in page.locator('#modal').inner_text();page.locator('#cancel').click()
 assert not errors,errors;print('Stability browser passed: wheel-first at 320/390px, model import, full history, previous copy, 1201 achievements paged');b.close()
