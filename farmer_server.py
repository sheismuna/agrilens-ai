"""Same-origin farmer pilot. Run locally or behind an authenticated private ALB."""
import argparse
import json
from pathlib import Path
import threading
from urllib.parse import parse_qs
from socketserver import ThreadingMixIn
from wsgiref.simple_server import make_server, WSGIRequestHandler, WSGIServer
import webbrowser
from image_validation import MAX_UPLOAD_BYTES, InvalidImage, prepare_image
from leaf_engine import Comparison
from farmer_preview import LANGUAGES
from treatment import Guidance
from farmer_accounts import SignInRequired, configure

WEB = Path(__file__).resolve().parent/'farmer_web'
FILES = {'/':('index.html','text/html'),'/style.css':('style.css','text/css'),
         '/app.js':('app.js','text/javascript'),'/field.svg':('field.svg','image/svg+xml')}


def application(engine, origin, guidance=None, accounts=None):
    guidance = guidance or Guidance()
    lock = threading.BoundedSemaphore(2)
    connect = "connect-src 'self'" + (' ' + accounts[2]['login'] if accounts else '')

    def app(env, start):
        def reply(status, value, mime='application/json'):
            body = value if isinstance(value,bytes) else json.dumps(value).encode()
            start(status, [('Content-Type',mime+'; charset=utf-8'),('Content-Length',str(len(body))),
                           ('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),
                           ('Referrer-Policy','no-referrer'),('Permissions-Policy','camera=(self), microphone=()'),
                           ('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'; " + connect)])
            return [body]

        path = env.get('PATH_INFO')
        method = env.get('REQUEST_METHOD')
        if path=='/health' and method=='GET':
            return reply('200 OK',dict(ready=True))
        if env.get('HTTP_HOST')!=origin.split('://')[1] or env.get('HTTP_ORIGIN',origin)!=origin:
            return reply('403 Forbidden',dict(error='origin'))
        if method=='GET' and path in FILES:
            name,mime=FILES[path]
            return reply('200 OK',(WEB/name).read_bytes(),mime)
        if method == 'GET' and path == '/api/account-config':
            return reply('200 OK', accounts[2] if accounts else None)
        if accounts and (path == '/api/history' or path.startswith('/api/history/')):
            if method not in ('GET', 'DELETE') or env.get('HTTP_X_AGRILENS') != 'farmer':
                return reply('400 Bad Request', dict(error='request'))
            identity, history, _ = accounts
            try:
                owner = identity.owner(env.get('HTTP_AUTHORIZATION', ''))
                if path == '/api/history' and method == 'GET':
                    cursor = parse_qs(env.get('QUERY_STRING', ''), max_num_fields=1).get('before', [None])[0]
                    return reply('200 OK', history.list(owner, cursor))
                parts = path.split('/')[3:]
                if method == 'GET' and len(parts) == 2 and parts[1] == 'photo':
                    data = history.photo(owner, parts[0])
                    if data:
                        return reply('200 OK', data, 'image/jpeg')
                elif len(parts) == 1:
                    if method == 'DELETE':
                        history.delete(owner, parts[0])
                        return reply('200 OK', dict(deleted=True))
                    item = history.get(owner, parts[0])
                    if item:
                        return reply('200 OK', item)
                return reply('404 Not Found', dict(error='missing'))
            except SignInRequired:
                return reply('401 Unauthorized', dict(error='sign_in'))
            except ValueError:
                return reply('400 Bad Request', dict(error='request'))
            except Exception:
                return reply('503 Service Unavailable', dict(error='history_unavailable'))
        if method!='POST' or path not in ('/api/check','/api/hausa-audio'):
            return reply('404 Not Found',dict(error='route'))
        if env.get('HTTP_X_AGRILENS')!='farmer' or env.get('HTTP_TRANSFER_ENCODING'):
            return reply('400 Bad Request',dict(error='request'))
        if path=='/api/hausa-audio':
            # Deliberately unavailable until a vendor adapter has been reviewed.
            return reply('503 Service Unavailable',dict(error='device_voice_only'))
        language = env.get('HTTP_X_AGRILENS_LANGUAGE','en')
        if language not in LANGUAGES:
            return reply('400 Bad Request', dict(error='language'))
        mime=env.get('CONTENT_TYPE','').lower()
        if mime not in ('image/jpeg','image/png'):
            return reply('415 Unsupported Media Type',dict(error='format'))
        try:
            size=int(env.get('CONTENT_LENGTH') or 0)
        except ValueError:
            size=0
        if size<=0 or size>MAX_UPLOAD_BYTES:
            return reply('413 Content Too Large',dict(error='size'))
        if not lock.acquire(blocking=False):
            return reply('503 Service Unavailable',dict(error='busy'))
        try:
            owner = None
            if env.get('HTTP_X_AGRILENS_SAVE') == '1':
                if not accounts:
                    return reply('503 Service Unavailable', dict(error='history_unavailable'))
                owner = accounts[0].owner(env.get('HTTP_AUTHORIZATION', ''))
            raw=env['wsgi.input'].read(size)
            if len(raw)!=size:
                raise InvalidImage('Incomplete file')
            assessment = engine.compare(raw,mime)
            result = assessment['farmer']
            response = dict(status='likely' if result['disease_code'] else 'uncertain',
                disease_code=result['disease_code'],messages=result['messages'],model=result['model'],
                guidance=guidance.for_result(assessment, language),
                speech='device_only',review_required=True,release_approved=False)
            if owner:
                photo = prepare_image(raw, mime) if env.get('HTTP_X_AGRILENS_KEEP_PHOTO') == '1' else None
                response['saved'] = accounts[1].save(owner, language, response, photo)
            return reply('200 OK', response)
        except SignInRequired:
            return reply('401 Unauthorized', dict(error='sign_in'))
        except InvalidImage:
            return reply('400 Bad Request',dict(error='invalid'))
        except Exception:
            return reply('503 Service Unavailable',dict(error='unavailable'))
        finally:
            lock.release()
    return app


def pilot():
    import os
    from urllib.parse import urlsplit
    origin=os.environ['AGRILENS_ORIGIN']
    u=urlsplit(origin)
    if u.scheme!='https' or not u.hostname or origin!='https://'+u.hostname:
        raise ValueError('Set the HTTPS pilot origin without a path')
    return application(Comparison(),origin,accounts=configure(os.environ))


class LocalServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class Quiet(WSGIRequestHandler):
    timeout = 30

    def log_message(self,*args):
        pass


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--open',action='store_true')
    args=parser.parse_args()
    origin='http://127.0.0.1:8766'
    with make_server('127.0.0.1',8766,application(Comparison(),origin),
                     server_class=LocalServer,handler_class=Quiet) as server:
        print('AgriLens farmer pilot',origin,flush=True)
        if args.open:
            webbrowser.open(origin)
        server.serve_forever()
