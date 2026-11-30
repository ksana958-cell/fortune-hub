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
 assert page.locator('#statQueue').inner_text()=='6',page.locator('#statQueue').inner_text();assert page.locator('#dMode').input_value()=='equal'
 page.locator('#dMode').select_option('manual');page.locator('#pSave').wait_for();page.locator('#pSave').click();page.locator('#overlay').wait_for(state='hidden');assert page.locator('#dMode').input_value()=='manual'
 page.locator('#dMode').select_option('smart');page.locator('#pSave').wait_for();page.locator('#pSave').click();page.locator('#overlay').wait_for(state='hidden');assert page.locator('#dMode').input_value()=='smart'
 page.locator('#dSurvey').click();page.locator('#dmood').select_option('dark');page.locator('#dsession').select_option('30');page.locator('#dlength').select_option('short');page.locator('#dApply').click();page.locator('#overlay').wait_for(state='hidden');assert page.locator('#dMode').input_value()=='ai'
 page.locator('#chancePreview summary').click();page.locator('[data-d-explain]').first.click();assert 'вклад факторов' in page.locator('#modal').inner_text();page.locator('#cancel').click()
 page.locator('#dMode').select_option('duel');page.locator('#spin').click();page.locator('#dDepth').select_option('5');page.locator('#dGo').click()
 for i in range(5):page.locator('#dPick0').click();page.wait_for_timeout(100)
 assert 'Сравнения завершены' in page.locator('#modal').inner_text();page.locator('#cancel').click();page.locator('#dDiary').click();assert '5' in page.locator('.d44-metrics').inner_text();page.locator('[data-d-edit]').first.click();page.locator('#dEditValue').select_option('0.5');page.locator('#dEditSave').click();page.locator('#dUndo').click();assert page.locator('.d44-metrics strong').first.inner_text()=='4';page.locator('#cancel').click()
 page.locator('#dPresets').click();page.locator('#dlimit').select_option('12');page.locator('#dPresetName').fill('Evening');page.locator('#dSavePreset').click();assert 'Evening' in page.locator('#modal').inner_text();page.locator('#dManage').click();page.locator('[data-d-time]').first.fill('25');page.locator('[data-d-unit]').first.fill('40');page.locator('[data-d-est]').first.click();assert page.evaluate("Object.values(JSON.parse(localStorage.getItem('fortune-hub-v1-destiny-games')).sessions)[0]")==40;page.locator('[data-d-ex]').first.click();page.locator('#cancel').click();assert page.locator('[data-d-unexclude]').count()==1;page.locator('[data-d-unexclude]').first.click();page.locator('#cancel').click()
 page.locator('#dMode').select_option('triple');page.locator('#spin').click();assert page.locator('[data-d-triple]').count()==3;page.locator('[data-d-triple]').first.click();assert page.locator('#removeWinner').is_visible();page.locator('#removeWinner').click();page.locator('#overlay').wait_for(state='hidden');assert page.locator('#statQueue').inner_text()=='5';page.wait_for_timeout(400);data=page.evaluate("JSON.parse(localStorage.getItem('fortune-hub-v1'))");assert len(data['categories']['games']['items'])==7;assert sum(x.get('library',{}).get('wheel') is False for x in data['categories']['games']['items'])==1
 page.locator('#dMode').select_option('tournament');page.locator('#spin').click();rounds=0
 while page.locator('#dPick0').count() and rounds<8:
  page.locator('#dPick0').click();page.wait_for_timeout(120);rounds+=1
 assert rounds==4;assert page.locator('#removeWinner').is_visible();page.locator('#keep').click()
 page.locator('#dMode').select_option('ai');page.locator('#spin').click();page.locator('#accept').wait_for(timeout=5000);assert 'Шанс выпадения' in page.locator('#modal').inner_text();page.locator('#dLater').click();page.locator('#overlay').wait_for(state='hidden')
 # Local persistence, isolated category model, world CSS and mobile width.
 assert page.evaluate("JSON.parse(localStorage.getItem('fortune-hub-v1-destiny-games')).events.length")>=9
 for cat in ('anime','series'):
  page.locator(f'[data-tab={cat}]').click();assert page.locator('#dMode').input_value()=='equal';page.locator('#dDiary').click();assert page.locator('.d44-metrics strong').first.inner_text()=='0';page.locator('#cancel').click()
 page.locator('[data-tab=games]').click();assert page.locator('#dMode').input_value()=='ai'
 for world in ('overworld','nether','end'):
  page.locator('#worldButton').click();page.locator(f'[data-choice={world}]').click();page.locator('#cancel').click();assert page.locator('html').get_attribute('data-world')==world;page.locator('#dSurvey').click();assert page.evaluate('document.querySelector("#modal").scrollWidth <= document.querySelector("#modal").clientWidth+1');page.locator('#cancel').click()
 page.screenshot(path='/tmp/destiny44-mobile.png',full_page=False);page.set_viewport_size({'width':1280,'height':900});page.wait_for_timeout(300);page.screenshot(path='/tmp/destiny44-desktop.png',full_page=False)
 assert not errors,errors;print('Destiny browser passed: 3 categories, survey, chances/explain, 5 duels, undo, preset, triple, queue-safe remove, tournament, real spin, feedback, all themes, local persistence, mobile/desktop');b.close()
