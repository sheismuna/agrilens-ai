"""Same-origin farmer pilot. Run locally or behind an authenticated private ALB."""
import argparse
import json
from pathlib import Path
import threading
from socketserver import ThreadingMixIn
from wsgiref.simple_server import make_server, WSGIRequestHandler, WSGIServer
import webbrowser
from image_validation import MAX_UPLOAD_BYTES, InvalidImage
from leaf_engine import Comparison
from farmer_preview import LANGUAGES
from treatment import Guidance

WEB = Path(__file__).resolve().parent/'farmer_web'
FILES = {'/':('index.html','text/html'),'/style.css':('style.css','text/css'),
         '/app.js':('app.js','text/javascript'),'/field.svg':('field.svg','image/svg+xml')}


def application(engine, origin, guidance=None):
    guidance = guidance or Guidance()
    lock = threading.BoundedSemaphore(2)

    def app(env, start):
        def reply(status, value, mime='application/json'):
            body = value if isinstance(value,bytes) else json.dumps(value).encode()
            start(status, [('Content-Type',mime+'; charset=utf-8'),('Content-Length',str(len(body))),
                           ('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),
                           ('Referrer-Policy','no-referrer'),('Permissions-Policy','camera=(self), microphone=()'),
                           ('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'")])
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
            raw=env['wsgi.input'].read(size)
            if len(raw)!=size:
                raise InvalidImage('Incomplete file')
            assessment = engine.compare(raw,mime)
            result = assessment['farmer']
            return reply('200 OK',dict(status='likely' if result['disease_code'] else 'uncertain',
                disease_code=result['disease_code'],messages=result['messages'],model=result['model'],
                guidance=guidance.for_result(assessment, language),
                speech='device_only',review_required=True,release_approved=False))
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
    return application(Comparison(),origin)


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
