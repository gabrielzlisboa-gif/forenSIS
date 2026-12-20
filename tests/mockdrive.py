"""Google Drive, login do Google e Groq simulados para os testes (Playwright).

Nada sai do computador: todas as chamadas a googleapis.com, accounts.google.com e api.groq.com
são respondidas por aqui. As páginas são servidas de um servidor local na raiz do repositório.
"""
import hashlib, http.server, json, re, socketserver, threading, pathlib, urllib.parse, functools

ROOT = pathlib.Path(__file__).resolve().parent.parent
FOLDER = 'application/vnd.google-apps.folder'


class Drive:
    def __init__(self):
        self.files = {}
        self.n = 0
        self.writes = []  # (método, nome do arquivo)

    def add(self, name, parent=None, mime='application/octet-stream', data=b'', app=None, fid=None):
        self.n += 1
        fid = fid or 'f%03d' % self.n
        self.files[fid] = {'id': fid, 'name': name, 'parents': [parent] if parent else ['root'], 'mimeType': mime,
                           'data': data, 'appProperties': app or {}, 'trashed': False}
        return fid

    def folder(self, name, parent='root'):
        return self.add(name, parent, FOLDER)

    def by_name(self, name):
        return [f for f in self.files.values() if f['name'] == name and not f['trashed']]

    def json_of(self, name):
        fs = self.by_name(name)
        return json.loads(fs[0]['data']) if fs else None

    def meta(self, f):
        d = {k: f[k] for k in ('id', 'name', 'mimeType', 'appProperties', 'parents')}
        if f['mimeType'] != FOLDER:
            d['sha256Checksum'] = hashlib.sha256(f['data']).hexdigest()
            d['size'] = str(len(f['data']))
        return d

    def query(self, qs):
        out = []
        for f in self.files.values():
            if f['trashed'] and 'trashed = false' in qs:
                continue
            ok = True
            for m in re.finditer(r"name = '((?:[^'\\]|\\.)*)'", qs):
                ok &= f['name'] == m.group(1).replace("\\'", "'")
            for m in re.finditer(r"'([^']+)' in parents", qs):
                ok &= m.group(1) in f['parents']
            for m in re.finditer(r"mimeType = '([^']+)'", qs):
                ok &= f['mimeType'] == m.group(1)
            if ok:
                out.append(self.meta(f))
        return out

    # ── roteador do Playwright ──
    def handle(self, route, request):
        url = urllib.parse.urlparse(request.url)
        qs = urllib.parse.parse_qs(url.query)
        method = request.method
        path = url.path
        if url.netloc == 'api.groq.com':
            return route.fulfill(status=200, content_type='application/json', body=json.dumps({'text': 'texto simulado'}))
        if url.netloc != 'www.googleapis.com':
            return route.fulfill(status=200, content_type='application/javascript', body='')
        m = re.match(r'^/drive/v3/files/([^/]+)$', path)
        if path == '/drive/v3/files' and method == 'GET':
            return self.ok(route, {'files': self.query(qs.get('q', [''])[0])})
        if m and method == 'GET':
            f = self.files.get(urllib.parse.unquote(m.group(1)))
            if not f:
                return route.fulfill(status=404, body='{}')
            if qs.get('alt') == ['media']:
                return route.fulfill(status=200, body=f['data'], content_type='application/octet-stream')
            return self.ok(route, self.meta(f))
        if m and method == 'PATCH':
            f = self.files[urllib.parse.unquote(m.group(1))]
            body = request.post_data_buffer or b''
            try:
                meta = json.loads(body)
                if meta.get('trashed'):
                    f['trashed'] = True
                f['appProperties'].update(meta.get('appProperties') or {})
            except Exception:
                pass
            return self.ok(route, self.meta(f))
        mu = re.match(r'^/upload/drive/v3/files(?:/([^/]+))?$', path)
        if mu:
            body = request.post_data_buffer or b''
            if method == 'PATCH':
                f = self.files[urllib.parse.unquote(mu.group(1))]
                f['data'] = body
                self.writes.append(('PATCH', f['name']))
                return self.ok(route, self.meta(f))
            ct = request.headers.get('content-type', '')
            b = ct.split('boundary=')[1].encode()
            parts = body.split(b'--' + b)
            meta = json.loads(parts[1].split(b'\r\n\r\n', 1)[1].rstrip(b'\r\n'))
            data = parts[2].split(b'\r\n\r\n', 1)[1][:-2]
            fid = self.add(meta['name'], (meta.get('parents') or ['root'])[0], meta.get('mimeType', ''), data, meta.get('appProperties'))
            self.writes.append(('POST', meta['name']))
            return self.ok(route, self.meta(self.files[fid]))
        if path == '/drive/v3/files' and method == 'POST':
            meta = json.loads(request.post_data_buffer or b'{}')
            fid = self.add(meta['name'], (meta.get('parents') or ['root'])[0], meta.get('mimeType', ''), b'', meta.get('appProperties'))
            return self.ok(route, self.meta(self.files[fid]))
        return route.fulfill(status=501, body='{}')

    @staticmethod
    def ok(route, obj):
        route.fulfill(status=200, content_type='application/json', body=json.dumps(obj))


def serve():
    """Serve a raiz do repositório em http://127.0.0.1:<porta>/ (thread em segundo plano)."""
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=str(ROOT))
    httpd = socketserver.TCPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, 'http://127.0.0.1:%d/' % httpd.server_address[1]


def wire(context, drive):
    context.route(re.compile(r'https://(www\.googleapis\.com|accounts\.google\.com|apis\.google\.com|api\.groq\.com)/.*'), drive.handle)


SESSION = "sessionStorage.setItem('forensis_hub_session', JSON.stringify({token:'tok', tokenExp: Date.now()+3600000, acctEmail:'teste@exemplo.com'}));"
