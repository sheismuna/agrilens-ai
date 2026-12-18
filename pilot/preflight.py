"""Offline packaging checks. Run with PyYAML from the repository root."""
from pathlib import Path
import hashlib
import json
import re
import yaml

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'pilot'


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def check_attribution(stack):
    resources = stack['Resources']
    key = 'aws-apn-id-866253419497'
    expected = 'pc:elrusap42k3opao8syw9gd5s1'
    for name, resource in resources.items():
        tags = resource['Properties'].get('Tags', [])
        values = [tag['Value'] for tag in tags if tag['Key'] == key]
        require(values == [expected], f'{name} needs exactly one AgriLens partner tag')
    service = resources['Service']['Properties']
    require(service.get('PropagateTags') == 'SERVICE', 'Fargate tasks must inherit service tags')
    profile = resources['ExplanationProfile']
    require(profile['Type'] == 'AWS::Bedrock::ApplicationInferenceProfile'
            and profile.get('Condition') == 'UseBedrock'
            and profile['Properties']['ModelSource']['CopyFrom'] == 'BedrockSourceArn',
            'Expected a conditional Bedrock application profile')
    env = resources['Task']['Properties']['ContainerDefinitions'][0]['Environment']
    targets = [item for item in env if item['Name'].startswith('AGRILENS_BEDROCK_MODEL')]
    arn = {'Fn::GetAtt': ['ExplanationProfile', 'InferenceProfileArn']}
    require(targets == [{'Name': 'AGRILENS_BEDROCK_MODEL',
                         'Value': {'Fn::If': ['UseBedrock', arn, '']}}],
            'All languages must use the tagged application profile')


def check():
    files = (PILOT/'Dockerfile.dockerignore').read_text().splitlines()
    docker = (PILOT/'Dockerfile').read_text()
    inputs = re.findall(r'^COPY (\S+) ', docker, re.M)
    require(files == ['**'] + ['!' + name for name in inputs], 'Docker context differs from COPY inputs')
    require(len(inputs) == len(set(inputs)) == 25, 'Unexpected file list')
    for name in inputs:
        path = ROOT / name
        require(path.resolve() == path and path.is_file() and
                path.resolve().is_relative_to(ROOT) and not re.search(r'[*?\[\]]', name), name)
    hashes = {}
    for name in inputs:
        with (ROOT/name).open('rb') as stream:
            hashes[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    base = 'data/pretrained-models/convnext/'
    manifest = json.loads((ROOT/base/'manifest.json').read_text())
    require(hashes[base+'model.safetensors'] == manifest['weight_sha256'], 'Backbone mismatch')
    for entry in manifest['files']:
        require(hashes[base+entry['path']] == entry['sha256'], entry['path'])
    for n in [5, 6]:
        folder = f'data/maize-round{n}-v1/'
        cfg = json.loads((ROOT/folder/'candidate/config.json').read_text())
        require(hashes[folder+'candidate/maize-head.safetensors'] == cfg['weights_sha256'], folder)
        require(hashes[folder+'cache.json'] == cfg['cache_sha256'], folder)
        cache = json.loads((ROOT/folder/'cache.json').read_text())
        require(cache['model']['weight_sha256'] == manifest['weight_sha256'], 'Backbone changed')
        for package, version in cache['model']['packages'].items():
            require(package+'=='+version in docker+(ROOT/'requirements-pretrained-eval.txt').read_text(), package)

    class Template(yaml.SafeLoader):
        pass

    refs = set()

    def ref(loader, node):
        name = loader.construct_scalar(node)
        refs.add(name)
        return name

    Template.add_constructor('!Ref', ref)
    stack = yaml.load((PILOT/'stack.yaml').read_text(), Loader=Template)
    resources = stack['Resources']
    require(refs <= set(resources) | set(stack['Parameters']) | {'AWS::Region','AWS::NoValue','AWS::StackId','AWS::AccountId'}, 'Unknown reference')
    check_attribution(stack)
    task = resources['Task']['Properties']
    service = resources['Service']['Properties']
    network = service['NetworkConfiguration']['AwsvpcConfiguration']
    require(network['AssignPublicIp']=='DISABLED' and network['SecurityGroups']==['Tasks'], 'Networking')
    require(task['TaskRoleArn']['Fn::If'] == ['UseTaskRole',{'Fn::GetAtt':['BedrockTaskRole','Arn']},'AWS::NoValue']
            and task['RequiresCompatibilities']==['FARGATE'], 'Task permissions')
    require(task['ContainerDefinitions'][0]['PortMappings'][0]['ContainerPort'] ==
            service['LoadBalancers'][0]['ContainerPort'] == 8080, 'Port mismatch')
    print('25 image inputs checked, model hashes match, template and partner tagging checks passed.')


if __name__ == '__main__':
    check()
