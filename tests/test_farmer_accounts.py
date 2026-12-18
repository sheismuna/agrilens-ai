from datetime import datetime, timedelta, timezone
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from cryptography.hazmat.primitives.asymmetric import rsa
import jwt
from PIL import Image

from farmer_accounts import CognitoIdentity, History, SignInRequired
from farmer_preview import preview
from farmer_server import application


OWNER = '0db8c134-2d14-4f0d-a694-431a971e88ba'
OTHER = '1db8c134-2d14-4f0d-a694-431a971e88ba'
ISSUER = 'https://cognito-idp.eu-west-1.amazonaws.com/eu-west-1_example'
ORIGIN = 'https://app.agrilensai.com'


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def setUp(self):
        self.identity = CognitoIdentity(ISSUER, 'client')
        self.identity.keys = Mock()
        self.identity.keys.get_signing_key_from_jwt.return_value = SimpleNamespace(key=self.key.public_key())
        self.table, self.objects = Mock(), Mock()
        self.records = {}
        self.table.put_item.side_effect = lambda Item, **_: self.records.update(
            {(Item['owner'], Item['record_id']): Item})
        self.table.get_item.side_effect = lambda Key, **_: {
            'Item': self.records.get((Key['owner'], Key['record_id']))}
        self.table.query.side_effect = lambda **kw: {'Items': [
            record for (owner, _), record in self.records.items()
            if owner == kw['ExpressionAttributeValues'][':owner']]}
        engine = Mock()
        engine.compare.return_value = dict(results=[], farmer=preview([{}, {}]))
        self.app = application(engine, ORIGIN, accounts=(
            self.identity, History(self.table, 'bucket', self.objects),
            {'clientId': 'client', 'login': 'https://example.auth.eu-west-1.amazoncognito.com'}))
        stream = io.BytesIO()
        Image.new('RGB', (5, 5)).save(stream, format='JPEG')
        self.image = stream.getvalue()

    def token(self, owner=OWNER, **overrides):
        now = datetime.now(timezone.utc)
        claims = dict(iss=ISSUER, sub=owner, iat=now, exp=now + timedelta(minutes=1),
                      client_id='client', token_use='access')
        return 'Bearer ' + jwt.encode({**claims, **overrides}, self.key, algorithm='RS256')

    def call(self, path='/api/check', method='POST', **overrides):
        env = dict(HTTP_HOST='app.agrilensai.com', HTTP_ORIGIN=ORIGIN, HTTP_X_AGRILENS='farmer',
                   PATH_INFO=path, REQUEST_METHOD=method, CONTENT_TYPE='image/jpeg',
                   CONTENT_LENGTH=str(len(self.image)))
        env['wsgi.input'] = io.BytesIO(self.image)
        response = Mock()
        data = b''.join(self.app({**env, **overrides}, response))
        return int(response.call_args.args[0][:3]), json.loads(data)

    def test_guest_can_check_but_cannot_save_or_list(self):
        self.assertEqual(self.call()[0], 200)
        self.assertEqual(self.call(HTTP_X_AGRILENS_SAVE='1')[0], 401)
        self.assertEqual(self.call('/api/history', 'GET')[0], 401)
        self.table.put_item.assert_not_called()
        self.objects.put_object.assert_not_called()

    def test_expired_wrong_client_and_id_token_rejected(self):
        for claims in ({'exp': 10}, {'client_id': 'different'}, {'token_use': 'id'},
                       {'iss': 'https://invalid.example'}):
            with self.subTest(claims=claims), self.assertRaises(SignInRequired):
                self.identity.owner(self.token(**claims))

    def test_save_and_reopen_is_owner_only(self):
        auth = self.token()
        status, result = self.call(HTTP_AUTHORIZATION=auth, HTTP_X_AGRILENS_SAVE='1',
                                   HTTP_X_AGRILENS_KEEP_PHOTO='1')
        self.assertEqual(status, 200)
        self.objects.put_object.assert_called_once()
        record_id = result.pop('saved')['record_id']
        path = '/api/history/' + record_id
        own = self.call(path, 'GET', HTTP_AUTHORIZATION=auth)
        self.assertEqual(own[0], 200)
        self.assertEqual(own[1]['result'], result)
        self.assertTrue(own[1]['photo'])
        self.assertEqual(self.call(path, 'GET', HTTP_AUTHORIZATION=self.token(OTHER))[0], 404)
        self.assertEqual(self.call(path+'/photo', 'GET', HTTP_AUTHORIZATION=self.token(OTHER))[0], 404)
        self.assertEqual(self.call('/api/history', 'GET', HTTP_AUTHORIZATION=self.token(OTHER))[1]['records'], [])
        self.objects.get_object.assert_not_called()

    def test_photo_opt_in_and_delete_owner_key(self):
        auth = self.token()
        status, result = self.call(HTTP_AUTHORIZATION=auth, HTTP_X_AGRILENS_SAVE='1')
        self.assertEqual(status, 200)
        self.objects.put_object.assert_not_called()
        record_id = result['saved']['record_id']
        path = '/api/history/' + record_id
        self.assertEqual(self.call(path, 'DELETE', HTTP_AUTHORIZATION=self.token(OTHER))[0], 200)
        self.table.delete_item.assert_called_once_with(Key={'owner': OTHER, 'record_id': record_id})
        self.assertEqual(self.call(path, 'GET', HTTP_AUTHORIZATION=auth)[0], 200)
