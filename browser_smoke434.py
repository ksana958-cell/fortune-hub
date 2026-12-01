from pathlib import Path
import sys,json,mimetypes
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_foundation import fixture
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parent; s=fixture();s['tab']='library';s['categories']['games']['items'][0]['library']={'wheel':False,'meta':{'name':'Ведьмак 3','source':'steam','id':'292030','poster':'https://example.test/cover.jpg','backdrop':'https://example.test/back.jpg','description':'Описание игры. '*30}};s['categories']['anime']['items'][0]['library']={'wheel':False,'meta':{'source':'shikimori','id':'33','poster':'https://example.test/cover.jpg','name':'Берсерк'}};s['categories']['series']['items']=[{'id':'series-1','name':'Менталист','status':'queue','library':{'wheel':False,'meta':{'source':'tmdb','id':'1','poster':'https://example.test/cover.jpg','description':'Описание сериала. '*40}}}]
from PIL import Image,ImageDraw
from io import BytesIO
im=Image.new('RGB',(300,450),'#645075');d=ImageDraw.Draw(im);d.rectangle((20,30,280,420),outline='#be9a69',width=4);d.text((40,200),'TEST COVER',fill='white');f=BytesIO();im.save(f,'JPEG');pic=f.getvalue()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage']);ctx=b.new_context(viewport={'width':390,'height':844});page=ctx.new_page();errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
 def route(r):
  from urllib.parse import urlsplit
  u=urlsplit(r.request.url)
  if u.hostname=='fortune.test':
   path=root/(u.path.lstrip('/') or 'index.html');r.fulfill(status=200,body=path.read_bytes(),content_type=mimetypes.guess_type(str(path))[0] or 'text/plain') if path.is_file() else r.fulfill(status=404,body='')
  elif u.hostname=='example.test':r.fulfill(status=200,body=pic,content_type='image/jpeg',headers={'Access-Control-Allow-Origin':'*'})
  else:r.fulfill(status=200,body='',content_type='application/javascript')
 page.route('**/*',route)
 page.evaluate("""seed=>{const m=new Map([['fortune-hub-v1',JSON.stringify(seed)]]);Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""",s)
 import re
 html=(root/'index.html').read_text();html=re.sub(r'<script src="https://telegram[^"]*"></script>','',html);html=re.sub(r'<script src="/([^?"]+)\?v=450"></script>',lambda m:'<script>'+ (root/m[1]).read_text().replace('</script','<\\/script')+'</script>',html);html=re.sub(r'<link[^>]*href="/([^?"]+)\?v=450"[^>]*>',lambda m:'<style>'+ (root/m[1]).read_text()+'</style>',html);page.set_content(html,wait_until='domcontentloaded');page.wait_for_timeout(700)
 for cat,title in [('games','Ведьмак 3'),('anime','Берсерк'),('series','Менталист')]:
  page.locator(f'[data-gl-cat={cat}]').click();page.locator('#glRows .gl-card').filter(has_text=title).locator('button').last.click();page.locator('.gl-work-dialog').wait_for();assert page.locator('#glRating').is_visible();assert not page.locator('#glRename').is_visible();page.locator('summary').filter(has_text='Управление карточкой').click();assert page.locator('#glRename').is_visible();page.locator('summary').filter(has_text='Управление карточкой').click();assert page.evaluate('document.querySelector("#modal").scrollWidth <= document.querySelector("#modal").clientWidth+1');page.locator('#glRating').click();page.locator('[data-pick-tier="2"]').click();page.locator('#glRatingSave').click();page.locator('#glRows .gl-card').filter(has_text=title).locator('button').last.click();assert '★' in page.locator('#glRating').inner_text();page.locator('#glRating').click();page.locator('[data-pick-tier="0"]').click();page.locator('#glRatingSave').click();page.locator('#glRows .gl-card').filter(has_text=title).locator('button').last.click();page.locator('#cancel').click()
 page.locator('[data-tab=rating]').click();page.locator('[data-rating=anime]').click();assert page.locator('#tierBoard .tier-card').count()==1;assert page.locator('#tierBoard [data-tier="0"] .tier-card').count()==1;assert page.locator('#tierBoard img').get_attribute('src')=='https://example.test/cover.jpg';page.locator('#ratingFromLibrary').click();assert page.locator('[data-gl-cat=anime]').get_attribute('class').find('active')!=-1
 page.locator('[data-gl-cat=series]').click();page.locator('#glRows .gl-card').filter(has_text='Менталист').locator('button').last.click();page.wait_for_timeout(350);page.set_viewport_size({'width':1280,'height':900});page.wait_for_timeout(300);assert page.locator('#modal').bounding_box()['width']>600
 # The same card in all three existing worlds. Changing theme must not alter ratings.
 for world in ('overworld','nether','end'):
  page.locator('#cancel').click();page.locator('#worldButton').click();page.locator(f'[data-choice={world}]').click();page.locator('#cancel').click();page.locator('#glRows .gl-card').filter(has_text='Менталист').locator('button').last.click();page.wait_for_timeout(350);assert page.locator('html').get_attribute('data-world')==world;assert page.locator('#glRating').is_visible();assert page.evaluate('document.querySelector("#modal").scrollWidth <= document.querySelector("#modal").clientWidth+1')
 assert not errors,errors
 print('Browser passed: 3 categories, rating create/edit, no duplicate, poster, hidden controls, mobile width and desktop width, rating navigation');b.close()
