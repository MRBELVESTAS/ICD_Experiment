"""Conformance of the Brake ICD model with the RUNTIME implementation (currentRepo/phBrakeVariant1) - the final source of truth.

Reads the C++ source, the PMX and the data-model yml directly (no g++): fast. Run:
    <python with ckdl+jinja2> -m unittest tests.test_runtime_evidence -v
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'analysis'))

import extract_runtime as rt  # noqa: E402
from icdlib import compat  # noqa: E402

SYS = ROOT / 'Turbine' / 'BrakeSystem'
V1, ROT = SYS / 'BrakeVariant1', SYS / 'BrakeApplyAllowedRotorSpeed'
MAIN, SUB, BASE = V1 / 'model', ROT / 'model', SYS / 'model'  # model/ folders of the two components and of the BrakeSystem node
TAGS, ENUMS = rt.parse_public_h()
PORTS = (rt.parse_cpp(rt.SRC / 'BrakeVariant1.cpp', rt.SRC / 'BrakeVariant1.h', 'CBrakeVariant1', TAGS)
         + rt.parse_cpp(rt.SRC / 'BrakeApplyAllowedRotorSpeed.cpp', rt.SRC / 'BrakeApplyAllowedRotorSpeed.h', 'CBrakeApplyAllowedRotorSpeed', TAGS))
PMX = rt.parse_pmx()
YML = rt.parse_yml()


def elements(path: Path, kind: str) -> dict[str, str]:
    t = path.read_text()
    return {m.group(1): m.group(0) for m in re.finditer(rf'^{kind} "([^"]+)".*?\n}}\n', t, re.S | re.M)}


def attr(block: str, key: str):
    m = re.search(rf'^    {key} (.*)$', block, re.M)
    return re.sub(r'\s+//.*$', '', m.group(1)).strip().strip('"') if m else None


def short(member: str) -> str:
    return re.sub(r'^[IOPS]x_', '', member)


class PortCompleteness(unittest.TestCase):
    """Every runtime port is part of the ICD (nothing the runtime attaches may be missing)."""

    def setUp(self):
        self.sig = {**elements(BASE / 'Signals.kdl', 'signal'), **elements(MAIN / 'Signals.kdl', 'signal'), **elements(SUB / 'Signals.kdl', 'signal')}
        self.par = {**elements(MAIN / 'Parameters.kdl', 'parameter'), **elements(SUB / 'Parameters.kdl', 'parameter')}
        self.alm = elements(MAIN / 'Alarms.kdl', 'alarm')
        self.iface = (MAIN / 'Interface.kdl').read_text() + (SUB / 'Interface.kdl').read_text()

    def test_outputs_and_gates_are_provided_signals(self):
        missing = [p['member'] for p in PORTS if p['kind'] in ('output', 'gate', 'oprstate')
                   and not {short(p['member']).replace('m_', ''), (p['tag'] or '').split('/')[-1]} & set(self.sig)]
        self.assertEqual(missing, [])

    def test_inputs_are_required_externals(self):
        names = set(re.findall(r'signal "[^"]*?(\w+)" external=#true', self.iface))
        want = {short(p['member']) for p in PORTS if p['kind'] == 'input'}
        want = {{'MainTurbineCmd': 'MainTurbineCommandOutput'}.get(n, n) for n in want}
        self.assertEqual(sorted(n for n in want if n not in names and n != 'ProdCtrlMainState'), [])

    def test_parameters_and_alarms(self):
        self.assertEqual(sorted(short(p['member']) for p in PORTS if p['kind'] == 'parameter' and short(p['member']) not in self.par), [])
        sups = {short(p['member']) for p in PORTS if p['kind'] == 'supervision'}
        self.assertEqual(sorted(sups - set(self.alm)), [])
        self.assertEqual(sorted(YML['alarms']), sorted(self.alm))  # all 26 runtime data-model alarms, no more

    def test_commands_are_documented(self):
        t = (MAIN / 'Commands.kdl').read_text()
        for p in PORTS:
            if p['kind'] == 'command':
                self.assertIn(p['tag_symbol'].split('::')[-1].replace('Cx_', ''), t, p['member'])


class ConditionalAvailability(unittest.TestCase):
    """Inputs attached only under a Px_ condition are `optional=#true`; conditional outputs / alarms carry a `feature`."""

    def test_conditional_inputs_are_optional(self):
        t = (MAIN / 'Interface.kdl').read_text()
        for p in PORTS:
            if p['kind'] == 'input' and p['comp'] == 'CBrakeVariant1':
                n = {'MainTurbineCmd': 'MainTurbineCommandOutput'}.get(short(p['member']), short(p['member']))
                m = re.search(rf'signal "[^"]*::{n}" external=#true[^\n]*', t)
                if m:
                    self.assertEqual('optional=#true' in m.group(0), bool(p['cond']), f'{n}: cond={p["cond"]}')

    def test_conditional_outputs_have_a_declared_feature(self):
        sig = {**elements(BASE / 'Signals.kdl', 'signal'), **elements(MAIN / 'Signals.kdl', 'signal')}
        variants = (BASE / 'Variants.kdl').read_text()
        for p in PORTS:
            if p['kind'] in ('output', 'gate') and p['cond'] and p['comp'] == 'CBrakeVariant1':
                head = sig[short(p['member'])].splitlines()[0]
                m = re.search(r'feature="(\w+)"', head)
                self.assertTrue(m, f'{p["member"]} is conditional ({p["cond"]}) but has no feature')
                self.assertIn(f'feature "{m.group(1)}"', variants)


class ParameterDefaults(unittest.TestCase):
    def test_defaults_match_pmx(self):
        par = {**elements(MAIN / 'Parameters.kdl', 'parameter'), **elements(SUB / 'Parameters.kdl', 'parameter')}
        checked = 0
        for name, b in par.items():
            pn = PMX['parameters'][f'{name}Px']
            if pn['const'] is None or pn['const'].startswith('='):
                continue
            if attr(b, 'type') == 'Boolean':
                continue
            v = float(pn['const']) * (3600 if 'hour' in (pn['si_unit'] or '') else 60 if '(min)' in (pn['si_unit'] or '') else 1)
            self.assertAlmostEqual(float(attr(b, 'default')), v, msg=name)
            checked += 1
        self.assertGreater(checked, 30)

    def test_units_follow_the_pmx(self):
        par = elements(MAIN / 'Parameters.kdl', 'parameter')
        self.assertEqual(attr(par['BrakeAccumulatorFlowRequest'], 'unit'), 'L/min')
        self.assertEqual(attr(par['BrakeAccumulatorPressureMaxLimit'], 'unit'), 'bar')


class AlarmDefinitions(unittest.TestCase):
    def test_alarm_fields_match_the_runtime_definitions(self):
        alm = elements(MAIN / 'Alarms.kdl', 'alarm')
        for name, y in YML['alarms'].items():
            b = alm[name]
            for icd, key in (('uuid', 'uuid'), ('paneltext', 'paneltext'), ('logtext', 'logtext'),
                             ('shutdown-type', 'shutdown-type'), ('initial-type', 'initial-type'),
                             ('ack-type-required', 'ack-type-required'), ('iec-category', 'iec-category')):
                if y.get(key) is not None:
                    self.assertEqual(attr(b, icd), str(y[key]), f'{name}.{icd}')


class Enumerators(unittest.TestCase):
    def test_enums_follow_public_h(self):
        t = (BASE / 'Datatypes.kdl').read_text()

        def vals(name):
            m = re.search(rf'enum "{name}".*?\{{(.*?)\}}', t, re.S)
            return [x for x in re.findall(r'value "(\w+)" (\d+)', m.group(1))]
        for kdl, cpp in (('BrakeState', 'EBrakeState'), ('BrakeApplyNotAllowedReason', 'EBrakeApplyNotAllowedReason'),
                         ('BrakeReleaseNotAllowedReason', 'EBrakeReleaseNotAllowedReason'), ('BrakeRequest', 'EBrakeRequest')):
            self.assertEqual([int(n) for _, n in vals(kdl)], list(range(len(ENUMS[cpp]))), kdl)
            self.assertEqual(len(vals(kdl)), len(ENUMS[cpp]), kdl)


class CompatOfExternals(unittest.TestCase):
    def test_optional_flag_of_an_external_input_is_not_a_type_change(self):
        o = {'name': 'X', 'external': True, 'type': 'Boolean', 'optional': False}
        out: list = []
        compat._item_diff(None, out, 'signal', o, {**o, 'optional': True}, 'required')
        self.assertEqual([(c.level, c.code) for c in out], [('minor', 'MANDATORY-TO-OPTIONAL')])
        out = []
        compat._item_diff(None, out, 'signal', {**o, 'optional': True}, o, 'required')
        self.assertEqual([c.level for c in out], ['major'])
        out = []
        compat._item_diff(None, out, 'signal', o, {**o, 'type': 'Real'}, 'required')
        self.assertEqual([c.code for c in out], ['EXTERNAL-CHANGED'])


if __name__ == '__main__':
    unittest.main()


class GeneratedTags(unittest.TestCase):
    """The tag a generated component attaches under must be the tag the runtime uses (attach.jsonl), or it never binds."""

    def test_parameter_tags_equal_the_runtime_tags(self):
        import json
        scope = json.loads((ROOT / 'analysis' / 'data' / 'brake_scope.json').read_text())
        for comp, key in (('CBrakeVariant1', 'Turbine::BrakeVariant1|CBrakeVariant1'),
                          ('CBrakeApplyAllowedRotorSpeed', 'Turbine::BrakeVariant1|CBrakeApplyAllowedRotorSpeed')):
            want = {r['tag'] for r in scope[key] if r['kind'] == 'Parameter' and r['tag']}
            cpp = ((V1 if comp == 'CBrakeVariant1' else ROT) / 'gen' / f'{comp}.cpp').read_text()
            got = set(re.findall(r'attach\(m_\w+, "(/[^"]+Px)"\)', cpp))
            self.assertEqual(sorted(want ^ got), [], comp)
