#!/usr/bin/env python3
"""TLS-terminating, rate-limiting, caching proxy for one MediaWiki host.

The CDN in front of the wiki answers with a JS bot challenge after roughly 120
requests, regardless of user agent or query params. The scraper runs with
`wiki.pluralitycn.com` resolving to this proxy (container host mapping), so every
API call, ResourceLoader bundle and image passes through here: paced upstream,
retried with backoff on challenge, and cached on disk so a failed attempt never
re-fetches what it already has.
"""
import http.server, socketserver, ssl, urllib.request, hashlib, os, time, json, threading

UP = 'https://wiki.pluralitycn.com'
LISTEN_IP = os.environ.get('PACER_IP', '172.17.0.1')
LISTEN_PORT = int(os.environ.get('PACER_PORT', '8443'))
CACHE = os.environ.get('PACER_CACHE', '/srv/pluralitycn-archive/cache')
RATE = float(os.environ.get('PACER_RATE', '1.2'))
CH_WAIT = float(os.environ.get('PACER_BACKOFF', '45'))
CH_TRIES = int(os.environ.get('PACER_TRIES', '120'))
CERT = os.environ.get('PACER_CERT', '/srv/pluralitycn-archive/pacer.pem')
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36')

stats = {'hit': 0, 'miss': 0, 'challenge': 0, 'upstream': 0, 'err': 0}
gate = threading.Semaphore(1)
_next = [0.0]


def throttle():
    with gate:
        now = time.time()
        if now < _next[0]:
            time.sleep(_next[0] - now)
        _next[0] = max(time.time(), _next[0]) + 1.0 / RATE


def paths(key):
    d = os.path.join(CACHE, key[:2])
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, key + '.meta'), os.path.join(d, key + '.body')


def is_challenge(body, ctype):
    head = body[:4000]
    if 'json' in ctype and not head.startswith(b'<script>'):
        return b'tst_status' in head or b'EO_Bot' in head
    return b'tst_status' in head or b'EO_Bot_Ssid' in head or head.startswith(b'<script>')


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *a):
        pass

    def _send(self, status, ctype, body):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.close_connection = True
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def handle_one(self, body_in):
        if self.path.startswith('/__stats'):
            return self._send(200, 'application/json', json.dumps(stats).encode())

        key = hashlib.sha1((self.command + ' ' + self.path).encode()).hexdigest()
        meta_f, body_f = paths(key)
        if body_in is None and os.path.exists(body_f):
            meta = json.load(open(meta_f, encoding='utf-8'))
            stats['hit'] += 1
            return self._send(meta['status'], meta['ctype'], open(body_f, 'rb').read())

        headers = {'user-agent': UA, 'accept': self.headers.get('accept', '*/*'),
                   'accept-language': 'zh-CN,zh;q=0.9', 'referer': UP + '/',
                   'accept-encoding': 'identity'}
        err = None
        for _ in range(CH_TRIES):
            throttle()
            req = urllib.request.Request(UP + self.path, data=body_in,
                                         headers=headers, method=self.command)
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    status = r.status
                    ctype = r.headers.get('Content-Type', '')
                    data = r.read()
            except Exception as e:
                err = e
                stats['err'] += 1
                time.sleep(5)
                continue
            stats['upstream'] += 1
            if is_challenge(data, ctype):
                stats['challenge'] += 1
                time.sleep(CH_WAIT)
                continue
            if body_in is None:
                json.dump({'status': status, 'ctype': ctype},
                          open(meta_f, 'w', encoding='utf-8'))
                open(body_f, 'wb').write(data)
            stats['miss'] += 1
            return self._send(status, ctype, data)
        self._send(502, 'text/plain', f'pacer gave up: {err}'.encode())

    def do_GET(self):
        self.handle_one(None)

    def do_HEAD(self):
        self.handle_one(None)

    def do_POST(self):
        n = int(self.headers.get('content-length') or 0)
        self.handle_one(self.rfile.read(n) if n else b'')


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == '__main__':
    os.makedirs(CACHE, exist_ok=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT)
    srv = Server((LISTEN_IP, LISTEN_PORT), Handler)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    print(f'pacer {LISTEN_IP}:{LISTEN_PORT} (TLS) -> {UP} rate={RATE}/s', flush=True)
    srv.serve_forever()
