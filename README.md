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

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.serve(False)
    def do_HEAD(self):
        self.serve(True)
    def serve(self, head):
        path = urlsplit(self.path).path
        if path in ('/', '/index.html'):
            data = (BASE / 'public' / 'index.html').read_bytes()
            kind = 'text/html; charset=utf-8'
        elif path == '/health':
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
    server = ThreadingHTTPServer(('0.0.0.0', PORT), Handler)
    log.info('HTTP listening on 0.0.0.0:%s', PORT)
    Thread(target=poll, daemon=True).start()
    server.serve_forever()

if __name__ == '__main__':
    main()
