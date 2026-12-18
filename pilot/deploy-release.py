"""Update only the approved image input in the live CloudFormation stack."""
import json
import os
import re
import time
from urllib.request import urlopen

import boto3


def deploy():
    image = os.environ['RELEASE_IMAGE']
    repo = os.environ['ECR_URI']
    if not re.fullmatch(re.escape(repo) + r'@sha256:[0-9a-f]{64}', image):
        raise ValueError('Expected a digest from the AgriLens registry')

    cf = boto3.client('cloudformation', region_name='eu-west-1')
    deadline = time.monotonic() + 600
    while True:
        stack = cf.describe_stacks(StackName='agrilens-pilot-runtime')['Stacks'][0]
        if stack['StackStatus'] not in {'UPDATE_IN_PROGRESS','UPDATE_COMPLETE_CLEANUP_IN_PROGRESS'}:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError('Existing CloudFormation update did not finish')
        time.sleep(10)
    if stack['StackStatus'] not in {'UPDATE_COMPLETE', 'CREATE_COMPLETE', 'UPDATE_ROLLBACK_COMPLETE'}:
        raise RuntimeError(f"Runtime stack is {stack['StackStatus']}")
    old = {p['ParameterKey']: p['ParameterValue'] for p in stack['Parameters']}
    print(f"Previous image {old['ImageUri']}")
    if old['ImageUri'] != image:
        parameters = [{'ParameterKey': k, 'UsePreviousValue': True}
                      for k in old if k != 'ImageUri']
        parameters.append({'ParameterKey': 'ImageUri', 'ParameterValue': image})
        run = os.environ['GITHUB_RUN_ID']
        attempt = os.environ['GITHUB_RUN_ATTEMPT']
        change = cf.create_change_set(
            StackName=stack['StackId'], ChangeSetName=f'github-main-{run}-{attempt}',
            ChangeSetType='UPDATE', UsePreviousTemplate=True, Parameters=parameters,
            Capabilities=['CAPABILITY_IAM'],
        )['Id']
        cf.get_waiter('change_set_create_complete').wait(ChangeSetName=change)
        result = cf.describe_change_set(ChangeSetName=change)
        changes = result['Changes']
        actions = {(r['ResourceChange']['LogicalResourceId'], r['ResourceChange']['Action'],
                    r['ResourceChange'].get('Replacement')) for r in changes}
        if result.get('NextToken') or actions != {('Task', 'Modify', 'True'), ('Service', 'Modify', 'False')}:
            raise RuntimeError(f'Unexpected CloudFormation changes {actions}')
        cf.execute_change_set(ChangeSetName=change)
        cf.get_waiter('stack_update_complete').wait(StackName=stack['StackId'])
        updated = cf.describe_stacks(StackName=stack['StackId'])['Stacks'][0]
        released = next(p['ParameterValue'] for p in updated['Parameters']
                        if p['ParameterKey'] == 'ImageUri')
        if released != image:
            raise RuntimeError('Runtime stack does not reference the published digest')

    origin = 'https://app.agrilensai.com'
    with urlopen(origin + '/health', timeout=15) as response:
        if not json.load(response).get('ready'):
            raise RuntimeError('Public health check failed')
    with urlopen(origin + '/', timeout=15) as response:
        if b'AgriLens' not in response.read():
            raise RuntimeError('Public app did not return the AgriLens page')
    if old.get('AccountsStack'):
        with urlopen(origin + '/api/account-config', timeout=15) as response:
            config = json.load(response)
        if not config or not config.get('clientId') or not config.get('login'):
            raise RuntimeError('Public account configuration is missing')
    print(f'Public smoke checks passed for {image}')


if __name__ == '__main__':
    deploy()
