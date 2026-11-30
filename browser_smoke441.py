"""Offline browser smoke of actual HTML/CSS/JS. No live Telegram or catalog requests."""
from pathlib import Path
import sys,json,re
from playwright.sync_api import sync_playwright
from test_foundation import fixture
root=Path(__file__).resolve().parent
s=fixture();s['tab']='games'
for cat in ('games','anime','series'):
 s["categories"][cat]["settings"]={"mode":"equal","noRepeat":False};s["categories"][cat]["history"]=[]
 s['categories'][cat]['items']=[{'id':f'{cat}-{i}','name':f'{cat} Adventure {i}','status':'queue','desire':3,'library':{'wheel':True,'meta':{'name':f'{cat} Adventure {i}','genres':['RPG','Приключения'] if i%2==0 else ['Хоррор'],'runtime':24 if cat!='games' else 0}}} for i in range(6)]
s['categories']['games']['items'].append({'id':'perfect','name':'Perfect Game','status':'queue','game':{'steamVerified':True,'steamPerfect':True,'appId':'111','total':5,'earned':5},'library':{'wheel':True}})
s['ratings']=[]
html=(root/'index.html').read_text();html=re.sub(r'<script src="https://telegram[^"]*"></script>','',html);html=re.sub(r'<script src="/([^?"]+)\?v=441"></script>',lambda m:'<script>'+ (root/m[1]).read_text().replace('</script','<\\/script')+'</script>',html);html=re.sub(r'<link[^>]*href="/([^?"]+)\?v=441"[^>]*>',lambda m:'<style>'+ (root/m[1]).read_text()+'</style>',html)
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context(viewport={'width':390,'height':844},reduced_motion='reduce');page=ctx.new_page();errors=[];page.on('pageerror',lambda e: errors.append(str(e)));page.route('**/*',lambda r:r.fulfill(status=200,body='',content_type='text/plain'))
 page.evaluate("""seed=>{const m=new Map([['fortune-hub-v1',JSON.stringify(seed)]]);Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""",s)
 page.set_content(html,wait_until='domcontentloaded');page.locator('#dMode').wait_for();page.wait_for_timeout(500)
 assert page.locator('.tabs > .tab').count()==4
 assert page.locator('.fortune-switch > .tab').count()==3
 assert page.locator('[data-tab=fortune]').get_attribute('aria-current')=='page'
 page.locator('[data-tab=anime]').click();assert page.locator('[data-tab=anime]').get_attribute('aria-current')=='page'
 page.locator('#dMode').select_option('ai')
 page.locator('[data-tab=rating]').click();assert not page.locator('.fortune-categories').is_visible();assert page.locator('[data-tab=rating]').get_attribute('aria-current')=='page'
 page.locator('[data-tab=library]').click();assert not page.locator('.fortune-categories').is_visible()
 page.locator('[data-tab=achievements]').click();assert not page.locator('.fortune-categories').is_visible()
 page.locator('[data-tab=fortune]').click();assert page.locator('[data-tab=anime]').get_attribute('aria-current')=='page';assert page.locator('#dMode').input_value()=='ai'
 page.locator('[data-tab=series]').click();assert page.locator('#dMode').input_value()=='equal';page.locator('[data-tab=games]').click();assert page.locator('#dMode').input_value()=='equal'
 page.locator('[data-tab=anime]').click();assert page.locator('#dMode').input_value()=='ai'
 assert page.evaluate("localStorage.getItem('fortune-hub-v1-fortune-category')")=='anime'
 for world in ('overworld','nether','end'):
  page.locator('#worldButton').click();page.locator(f'[data-choice={world}]').click();page.locator('#cancel').click()
  for w,h in ((320,700),(390,844),(1280,900)):
   page.set_viewport_size({'width':w,'height':h});page.wait_for_timeout(100)
   assert page.evaluate("[...document.querySelectorAll('.tabs,.fortune-switch')].every(e=>e.scrollWidth<=e.clientWidth+1 && e.getBoundingClientRect().right<=innerWidth+1)")
  if world=='nether':
   page.screenshot(path='/mnt/data/Fortune-Hub-4.4.1-desktop.png');page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(150);page.screenshot(path='/mnt/data/Fortune-Hub-4.4.1-mobile.png')
 assert not errors,errors;print('Navigation passed: four destinations, three categories, return to last category, isolated modes, all themes and widths');b.close()
