"""4.3 metadata adapters. No arbitrary server-side URLs, no secrets in responses."""
import os,re,json,time,threading,html
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from collections import OrderedDict
CACHE=OrderedDict(); LOCK=threading.Lock(); NEXT={}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
OPENER=build_opener(NoRedirect())
PROVIDERS={'steam':'games','shikimori':'anime','animelib':'anime','tmdb':'series','kinopoisk':'series','imdb':'series'}

def text(x,n=300):return str(x or '')[:n]
def num(x):
    try:return max(0,min(100000,int(x)))
    except (ValueError,TypeError):return 0

def http(url,params=None,headers=None,body=None):
    if params:url+='?'+urlencode(params,doseq=True)
    host=urlsplit(url).hostname
    with LOCK:
        now=time.monotonic(); delay=max(0,NEXT.get(host,0)-now)
        if delay>2:raise ValueError('Каталог занят, повтори запрос позже')
        NEXT[host]=now+delay+1
    if delay:time.sleep(delay)
    h={'User-Agent':'FortuneHub/4.3 (personal media catalog)','Accept':'application/json',**(headers or {})}
    if body is not None:h['Content-Type']='application/json'
    with OPENER.open(Request(url,headers=h,data=json.dumps(body).encode() if body is not None else None),timeout=10) as r:
        raw=r.read(3_000_001)
        if len(raw)>3_000_000:raise ValueError('Слишком большой ответ каталога')
        return json.loads(raw)

def image(x):
    x=text(x,1000);u=urlsplit(x)
    return x if u.scheme=='https' and u.hostname and not u.username and not u.password else ''
def plain(x):return html.unescape(re.sub(r'<[^>]*>','',text(x,10000)))[:4000]
def year(x):
    m=re.search(r'\b(19\d{2}|20\d{2})\b',str(x or ''));return int(m[0]) if m else None
def season(n,total,name=None):return {'number':n,'name':text(name or f'Сезон {n}',100),'total':num(total)}
def row(p,i,name,**kw):
    return {'source':p,'id':str(i),'name':text(name,150),'year':None,'poster':'','backdrop':'','description':'','genres':[],'seasons':[], 'runtime':0,'links':{},**kw}
def steam_images(i):
    return {'poster':f'https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{i}/library_600x900.jpg','backdrop':f'https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/{i}/header.jpg'}
def tmdb(path,**params):
    key=os.getenv('TMDB_API_KEY','').strip();token=os.getenv('TMDB_READ_TOKEN','').strip()
    if not (key or token):raise ValueError('Добавь TMDB_API_KEY или TMDB_READ_TOKEN в BotHost')
    return http('https://api.themoviedb.org/3/'+path,{'language':'ru-RU',**params,**({'api_key':key} if not token else {})},{'Authorization':'Bearer '+token} if token else {})
def tmimg(path,size):return 'https://image.tmdb.org/t/p/'+size+path if isinstance(path,str) and re.fullmatch(r'/[\w.-]+',path) else ''
def tmrow(d):
    i=d['id'];links={'TMDB':f'https://www.themoviedb.org/tv/{i}'};im=(d.get('external_ids') or {}).get('imdb_id')
    if isinstance(im,str) and re.fullmatch(r'tt\d+',im):links['IMDb']='https://www.imdb.com/title/'+im+'/'
    return row('tmdb',i,d.get('name') or d.get('original_name'),year=year(d.get('first_air_date')),poster=tmimg(d.get('poster_path'),'w342'),backdrop=tmimg(d.get('backdrop_path'),'w780'),description=plain(d.get('overview')),genres=[text(g.get('name'),80) for g in d.get('genres',[]) if isinstance(g,dict)],seasons=[season(s['season_number'],s.get('episode_count'),s.get('name')) for s in d.get('seasons',[]) if isinstance(s,dict) and type(s.get('season_number')) is int and s['season_number']>0],runtime=num((d.get('episode_run_time') or [0])[0]),links=links,status=text(d.get('status'),80))
def shiki(query,by_id=False):
    field='ids' if by_id else 'search';q='query($q:String!){animes('+field+':$q,limit:12){id name russian english synonyms episodes episodesAired duration status airedOn{year} poster{mainUrl} genres{name russian} description}}'
    try:
        r=http('https://shikimori.io/api/graphql',body={'query':q,'variables':{'q':query}})
    except HTTPError as e:
        if e.code not in (400,404,405,422):raise
        return shiki_rest(query,by_id)
    if r.get('errors'):return shiki_rest(query,by_id)
    return [row('shikimori',x['id'],x.get('russian') or x.get('name'),original=text(x.get('name'),500),russian=text(x.get('russian'),500),english=text(x.get('english'),500),synonyms=[text(y,500) for y in (x.get('synonyms') or []) if isinstance(y,str)][:50],year=(x.get('airedOn') or {}).get('year'),poster=image((x.get('poster') or {}).get('mainUrl')),description=plain(x.get('description')),genres=[text(g.get('russian') or g.get('name'),80) for g in x.get('genres',[])],seasons=[season(1,x.get('episodes') or x.get('episodesAired'),'Эпизоды')],runtime=num(x.get('duration')),status=text(x.get('status')),links={'Shikimori':'https://shikimori.io/animes/'+str(x['id'])}) for x in r.get('data',{}).get('animes',[])]
def shiki_rest(query,by_id=False):
    url='https://shikimori.io/api/animes'+('/'+query if by_id else '')
    raw=http(url,None if by_id else {'search':query,'limit':12});rows=[raw] if by_id else raw
    if not isinstance(rows,list):raise ValueError('Shikimori: неизвестный формат REST')
    out=[]
    for x in rows[:12]:
        if not isinstance(x,dict) or not x.get('id'):continue
        poster=(x.get('image') or {}).get('original','')
        if isinstance(poster,str) and poster.startswith('/') and not poster.startswith('//'):poster='https://shikimori.io'+poster
        out.append(row('shikimori',x['id'],x.get('russian') or x.get('name'),original=text(x.get('name'),500),russian=text(x.get('russian'),500),english=text(x.get('english'),500),synonyms=[text(y,500) for y in (x.get('synonyms') or []) if isinstance(y,str)][:50],year=year(x.get('aired_on')),poster=image(poster),description=plain(x.get('description')),genres=[text(g.get('russian') or g.get('name'),80) for g in x.get('genres',[]) if isinstance(g,dict)],seasons=[season(1,x.get('episodes') or x.get('episodes_aired'),'Эпизоды')],runtime=num(x.get('duration')),status=text(x.get('status')),links={'Shikimori':'https://shikimori.io/animes/'+str(x['id'])}))
    return out
def kp(path,params=None):
    key=os.getenv('KINOPOISK_API_KEY','').strip()
    if not key:raise ValueError('Для стороннего Kinopoisk Unofficial нужен KINOPOISK_API_KEY')
    return http('https://kinopoiskapiunofficial.tech/api/v2.2/'+path,params,{'X-API-KEY':key})
def kprow(d):
    i=d['kinopoiskId'];links={'Кинопоиск':f'https://www.kinopoisk.ru/series/{i}/'};im=d.get('imdbId')
    if isinstance(im,str) and re.fullmatch(r'tt\d+',im):links['IMDb']='https://www.imdb.com/title/'+im+'/'
    return row('kinopoisk',i,d.get('nameRu') or d.get('nameOriginal') or d.get('nameEn'),year=year(d.get('year')),poster=image(d.get('posterUrlPreview') or d.get('posterUrl')),description=plain(d.get('description')),genres=[text(g.get('genre'),80) for g in d.get('genres',[])],links=links)
def omdb(**params):
    key=os.getenv('OMDB_API_KEY','').strip()
    if not key:raise ValueError('Для поиска IMDb через OMDb нужен OMDB_API_KEY; либо используй IMDb ID в TMDB')
    r=http('https://www.omdbapi.com/',{'apikey':key,'type':'series',**params})
    if r.get('Response')=='False' and r.get('Error')!='Movie not found!':raise ValueError('OMDb: запрос отклонён')
    return r
def omrow(d):
    i=d['imdbID'];return row('imdb',i,d.get('Title'),year=year(d.get('Year')),poster=image(d.get('Poster')),description=plain(d.get('Plot')),genres=[g.strip() for g in text(d.get('Genre')).split(',') if g.strip() and g!='N/A'],links={'IMDb':f'https://www.imdb.com/title/{i}/','OMDb':'https://www.omdbapi.com/'})
def search(p,q):
    if p=='tmdb':
        r=tmdb('find/'+q,external_source='imdb_id').get('tv_results',[]) if re.fullmatch(r'tt\d+',q) else tmdb('search/tv',query=q,include_adult='false').get('results',[])
        return [tmrow(x) for x in r[:20]]
    if p=='shikimori':return shiki(q)
    if p=='kinopoisk':return [kprow(x) for x in kp('films',{'keyword':q,'type':'TV_SERIES'}).get('items',[])[:20]]
    if p=='imdb':return [detail(p,q)] if re.fullmatch(r'tt\d{5,12}',q) else [omrow(x) for x in omdb(s=q).get('Search',[])[:20]]
    if p=='animelib':
        # Only documented-by-community title metadata, no video endpoints. Opt-in.
        if os.getenv('ANIMELIB_METADATA','')!='1':raise ValueError('AnimeLib: экспериментальный импорт отключён. Открой сайт и скопируй slug тайтла.')
        return [detail(p,q)]
    if p=='steam':
        if q.isdigit():return [detail(p,q)]
        d=http('https://store.steampowered.com/api/storesearch/',{'term':q,'l':'russian','cc':'us'})
        return [row(p,x['id'],x.get('name'),**steam_images(x['id']),links={'Steam':f"https://store.steampowered.com/app/{x['id']}/"}) for x in d.get('items',[])[:20] if x.get('type') in (None,'app')]
    raise ValueError('Неизвестный каталог')
def detail(p,i):
    if p=='imdb':
        if not re.fullmatch(r'tt\d{5,12}',i):raise ValueError('Неверный IMDb ID')
        return omrow(omdb(i=i,plot='short'))
    if p=='animelib':
        if os.getenv('ANIMELIB_METADATA','')!='1':raise ValueError('AnimeLib отключён')
        if not re.fullmatch(r'\d{1,10}--[a-zA-Z0-9_-]{1,180}',i):raise ValueError('Введи slug вида 19783--название-anime из ссылки AnimeLib')
        d=http('https://api.cdnlibs.org/api/anime/'+i,{'fields[]':['summary','episodes_count','time','genres']},{'Site-Id':'5','Referer':'https://v5.animelib.org/'}).get('data',{})
        name=d.get('rus_name') or d.get('name') or d.get('eng_name');
        if not isinstance(name,str):raise ValueError('AnimeLib: формат не подтверждён')
        cover=d.get('cover') or {};return row(p,i,name,description=plain(d.get('summary')),poster=image(cover.get('default') if isinstance(cover,dict) else cover),seasons=[season(1,d.get('episodes_count'),'Эпизоды')],runtime=num(d.get('time')),links={'AnimeLib':'https://animelib.org/ru/anime/'+i})
    if not re.fullmatch(r'[1-9]\d{0,9}',i):raise ValueError('Некорректный ID')
    if p=='tmdb':return tmrow(tmdb('tv/'+i,append_to_response='external_ids'))
    if p=='shikimori':
        r=shiki(i,True)
        if not r:raise ValueError('Тайтл не найден')
        return r[0]
    if p=='kinopoisk':
        d=kp('films/'+i);r=kprow(d)
        try:r['seasons']=[season(s['number'],len(s.get('episodes',[]))) for s in kp('films/'+i+'/seasons').get('items',[]) if s.get('number',0)>0]
        except Exception:r['note']='Сезоны недоступны'
        return r
    if p=='steam':
        d=http('https://store.steampowered.com/api/appdetails',{'appids':i,'l':'russian','cc':'us'}).get(i,{})
        if not d.get('success'):raise ValueError('Steam Store не вернул метаданные')
        d=d['data'];return row(p,i,d.get('name'),**steam_images(i),year=year((d.get('release_date') or {}).get('date')),description=plain(d.get('short_description')),genres=[text(g.get('description'),80) for g in d.get('genres',[])],links={'Steam':f'https://store.steampowered.com/app/{i}/'})
    raise ValueError('Неизвестный каталог')
def action(req):
    p=req.get('source');op=req.get('action');q=text(req.get('query') if op=='search' else req.get('id'),200).strip()
    if not isinstance(p,str) or p not in PROVIDERS or op not in ('search','detail','episodes') or not q:return 400,{'ok':False,'error':'Некорректный запрос каталога'}
    try:
        k=(p,op,q,req.get('season'));now=time.monotonic()
        with LOCK:cached=CACHE.get(k)
        if cached and now-cached[0]<3600:return 200,cached[1]
        if op=='episodes':
            if p!='tmdb' or not re.fullmatch(r'[1-9]\d{0,9}',q) or type(req.get('season')) is not int or not 1<=req['season']<=100:raise ValueError('Неверный сезон')
            d=tmdb('tv/'+q+'/season/'+str(req['season']));result={'ok':True,'episodes':[{'number':num(e.get('episode_number')),'name':text(e.get('name'),200),'date':text(e.get('air_date'),20),'runtime':num(e.get('runtime'))} for e in d.get('episodes',[])[:1000]]}
        else:result={'ok':True,'items':search(p,q) if op=='search' else [detail(p,q)]}
        with LOCK:
            CACHE[k]=(now,result)
            if len(CACHE)>256:CACHE.popitem(last=False)
        return 200,result
    except ValueError as e:return 400,{'ok':False,'error':str(e)[:200]}
    except HTTPError as e:return 502,{'ok':False,'error':f'{p}: HTTP {e.code}. Данные сохранены.'}
    except Exception:return 502,{'ok':False,'error':p+': источник недоступен или изменил формат. Данные сохранены.'}
