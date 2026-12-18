"""Cognito identity and private diagnosis history for the farmer app."""
from datetime import datetime, timedelta, timezone
import json
import re
from uuid import uuid4

import jwt

from image_validation import MAX_UPLOAD_BYTES


class SignInRequired(Exception):
    pass


RECORD_ID = re.compile(r'[0-9]{20}#[0-9a-f]{32}')
SUBJECT = re.compile(r'[0-9a-f-]{36}')


class CognitoIdentity:
    def __init__(self, issuer, client_id):
        self.issuer = issuer
        self.client_id = client_id
        self.keys = jwt.PyJWKClient(issuer + '/.well-known/jwks.json', timeout=4)

    def owner(self, authorization):
        if not authorization.startswith('Bearer ') or len(authorization) > 8192:
            raise SignInRequired
        token = authorization[7:]
        try:
            key = self.keys.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=['RS256'], issuer=self.issuer,
                                options={'require': ['exp', 'iss', 'sub', 'iat'], 'verify_aud': False})
            if (claims.get('client_id') != self.client_id or claims.get('token_use') != 'access'
                    or not SUBJECT.fullmatch(claims['sub'])):
                raise SignInRequired
            return claims['sub']
        except jwt.PyJWKClientConnectionError:
            raise
        except jwt.PyJWTError as exc:
            raise SignInRequired from exc


class History:
    def __init__(self, table, bucket, objects):
        self.table, self.bucket, self.objects = table, bucket, objects

    @staticmethod
    def _key(owner, record_id):
        if not RECORD_ID.fullmatch(record_id):
            raise ValueError('Invalid record ID')
        return {'owner': owner, 'record_id': record_id}

    @staticmethod
    def _photo_key(key):
        return 'diagnoses/' + key['owner'] + '/' + key['record_id'] + '.jpg'

    @staticmethod
    def _summary(item):
        return {name: item[name] for name in ('record_id', 'created', 'language', 'title')}

    def save(self, owner, language, result, image=None):
        now = datetime.now(timezone.utc)
        record_id = now.strftime('%Y%m%d%H%M%S%f') + '#' + uuid4().hex
        key = self._key(owner, record_id)
        item = dict(key, created=now.isoformat(), language=language,
                    title=result['messages'][language]['title'],
                    result_json=json.dumps(result, ensure_ascii=False, separators=(',', ':')))
        if image:
            # Do not expose this path or preserve original image metadata.
            self.objects.put_object(Bucket=self.bucket, Key=self._photo_key(key), Body=image,
                                    ContentType='image/jpeg', ServerSideEncryption='AES256')
            item['photo_expires'] = (now + timedelta(days=30)).isoformat()
        self.table.put_item(Item=item, ConditionExpression='attribute_not_exists(record_id)')
        return self._summary(item)

    def list(self, owner, cursor=None):
        args = dict(KeyConditionExpression='#owner = :owner', ScanIndexForward=False, Limit=25,
                    ConsistentRead=True,
                    ExpressionAttributeNames={'#owner': 'owner', '#id': 'record_id',
                                              '#created': 'created', '#lang': 'language',
                                              '#title': 'title'},
                    ExpressionAttributeValues={':owner': owner},
                    ProjectionExpression='#id, #created, #lang, #title')
        if cursor:
            args['ExclusiveStartKey'] = self._key(owner, cursor)
        page = self.table.query(**args)
        return {'records': [self._summary(item) for item in page['Items']],
                'next': page.get('LastEvaluatedKey', {}).get('record_id')}

    def get(self, owner, record_id):
        item = self.table.get_item(Key=self._key(owner, record_id), ConsistentRead=True).get('Item')
        if item is None:
            return None
        expires = item.get('photo_expires', '')
        return dict(self._summary(item), result=json.loads(item['result_json']),
                    photo=expires > datetime.now(timezone.utc).isoformat())

    def photo(self, owner, record_id):
        item = self.get(owner, record_id)
        if not item or not item['photo']:
            return None
        from botocore.exceptions import ClientError
        try:
            body = self.objects.get_object(Bucket=self.bucket,
                                           Key=self._photo_key(self._key(owner, record_id)))['Body']
        except ClientError as exc:
            if exc.response['Error']['Code'] == 'NoSuchKey':
                return None
            raise
        with body:
            photo = body.read(MAX_UPLOAD_BYTES + 1)
        if len(photo) > MAX_UPLOAD_BYTES:
            raise ValueError('Stored image too large')
        return photo

    def delete(self, owner, record_id):
        key = self._key(owner, record_id)
        self.objects.delete_object(Bucket=self.bucket, Key=self._photo_key(key))
        self.table.delete_item(Key=key)


def configure(env):
    if not env.get('AGRILENS_COGNITO_ISSUER'):
        return None
    import boto3
    issuer = env['AGRILENS_COGNITO_ISSUER']
    host = env['AGRILENS_LOGIN_ORIGIN']
    if not re.fullmatch(r'https://cognito-idp\.[a-z0-9-]+\.amazonaws\.com/[A-Za-z0-9_-]+', issuer):
        raise ValueError('Invalid account issuer')
    if not re.fullmatch(r'https://[a-z0-9-]+\.auth\.[a-z0-9-]+\.amazoncognito\.com', host):
        raise ValueError('Invalid managed sign-in host')
    client = env['AGRILENS_COGNITO_CLIENT']
    history = History(boto3.resource('dynamodb').Table(env['AGRILENS_HISTORY_TABLE']),
                      env['AGRILENS_PHOTO_BUCKET'], boto3.client('s3'))
    return CognitoIdentity(issuer, client), history, {'clientId': client, 'login': host}
