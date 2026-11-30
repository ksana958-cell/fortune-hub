"""Fortune Hub: HTTP mini app + Telegram long polling. Python 3.11, stdlib only."""
import json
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

DATA = Path(os.getenv('DATA_DIR', str(BASE / 'data')))
DB = DATA / 'fortune-v4.sqlite3'
STEAM_LOCK = Lock()
STEAM_CACHE = {}
STEAM_REQUESTS = []

def auth_user(raw):
    if not TOKEN or not isinstance(raw, str) or len(raw)>16000:
        raise ValueError('Открой приложение внутри Telegram')
    fields = dict(parse_qsl(raw, keep_blank_values=True))
    signature = fields.pop('hash', '')
    check = '\n'.join(f'{k}={v}' for k,v in sorted(fields.items()))
    secret = hmac.new(b'WebAppData', TOKEN.encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(signature, hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()):
        raise ValueError('Подпись Telegram недействительна')
    if not -60 <= time.time()-int(fields.get('auth_date','0')) <= 86400:
        raise ValueError('Сессия истекла, открой Mini App заново')
    uid = json.loads(fields['user'])['id']
    if not isinstance(uid,int) or uid<=0: raise ValueError('Некорректный пользователь')
    return str(uid)

def db_open():
    DATA.mkdir(parents=True, exist_ok=True)
    conn=sqlite3.connect(DB, timeout=15)
    conn.execute('CREATE TABLE IF NOT EXISTS states (uid TEXT PRIMARY KEY, rev INTEGER NOT NULL, state TEXT NOT NULL)')
    conn.execute('CREATE TABLE IF NOT EXISTS backups (uid TEXT, rev INTEGER, state TEXT, PRIMARY KEY(uid,rev))')
    return conn

def sync_action(uid, req):
    conn=db_open()
    try:
        if req.get('action')=='get':
            row=conn.execute('SELECT rev,state FROM states WHERE uid=?',(uid,)).fetchone()
            return 200, {'ok':True,'rev':row[0] if row else 0,'state':json.loads(row[1]) if row else None}
        if req.get('action')=='backup':
            row=conn.execute('SELECT rev,state FROM backups WHERE uid=? ORDER BY rev DESC LIMIT 1',(uid,)).fetchone()
            return 200, {'ok':True,'rev':row[0] if row else 0,'state':json.loads(row[1]) if row else None}
        if req.get('action')!='put': return 400, {'ok':False,'error':'Неизвестная операция'}
        state=req.get('state')
        if not isinstance(state,dict) or not isinstance(state.get('categories'),dict) or not isinstance(state.get('ratings'),list): return 400, {'ok':False,'error':'Некорректная копия'}
        raw=json.dumps(state,ensure_ascii=False,separators=(',',':'))
        if len(raw.encode())>2_000_000: return 413, {'ok':False,'error':'Копия слишком большая (2 МБ). Экспортируй данные.'}
        conn.execute('BEGIN IMMEDIATE')
        row=conn.execute('SELECT rev,state FROM states WHERE uid=?',(uid,)).fetchone()
        rev=row[0] if row else 0
        if req.get('rev')!=rev: return 409, {'ok':False,'error':'Конфликт версий: другая копия уже записана'}
        if row:
            conn.execute('INSERT OR REPLACE INTO backups VALUES(?,?,?)',(uid,rev,row[1]))
            conn.execute('DELETE FROM backups WHERE uid=? AND rev NOT IN (SELECT rev FROM backups WHERE uid=? ORDER BY rev DESC LIMIT 3)',(uid,uid))
        conn.execute('INSERT OR REPLACE INTO states VALUES(?,?,?)',(uid,rev+1,raw));conn.commit()
        return 200, {'ok':True,'rev':rev+1}
    finally: conn.close()

def steam_call(path, **params):
    url='https://api.steampowered.com/'+path+'?'+urlencode(params)
    with urlopen(Request(url,headers={'User-Agent':'FortuneHub/4.0'}),timeout=10) as r: return json.load(r)

def steam_action(uid,req):
    key=os.getenv('STEAM_API_KEY','').strip(); sid=os.getenv('STEAM_ID64','').strip(); owner=os.getenv('STEAM_OWNER_ID','').strip()
    if not key or not sid.isdigit() or len(sid)!=17 or not owner: return 503,{'ok':False,'error':'Настрой STEAM_API_KEY, STEAM_ID64, STEAM_OWNER_ID в BotHost'}
    if uid!=owner: return 403,{'ok':False,'error':'Steam подключён только для владельца бота'}
    app=str(req.get('appid',''))
    if not app.isdigit() or not 1<=len(app)<=10: return 400,{'ok':False,'error':'Некорректный AppID'}
    with STEAM_LOCK:
        now=time.time();cached=STEAM_CACHE.get(app)
        if cached and now-cached[0]<300:return 200,cached[1]
        STEAM_REQUESTS[:]=[t for t in STEAM_REQUESTS if now-t<60]
        if len(STEAM_REQUESTS)>=12:return 429,{'ok':False,'error':'Слишком много запросов. Повтори через минуту.'}
        STEAM_REQUESTS.append(now)
    hours=earned=total=None
    details=None
    try:
        data=steam_call('IPlayerService/GetOwnedGames/v1/',key=key,steamid=sid,include_played_free_games=1,**{'appids_filter[0]':app})
        game=next((x for x in data.get('response',{}).get('games',[]) if str(x.get('appid'))==app),None)
        if game is not None: hours=round(game.get('playtime_forever',0)/60,2)
    except Exception: pass
    try:
        data=steam_call('ISteamUserStats/GetPlayerAchievements/v1/',key=key,steamid=sid,appid=app,l='russian')
        player=data.get('playerstats',{}); ach=player.get('achievements')
        if player.get('success') and isinstance(ach,list):
            total=len(ach);earned=sum(x.get('achieved')==1 for x in ach)
            details=[{'key':str(x.get('apiname',''))[:150],'name':str(x.get('name') or x.get('apiname',''))[:180],'done':x.get('achieved')==1} for x in ach[:1000]]
    except Exception: pass
    if hours is None and total is None: return 502,{'ok':False,'error':'Steam не вернул статистику. Проверь AppID, ключ и публичность сведений об играх.'}
    result={'ok':True,'hours':hours,'total':total,'earned':earned,'achievements':details}
    with STEAM_LOCK:
        if len(STEAM_CACHE)>500: STEAM_CACHE.clear()
        STEAM_CACHE[app]=(now,result)
    return 200,result

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        path=urlsplit(self.path).path
        if path not in ('/api/sync','/api/steam','/api/steam-monitor'):
            self.send_error(404);return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=2_100_000:
                self.reply_json(413,{'ok':False,'error':'Слишком большой запрос'});return
            req=json.loads(self.rfile.read(length))
            uid=auth_user(req.get('initData'))
        except Exception:
            self.reply_json(401,{'ok':False,'error':'Не удалось проверить сессию Telegram. Открой приложение заново.'});return
        try:
            status,data=sync_action(uid,req) if path=='/api/sync' else steam_monitor.get_status(db_open,uid) if path=='/api/steam-monitor' else steam_action(uid,req)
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
        path = urlsplit(self.path).path
        if path in ('/', '/index.html'):
            try:
                data = read_page()
            except (OSError, ValueError) as exc:
                log.error('Mini App page unavailable at %s: %s', HTML_PATH, exc)
                self.send_error(503, 'Mini App HTML unavailable; check index.html')
                return
            kind = 'text/html; charset=utf-8'
        elif path == '/health':
            try:
                read_page()
            except (OSError, ValueError):
                self.send_error(503, 'Mini App HTML unavailable')
                return
            data, kind = b'ok\n', 'text/plain; charset=utf-8'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-cache')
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

def main():
    try:
        page = read_page()
    except (OSError, ValueError) as exc:
        raise SystemExit(f'Mini App HTML missing or invalid: {HTML_PATH}: {exc}. Upload index.html next to main.py and rebuild.') from None
    log.info('Mini App HTML ready: %s (%d bytes)', HTML_PATH, len(page))
    server = ThreadingHTTPServer(('0.0.0.0', PORT), Handler)
    log.info('HTTP listening on 0.0.0.0:%s', PORT)
    Thread(target=poll, daemon=True).start()
    Thread(target=steam_monitor.loop, args=(db_open,steam_call,telegram), daemon=True).start()
    server.serve_forever()

if __name__ == '__main__':
    main()
