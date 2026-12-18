"""Exercise the AWS validation accounts without production credentials or data."""
import argparse
from io import BytesIO
import json
import secrets
from unittest.mock import Mock

import boto3
from PIL import Image

from farmer_accounts import CognitoIdentity, History
from farmer_preview import preview
from farmer_server import application


def verify(session):
    region = session.region_name
    stack = session.client('cloudformation').describe_stacks(
        StackName='agrilens-accounts-validation')['Stacks'][0]
    config = {item['OutputKey']: item['OutputValue'] for item in stack['Outputs']}
    assert next(p['ParameterValue'] for p in stack['Parameters'] if p['ParameterKey'] == 'Environment') == 'validation'
    cognito = session.client('cognito-idp')
    pool, client = config['UserPoolId'], config['ClientId']
    identity = CognitoIdentity(config['Issuer'], client)
    store = History(session.resource('dynamodb').Table(config['HistoryTable']),
                    config['PhotoBucket'], session.client('s3'))
    users = []
    records = []
    image = BytesIO()
    Image.new('RGB', (24, 24), '#987654').save(image, 'JPEG')
    image = image.getvalue()
    engine = Mock()
    known = dict(status='likely', disease_code='Corn_Gray_Leaf_Spot')
    results = [known, known]
    engine.compare.return_value = dict(results=results, farmer=preview(results))
    origin = 'https://localhost'
    app = application(engine, origin, accounts=(identity, store,
                      dict(clientId=client, login=config['LoginOrigin'])))

    def request(method, path, token='', save=False):
        response = Mock()
        env = dict(REQUEST_METHOD=method, PATH_INFO=path, HTTP_HOST='localhost',
                   HTTP_ORIGIN=origin, HTTP_AUTHORIZATION=token, HTTP_X_AGRILENS='farmer',
                   HTTP_X_AGRILENS_SAVE='1' if save else '',
                   HTTP_X_AGRILENS_KEEP_PHOTO='1' if save else '',
                   CONTENT_TYPE='image/jpeg', CONTENT_LENGTH=str(len(image)))
        env['wsgi.input'] = BytesIO(image)
        raw = b''.join(app(env, response))
        status = int(response.call_args.args[0][:3])
        return status, raw if status == 200 and path.endswith('/photo') else json.loads(raw)

    try:
        tokens = []
        for _ in range(2):
            username = 'check-' + secrets.token_hex(10) + '@example.invalid'
            password = 'Agri1' + secrets.token_urlsafe(24)
            cognito.admin_create_user(UserPoolId=pool, Username=username, MessageAction='SUPPRESS',
                                      UserAttributes=[dict(Name='email', Value=username),
                                                      dict(Name='email_verified', Value='true')])
            users.append(username)
            cognito.admin_set_user_password(UserPoolId=pool, Username=username, Password=password, Permanent=True)
            auth = cognito.admin_initiate_auth(UserPoolId=pool, ClientId=client,
                      AuthFlow='ADMIN_USER_PASSWORD_AUTH', AuthParameters={'USERNAME': username, 'PASSWORD': password})
            tokens.append('Bearer ' + auth['AuthenticationResult']['AccessToken'])
        assert request('POST', '/api/check')[0] == 200
        assert request('POST', '/api/check', save=True)[0] == 401
        status, payload = request('POST', '/api/check', tokens[0], save=True)
        assert status == 200, (status, payload)
        record_id = payload['saved']['record_id']
        owner = identity.owner(tokens[0])
        records.append((owner, record_id))
        assert payload['disease_code'] == 'Corn_Gray_Leaf_Spot'
        path = '/api/history/' + record_id
        assert request('GET', '/api/history', tokens[0])[1]['records'][0]['record_id'] == record_id
        assert request('GET', path, tokens[0])[1]['result']['disease_code'] == payload['disease_code']
        assert request('GET', path+'/photo', tokens[0])[0] == 200
        assert request('GET', '/api/history', tokens[1])[1]['records'] == []
        assert request('GET', path, tokens[1])[0] == 404
        assert request('GET', path+'/photo', tokens[1])[0] == 404
        assert request('DELETE', path, tokens[1])[0] == 200
        assert request('GET', path, tokens[0])[0] == 200
        assert request('DELETE', path, tokens[0])[0] == 200
        assert request('GET', path, tokens[0])[0] == 404
        print(f'Validation in {region} passed with real Cognito tokens, DynamoDB and S3')
    finally:
        for owner, record_id in records:
            store.delete(owner, record_id)
        for user in users:
            cognito.admin_delete_user(UserPoolId=pool, Username=user)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile')
    args = parser.parse_args()
    session = boto3.Session(profile_name=args.profile, region_name='eu-west-1')
    if session.client('sts').get_caller_identity()['Account'] != '781133584137':
        raise RuntimeError('Unexpected AWS account')
    verify(session)
