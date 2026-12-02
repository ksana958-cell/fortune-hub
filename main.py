"""Fortune Hub: HTTP mini app + Telegram long polling. Python 3.11, stdlib only."""
import json
import gzip
from functools import lru_cache
import logging
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from time import sleep
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
log = logging.getLogger('fortune')
BASE = Path(__file__).resolve().parent
TOKEN = os.getenv('BOT_TOKEN') or os.getenv('TELEGRAM_BOT_TOKEN') or os.getenv('API_TOKEN')
PORT = int(os.getenv('PORT', '3000'))
# Flat repository layout; legacy folder is supported for older deployments.
HTML_PATH = next((p for p in (BASE / 'index.html', BASE / 'public' / 'index.html') if p.is_file()), BASE / 'index.html')

@lru_cache(maxsize=8)
def static_bytes(name,mtime_ns,compressed=False):
    data=(BASE/name).read_bytes()
    return gzip.compress(data,compresslevel=5,mtime=0) if compressed else data

def read_page():
    data = HTML_PATH.read_bytes()
    if not data.strip():
        raise ValueError('HTML file is empty')
    return data

def app_url():
    for key in ('WEBAPP_URL', 'DOMAIN', 'WEBHOOK_URL'):
        value = os.getenv(key, '').strip()
        if not value:
            continue
        if '://' not in value:
            value = 'https://' + value
        u = urlsplit(value)
        if u.scheme == 'https' and u.hostname and not u.username and not u.password:
            return 'https://' + u.netloc + (u.path.rstrip('/') if key == 'WEBAPP_URL' else '') + '/'
    return None

import hashlib
import hmac
import sqlite3
import time
from urllib.parse import parse_qsl, urlencode
from threading import Lock
import steam_monitor
import storage
import stability
import advancement
import destiny
import destiny_meta
import steam_library
import catalog
import anime_watch
import poster_watch
from steam_queue import SteamQueue

DATA = Path(os.getenv('DATA_DIR', str(BASE / 'data')))
DB = DATA / 'fortune-v4.sqlite3'
STEAM_LOCK = Lock()
STEAM_CACHE = {}
STEAM_REQUESTS = []

def auth_user(raw):
    if not TOKEN or not isinstance(raw, str) or len(raw)>16000:
        raise ValueError('Открой приложение внутри Telegram')
    pairs = parse_qsl(raw, keep_blank_values=True, max_num_fields=100)
    fields = dict(pairs)
    if len(fields)!=len(pairs):raise ValueError('Повторяющиеся поля подписи')
    signature = fields.pop('hash', '')
    check = '\n'.join(f'{k}={v}' for k,v in sorted(fields.items()))
    secret = hmac.new(b'WebAppData', TOKEN.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(signature, hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()):
        raise ValueError('Подпись Telegram недействительна')
    if not -60 <= time.time()-int(fields.get('auth_date','0')) <= 86400:
        raise ValueError('Сессия истекла, открой Mini App заново')
    uid = json.loads(fields['user'])['id']
    if type(uid) is not int or uid<=0: raise ValueError('Некорректный пользователь')
    return str(uid)

def db_open():
    return storage.connect(DB)

def sync_action(uid, req):
    conn=db_open()
    try:
        if req.get('action')=='put' and (req.get('protocol') not in (442,450) or req.get('protocol')==442 and advancement.activated(conn,uid)):return 409,{'ok':False,'error':'Обнови Mini App до 4.5'}
        return storage.sync(conn,uid,req,TOKEN)
    finally:conn.close()

def _steam_call(path, **params):
    url='https://api.steampowered.com/'+path+'?'+urlencode(params)
    with urlopen(Request(url,headers={'User-Agent':'FortuneHub/4.3'}),timeout=10) as r: return json.load(r)

steam_call=SteamQueue(_steam_call)

def steam_action(uid,req):
    key=os.getenv('STEAM_API_KEY','').strip(); sid=os.getenv('STEAM_ID64','').strip(); owner=os.getenv('STEAM_OWNER_ID','').strip()
    if not key or not sid.isdigit() or len(sid)!=17 or not owner: return 503,{'ok':False,'error':'Настрой STEAM_API_KEY, STEAM_ID64, STEAM_OWNER_ID в BotHost'}
    if uid!=owner: return 403,{'ok':False,'error':'Steam подключён только для владельца бота'}
    app=str(req.get('appid',''))
    if not app.isdigit() or not 1<=len(app)<=10: return 400,{'ok':False,'error':'Некорректный AppID'}
    account=owner+':'+sid
    with STEAM_LOCK:
        now=time.time();cached=STEAM_CACHE.get((account,app))
        if cached and now-cached[0]<300:
            c=db_open()
            try:
                snap,stamp=storage.steam_snapshot(c,account,app)
                if snap:return 200,{'ok':True,**{k:snap.get(k) for k in ('hours','total','earned','achievements')},'perfect':storage.steam_perfect(snap) and not storage.schema_conflict(c,account,app,snap),'updated':stamp}
            finally:c.close()
        STEAM_REQUESTS[:]=[t for t in STEAM_REQUESTS if now-t<60]
        if len(STEAM_REQUESTS)>=12:return 429,{'ok':False,'error':'Слишком много запросов. Повтори через минуту.'}
        STEAM_REQUESTS.append(now)
    hours=earned=total=None
    details=None;stats=None
    try:
        data=steam_call('IPlayerService/GetOwnedGames/v1/',key=key,steamid=sid,include_played_free_games=1,**{'appids_filter[0]':app})
        game=next((x for x in data.get('response',{}).get('games',[]) if str(x.get('appid'))==app),None)
        if game is not None: hours=round(game.get('playtime_forever',0)/60,2)
    except Exception: pass
    try:
        stats=steam_library.player_stats(steam_call,key,sid,app)
        if stats is not None:
            total=stats['total'];earned=stats['earned'];details=stats['achievements']
    except Exception: pass
    if hours is None and total is None: return 502,{'ok':False,'error':'Steam не вернул статистику. Проверь AppID, ключ и публичность сведений об играх.'}
    result={'ok':True,'hours':hours,'total':total,'earned':earned,'achievements':details,**{k:stats[k] for k in ('source','schema_total','schema_keys') if stats and k in stats}}
    c=db_open()
    try:
        c.execute('BEGIN IMMEDIATE');storage.record_steam(c,account,app,result,int(now*1000));snap,stamp=storage.steam_snapshot(c,account,app);result={'ok':True,**{k:snap.get(k) for k in ('hours','total','earned','achievements')},'perfect':storage.steam_perfect(snap) and not storage.schema_conflict(c,account,app,snap),'updated':stamp};c.commit()
    finally:c.close()
    with STEAM_LOCK:
        if len(STEAM_CACHE)>500: STEAM_CACHE.clear()
        STEAM_CACHE[(account,app)]=(now,result)
    return 200,result

def catalog_action(uid,req):
    owner=os.getenv('CATALOG_OWNER_ID','').strip() or os.getenv('STEAM_OWNER_ID','').strip()
    if owner and uid!=owner:return 403,{'ok':False,'error':'Внешние каталоги доступны владельцу бота'}
    status,data=catalog.action(req)
    c=db_open()
    try:
        p=req.get("source")
        if p in catalog.PROVIDERS:stability.note(c,uid,p,status,"Запрос успешен" if status==200 else data.get("error","Ошибка"));c.commit()
    finally:c.close()
    return status,data

class Handler(BaseHTTPRequestHandler):
    timeout=30
    def do_POST(self):
        path=urlsplit(self.path).path
        if path not in ('/api/sync','/api/steam','/api/steam-monitor','/api/steam-library','/api/catalog','/api/anime-watch','/api/posters','/api/destiny','/api/destiny-meta','/api/stability','/api/advancement'):
            self.send_error(404);return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=12_100_000:
                self.reply_json(413,{'ok':False,'error':'Слишком большой запрос'});return
            req=json.loads(self.rfile.read(length))
            if not isinstance(req,dict):raise ValueError('invalid JSON')
            uid=auth_user(req.get('initData'))
        except Exception:
            self.reply_json(401,{'ok':False,'error':'Не удалось проверить сессию Telegram. Открой приложение заново.'});return
        try:
            status,data=advancement.action(db_open,uid,req) if path=='/api/advancement' else stability.action(db_open,uid,req) if path=='/api/stability' else destiny_meta.action(db_open,uid,req) if path=='/api/destiny-meta' else destiny.action(db_open,uid,req) if path=='/api/destiny' else poster_watch.action(db_open,uid,req) if path=='/api/posters' else anime_watch.action(db_open,uid,req,TOKEN) if path=='/api/anime-watch' else catalog_action(uid,req) if path=='/api/catalog' else sync_action(uid,req) if path=='/api/sync' else steam_monitor.get_status(db_open,uid) if path=='/api/steam-monitor' else steam_library.action(db_open,uid,req) if path=='/api/steam-library' else steam_action(uid,req)
            self.reply_json(status,data)
        except Exception as exc:
            log.error('API %s: %s',path,type(exc).__name__)
            self.reply_json(500,{'ok':False,'error':'Ошибка серверного хранилища или интеграции'})
    def reply_json(self,status,data):
        raw=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        self.serve(False)
    def do_HEAD(self):
        self.serve(True)
    def serve(self, head):
        url = urlsplit(self.path);path=url.path;compressed=False
        if path in ('/', '/index.html'):
            try:
                data = read_page()
            except (OSError, ValueError) as exc:
                log.error('Mini App page unavailable at %s: %s', HTML_PATH, exc)
                self.send_error(503, 'Mini App HTML unavailable; check index.html')
                return
            kind = 'text/html; charset=utf-8'
        elif path in ('/app.js','/app.css','/foundation.js','/library43.js','/library43.css','/anime431.js','/destiny.js','/destiny.css','/advancement.js','/advancement.css','/studio.css'):
            file=BASE/path[1:];compressed='gzip' in self.headers.get('Accept-Encoding','').lower()
            data=static_bytes(path[1:],file.stat().st_mtime_ns,compressed)
            kind='text/css; charset=utf-8' if path.endswith('.css') else 'text/javascript; charset=utf-8'
        elif storage.REF.fullmatch(path):
            c=db_open()
            try:row=c.execute('SELECT mime,data FROM f42_media WHERE token=?',(path[7:],)).fetchone()
            finally:c.close()
            if not row:self.send_error(404);return
            kind,data=row
        elif path == '/health':
            try:
                read_page()
                for name in ('app.js','app.css','foundation.js','library43.js','library43.css','anime431.js','destiny.js','destiny.css','advancement.js','advancement.css','studio.css'):
                    if not (BASE/name).stat().st_size:raise ValueError(name)
                c=db_open()
                try:
                    c.execute('SELECT 1 FROM f42_users LIMIT 1').fetchone()
                    c.execute('SELECT 1 FROM f421_library LIMIT 1').fetchone()
                    c.execute('SELECT 1 FROM f43_version LIMIT 1').fetchone()
                    for table in ('r45_profile','r45_xp','r45_wallet','r45_inventory','r456_studio','r456_bond','r456_claims','r456_secrets'):
                        c.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone()
                finally:c.close()
            except (OSError, ValueError,sqlite3.Error):
                self.send_error(503, 'Mini App HTML unavailable')
                return
            data, kind = b'ok\n', 'text/plain; charset=utf-8'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'private, max-age=86400' if path.startswith('/media/') else 'public, max-age=86400' if path in ('/app.js','/app.css','/foundation.js','/library43.js','/library43.css','/anime431.js','/destiny.js','/destiny.css','/advancement.js','/advancement.css','/studio.css') and url.query in ('v=442','v=450','v=451','v=452','v=453','v=454','v=455','v=456','v=457','v=4571','v=4572') else 'no-store')
        if path in ('/app.js','/app.css','/foundation.js','/library43.js','/library43.css','/anime431.js','/destiny.js','/destiny.css','/advancement.js','/advancement.css','/studio.css'):self.send_header('Vary','Accept-Encoding')
        if compressed:self.send_header('Content-Encoding','gzip')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        if not head:
            self.wfile.write(data)
    def log_message(self, fmt, *args):
        pass

def telegram(method, payload=None, timeout=40):
    req = Request(f'https://api.telegram.org/bot{TOKEN}/{method}', data=json.dumps(payload or {}).encode(), headers={'Content-Type':'application/json'})
    try:
        with urlopen(req, timeout=timeout) as resp:
            result = json.load(resp)
    except HTTPError as exc:
        raise RuntimeError(f'Telegram {method}: HTTP {exc.code}') from None
    except Exception as exc:
        raise RuntimeError(f'Telegram {method}: {type(exc).__name__}') from None
    if not result.get('ok'):
        raise RuntimeError(f'Telegram {method}: request rejected')
    return result['result']

def poll():
    if not TOKEN:
        log.warning('BOT_TOKEN missing; web app only')
        return
    url = app_url()
    if not url:
        log.warning('HTTPS domain unavailable; set WEBAPP_URL after assigning a domain')
    else:
        log.info('Mini App URL: %s', url)
    configured = False
    offset = 0
    while True:
        try:
            if not configured:
                telegram('deleteWebhook', {'drop_pending_updates': False})
                telegram('setMyCommands', {'commands':[{'command':'start','description':'Открыть Fortune Hub'},{'command':'help','description':'Как пользоваться'}]})
                if url:
                    telegram('setChatMenuButton', {'menu_button':{'type':'web_app','text':'Fortune Hub','web_app':{'url':url}}})
                configured = True
                log.info('Telegram bot ready')
            for update in telegram('getUpdates', {'offset':offset,'timeout':25,'allowed_updates':['message']}):
                offset = max(offset, update['update_id']+1)
                m = update.get('message',{})
                chat = m.get('chat',{})
                cmd = m.get('text','').split(maxsplit=1)
                if chat.get('type') != 'private' or not cmd or cmd[0].split('@')[0] not in ('/start','/help','/app'):
                    continue
                reply = {'chat_id':chat['id'],'text':'🌿 Fortune Hub\n\nТри колеса — игры, аниме и сериалы. Выбирай случайно, следи за прогрессом и составляй рейтинг.'}
                if url:
                    reply['reply_markup'] = {'inline_keyboard':[[{'text':'🌱 Открыть Fortune Hub','web_app':{'url':url}}]]}
                else:
                    reply['text'] += '\n\nПриложение ещё не привязано к HTTPS-домену.'
                try:
                    telegram('sendMessage', reply)
                except RuntimeError as exc:
                    log.warning('%s', exc)
        except RuntimeError as exc:
            log.warning('%s; retrying', exc)
            sleep(5)

def backup_loop():
    while True:
        try:storage.daily_backup(DB)
        except Exception as exc:log.warning('Database backup failed: %s',type(exc).__name__)
        sleep(1800)

def main():
    try:
        page = read_page()
        for name in ('app.js','app.css','foundation.js','library43.js','library43.css','anime431.js','destiny.js','destiny.css','advancement.js','advancement.css','studio.css'):
            if not (BASE/name).stat().st_size:raise ValueError(name+' is empty')
    except (OSError, ValueError) as exc:
        raise SystemExit(f'Mini App HTML missing or invalid: {HTML_PATH}: {exc}. Upload index.html next to main.py and rebuild.') from None
    log.info('Mini App HTML ready: %s (%d bytes)', HTML_PATH, len(page))
    snapshot442=DATA/'fortune-before-4.4.2.sqlite3'
    if DB.is_file() and not snapshot442.exists():storage.backup_database(DB,snapshot442)
    snapshot45=DATA/'fortune-before-4.5.sqlite3'
    if DB.is_file() and not snapshot45.exists():storage.backup_database(DB,snapshot45)
    snapshot457=DATA/'fortune-before-4.5.7.sqlite3'
    if DB.is_file() and not snapshot457.exists():storage.backup_database(DB,snapshot457)
    storage.initialize(DB)
    snapshot=DATA/'fortune-before-4.3.sqlite3'
    if not snapshot.exists():storage.backup_database(DB,snapshot)
    snapshot431=DATA/'fortune-before-4.3.1.sqlite3'
    if not snapshot431.exists():storage.backup_database(DB,snapshot431)
    snapshot44=DATA/'fortune-before-4.4.sqlite3'
    if not snapshot44.exists():storage.backup_database(DB,snapshot44)
    snapshot442=DATA/'fortune-before-4.4.2.sqlite3'
    if not snapshot442.exists():storage.backup_database(DB,snapshot442)
    c=db_open()
    destiny.tables(c)
    destiny_meta.tables(c)
    anime_watch.tables(c)
    poster_watch.tables(c)
    c.execute('CREATE TABLE IF NOT EXISTS f43_version(version INTEGER PRIMARY KEY)');c.execute('INSERT OR IGNORE INTO f43_version VALUES(43)');c.commit();c.close()
    c=db_open()
    try:steam_library.initialize(c)
    finally:c.close()
    # Migrate existing users before serving or starting monitor. Failure leaves legacy rows intact.
    if TOKEN:
        c=db_open()
        try:
            for (uid,) in c.execute('SELECT uid FROM states').fetchall():
                try:
                    c.execute('BEGIN IMMEDIATE');storage.migrate(c,uid,TOKEN);c.commit()
                except Exception as exc:
                    c.rollback();log.error('Migration blocked for one collection: %s; legacy data retained',type(exc).__name__)
        finally:c.close()
    c=db_open()
    try:
        for (uid,) in c.execute('SELECT uid FROM f42_users').fetchall():
            c.execute('BEGIN IMMEDIATE')
            try:storage.migrate43(c,uid);c.commit()
            except Exception:c.rollback();raise
    finally:c.close()
    c=db_open()
    try:
        c.execute('BEGIN IMMEDIATE');stability.migrate(c);c.commit()
    finally:c.close()
    log.info('Foundation storage ready (schema 43-compatible)')
    server = ThreadingHTTPServer(('0.0.0.0', PORT), Handler)
    log.info('HTTP listening on 0.0.0.0:%s', PORT)
    Thread(target=backup_loop, daemon=True).start()
    Thread(target=poll, daemon=True).start()
    Thread(target=steam_monitor.loop, args=(db_open,steam_call,telegram), daemon=True).start()
    Thread(target=steam_library.loop, args=(db_open,steam_call), daemon=True).start()
    Thread(target=anime_watch.loop, args=(db_open,TOKEN), daemon=True).start()
    Thread(target=poster_watch.loop, args=(db_open,), daemon=True).start()
    Thread(target=destiny_meta.loop, args=(db_open,), daemon=True).start()
    server.serve_forever()

if __name__ == '__main__':
    main()
