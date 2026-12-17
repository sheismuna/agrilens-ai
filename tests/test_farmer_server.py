import io
import json
import unittest
from unittest.mock import Mock, patch

from farmer_preview import LANGUAGES, preview
from farmer_server import application, pilot, MAX_UPLOAD_BYTES, InvalidImage
from hausa_voice import test_clip as make_clip


class FarmerTests(unittest.TestCase):
    def setUp(self):
        self.engine = Mock()
        self.app = application(self.engine, 'https://pilot.example')
        self.engine.compare.return_value = dict(results=['internal'], farmer=preview([{}, {}]))

    def call(self, path='/api/check', method='POST', **overrides):
        env = dict(HTTP_HOST='pilot.example', HTTP_ORIGIN='https://pilot.example',
                   HTTP_X_AGRILENS='farmer', PATH_INFO=path, REQUEST_METHOD=method,
                   CONTENT_LENGTH='3', CONTENT_TYPE='image/jpeg')
        env['wsgi.input'] = io.BytesIO(b'abc')
        response = Mock()
        body = b''.join(self.app({**env, **overrides}, response))
        status, headers = response.call_args.args
        self.assertEqual(dict(headers)['Cache-Control'], 'no-store')
        return int(status[:3]), body

    def test_farmer_only(self):
        status, body = self.call()
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(set(data['messages']), set(LANGUAGES))
        self.assertEqual(data['status'], 'uncertain')
        self.assertFalse(data['release_approved'])
        self.assertNotIn('results', data)
        self.assertNotIn('confidence', data)
        self.engine.compare.assert_called_once_with(b'abc', 'image/jpeg')

    def test_routes(self):
        self.assertEqual(self.call('/', 'GET')[0], 200)
        self.assertEqual(self.call('/health', 'GET', HTTP_HOST='internal')[0], 200)
        self.assertEqual(self.call('/../PLAN.md', 'GET')[0], 404)
        self.assertEqual(self.call('/api/hausa-audio')[0], 503)
        self.engine.compare.assert_not_called()

    def test_guidance_language(self):
        disease = dict(status='likely', disease_code='Corn_Common_Rust')
        results = [disease, disease]
        self.engine.compare.return_value = dict(results=results, farmer=preview(results))
        self.assertEqual(self.call(HTTP_X_AGRILENS_LANGUAGE='unsupported')[0], 400)
        status, body = self.call(HTTP_X_AGRILENS_LANGUAGE='ha')
        self.assertEqual(status, 200)
        value = json.loads(body)
        self.assertIsNone(value['guidance']['label'])
        self.assertTrue(value['guidance']['messages']['ha']['prevention'])

    def test_rejections(self):
        for key, val, status in [('HTTP_HOST','bad',403), ('HTTP_ORIGIN','null',403),
                                 ('HTTP_X_AGRILENS','',400), ('HTTP_TRANSFER_ENCODING','chunked',400),
                                 ('CONTENT_TYPE','text/plain',415), ('CONTENT_LENGTH','4',400),
                                 ('CONTENT_LENGTH',str(MAX_UPLOAD_BYTES+1),413)]:
            self.assertEqual(self.call(**{key:val})[0], status)
        self.engine.compare.assert_not_called()

    def test_errors(self):
        for exc, status in [(InvalidImage('private'),400), (Exception('private'),503)]:
            self.engine.compare.side_effect = exc
            code, body = self.call()
            self.assertEqual(code, status)
            self.assertNotIn(b'private', body)

    def test_origin(self):
        for origin in ['http://pilot.example','https://pilot.example/path','https://u@pilot.example']:
            with patch.dict('os.environ', AGRILENS_ORIGIN=origin), self.assertRaises(ValueError):
                pilot()

    def test_voice_boundary(self):
        provider = Mock()
        provider.synthesize.return_value = b'audio'
        with self.assertRaises(ValueError):
            make_clip('user text', provider)
        provider.synthesize.assert_not_called()
        self.assertEqual(make_clip(None, provider), b'audio')
        self.assertEqual(provider.synthesize.call_args.kwargs['language'], 'ha')
        provider.synthesize.return_value = b''
        with self.assertRaises(ValueError):
            make_clip(None, provider)
