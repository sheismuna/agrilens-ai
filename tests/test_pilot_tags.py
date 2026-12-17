import unittest

import yaml
from pilot.preflight import PILOT, check_attribution


class Loader(yaml.SafeLoader):
    pass


Loader.add_constructor('!Ref', Loader.construct_scalar)


class PartnerTags(unittest.TestCase):
    def setUp(self):
        self.stack = yaml.load((PILOT/'stack.yaml').read_text(), Loader=Loader)
        self.resources = self.stack['Resources']

    def test_pilot_and_optional_profile(self):
        check_attribution(self.stack)
        self.assertEqual(self.stack['Parameters']['BedrockSourceArn']['Default'], '')

    def test_each_resource_requires_correct_partner(self):
        for name, resource in self.resources.items():
            tags = resource['Properties']['Tags']
            for invalid in ([], tags + tags, [dict(tags[0], Value='pc:wrong')],
                            [dict(tags[0], Key='aws-apn-id')]):
                resource['Properties']['Tags'] = invalid
                with self.subTest(name=name), self.assertRaises(ValueError):
                    check_attribution(self.stack)
            resource['Properties']['Tags'] = tags

    def test_missing_propagation(self):
        del self.resources['Service']['Properties']['PropagateTags']
        with self.assertRaises(ValueError):
            check_attribution(self.stack)

    def test_direct_invocation_blocked(self):
        env = self.resources['Task']['Properties']['ContainerDefinitions'][0]['Environment']
        env.append(dict(Name='AGRILENS_BEDROCK_MODEL_HA', Value='direct'))
        with self.assertRaises(ValueError):
            check_attribution(self.stack)
        env.pop()
        next(e for e in env if e['Name'] == 'AGRILENS_BEDROCK_MODEL')['Value'] = 'BedrockSourceArn'
        with self.assertRaises(ValueError):
            check_attribution(self.stack)
