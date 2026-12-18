"""Tests of the component-encapsulated layout (<node>/model, gen, src, tests), the node hierarchy, trace rules and requirement
checks, on a scratch copy of the Brake model. Run: <python with ckdl+jinja2> -m unittest discover -s tools/tests -v"""
from __future__ import annotations

import io
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))

from icdlib import cli, codegen, compat  # noqa: E402
from icdlib.model import Model  # noqa: E402
from icdlib.validate import validate  # noqa: E402

SYS = 'Turbine/BrakeSystem'
V1, ROT = f'{SYS}/BrakeVariant1', f'{SYS}/BrakeApplyAllowedRotorSpeed'
MAIN, SUB = 'CBrakeVariant1', 'CBrakeApplyAllowedRotorSpeed'


def load(root: Path, catalogue=None) -> Model:
    m = Model.load(root)
    m.requirement_catalogue = catalogue
    validate(m)
    return m


def errors(m: Model) -> list[str]:
    return [f'{i.code} {i.message}' for i in m.issues if i.severity == 'error']


class Scratch(unittest.TestCase):
    """A throw-away copy of the model that tests may mutate."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / 'm'
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns('__pycache__', 'exports', '.git', 'analysis', 'currentRepo', 'build'))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit(self, rel: str, old: str, new: str):
        p = self.root / rel
        text = p.read_text()
        self.assertIn(old, text)
        p.write_text(text.replace(old, new, 1))

    def codes(self) -> list[str]:
        return errors(load(self.root))


class Hierarchy(Scratch):
    def test_the_namespace_is_the_node_path_and_the_files_follow_the_layout(self):
        m = load(self.root)
        self.assertEqual(errors(m), [])
        comps = {c.name: c for c in m.components()}
        self.assertEqual({c.ns for c in comps.values()}, {'Turbine::BrakeSystem::BrakeVariant1', 'Turbine::BrakeSystem::BrakeApplyAllowedRotorSpeed'})
        self.assertEqual(codegen.header_path(comps[MAIN]), self.root / V1 / 'gen' / f'{MAIN}.h')
        self.assertEqual(comps[SUB].node.src_dir, self.root / ROT / 'src')
        self.assertEqual(comps[MAIN].node.releases_dir, self.root / V1 / 'model' / 'releases')
        generated = {p.relative_to(self.root).as_posix() for p in codegen.generate(m)}
        self.assertIn(f'{SYS}/gen/Datatypes.h', generated)  # enums and groups of the function node
        self.assertIn(f'{V1}/gen/{MAIN}.cpp', generated)

    def test_the_hardware_component_extends_the_functional_contract(self):
        m = load(self.root)
        iface = m.node_at('Turbine::BrakeSystem::BrakeVariant1').interfaces['IBrakeVariant1']
        self.assertEqual(iface.props['extends'], 'IBrakeSystem')
        inherited = {(i.kind, i.name) for i in m.effective_items(iface) if i.inherited_from}
        self.assertEqual(inherited, {('signal-group', 'BrakeStatus'), ('signal-group', 'BrakePermissions')})

    def test_a_node_binds_one_component(self):
        self.edit(f'{V1}/model/Architecture.kdl', '    include "Datatypes.kdl"',
                  f'    component "COther" {{\n        implements "IBrakeVariant1"\n        cycleMs 100\n    }}\n    include "Datatypes.kdl"')
        self.assertTrue(any('ARC007' in e for e in self.codes()))

    def test_duplicate_component_name_is_rejected(self):
        self.edit(f'{V1}/model/Architecture.kdl', '    include "Datatypes.kdl"',
                  f'    component "{MAIN}" {{\n        implements "IBrakeVariant1"\n        cycleMs 100\n    }}\n    include "Datatypes.kdl"')
        self.assertTrue(any('ARC005' in e for e in self.codes()))

    def test_include_is_a_file_of_the_models_own_folder(self):
        self.edit(f'{SYS}/model/Architecture.kdl', '    include "Versioning.kdl"', '    include "../model/Versioning.kdl"')
        self.assertTrue(any('INC004' in e for e in self.codes()))
        self.edit(f'{SYS}/model/Architecture.kdl', '    include "../model/Versioning.kdl"', '    include "BrakeVariant1/model/Architecture.kdl"')
        self.assertTrue(any('INC004' in e for e in self.codes()))

    def test_child_must_exist_and_match_its_folder(self):
        self.edit(f'{SYS}/model/Architecture.kdl', '    child "BrakeVariant1"', '    child "Nowhere"')
        self.assertTrue(any('INC003' in e and 'Nowhere' in e for e in self.codes()))
        self.edit(f'{SYS}/model/Architecture.kdl', '    child "Nowhere"', '    child "BrakeVariant1"')
        self.edit(f'{V1}/model/Architecture.kdl', 'node "BrakeVariant1"', 'node "Renamed"')
        self.assertTrue(any('ARC002' in e for e in self.codes()))

    def test_orphan_file_in_model_is_reported(self):
        (self.root / V1 / 'model' / 'Stray.kdl').write_text('// not included\n')
        m = load(self.root)
        self.assertTrue(any(i.code == 'INC002' and 'Stray.kdl' in i.where for i in m.issues))

    def test_behaviour_is_not_modelled(self):
        (self.root / V1 / 'model' / 'Behavior.kdl').write_text('supervision "BrakeWorn" when="BrakeThermistorOK"\n')
        self.edit(f'{V1}/model/Architecture.kdl', '    include "Versioning.kdl"', '    include "Behavior.kdl"\n    include "Versioning.kdl"')
        self.assertTrue(any('BEH000' in e for e in self.codes()))

    def test_security_and_versioning_may_be_defined_once_per_node(self):
        (self.root / V1 / 'model' / 'Versioning2.kdl').write_text('versioning scheme="MAJOR.MINOR.PATCH" {\n}\n')
        self.edit(f'{V1}/model/Architecture.kdl', '    include "Versioning.kdl"', '    include "Versioning.kdl"\n    include "Versioning2.kdl"')
        self.assertTrue(any('DUP003' in e for e in self.codes()))

    def test_versioning_scheme_is_major_minor_patch(self):
        self.edit(f'{V1}/model/Versioning.kdl', 'scheme="MAJOR.MINOR.PATCH"', 'scheme="MAJOR.MINOR"')
        self.assertTrue(any('VER006' in e for e in self.codes()))


class Traceability(Scratch):
    def test_test_ids_are_not_stored_in_the_model(self):
        self.edit(f'{ROT}/model/Signals.kdl', 'trace requirement="TBD-BRAKEAPPLYALLOWEDROTORSPEED"', 'trace requirement="TBD-BRAKEAPPLYALLOWEDROTORSPEED" test="T.cpp:X"')
        self.assertTrue(any('TRC001' in e for e in self.codes()))

    def test_trace_carries_only_the_requirement(self):
        self.edit(f'{ROT}/model/Signals.kdl', 'trace requirement="TBD-BRAKEAPPLYALLOWEDROTORSPEED"', 'trace requirement="TBD-BRAKEAPPLYALLOWEDROTORSPEED" source="x"')
        self.assertTrue(any('TRC002' in e for e in self.codes()))

    def test_provenance_is_free_form_documentation(self):
        t = (self.root / ROT / 'model' / 'Signals.kdl').read_text()
        self.assertIn('provenance attach=', t)
        self.assertEqual(errors(load(self.root)), [])

    def test_placeholders_are_one_warning_per_node_not_one_per_element(self):
        m = load(self.root)
        warned = [i for i in m.issues if i.code == 'REQ001']
        self.assertEqual({i.where for i in warned}, {'Turbine::BrakeSystem', 'Turbine::BrakeSystem::BrakeVariant1', 'Turbine::BrakeSystem::BrakeApplyAllowedRotorSpeed'})
        self.assertFalse(errors(m))

    def test_a_requirement_catalogue_makes_unknown_ids_an_error_but_not_placeholders(self):
        self.edit(f'{ROT}/model/Signals.kdl', 'trace requirement="TBD-BRAKEAPPLYALLOWEDROTORSPEED"', 'trace requirement="REQ-X-1,REQ-X-2"')
        self.assertEqual(errors(load(self.root)), [])  # no catalogue: not checked
        e = errors(load(self.root, catalogue={'REQ-X-1'}))
        self.assertEqual(len(e), 1)
        self.assertIn('REQ002', e[0])
        self.assertIn('REQ-X-2', e[0])

    def test_catalogue_file_formats(self):
        txt, js = self.tmp / 'ids.csv', self.tmp / 'ids.json'
        txt.write_text('# id,title\nREQ-A,first\nREQ-B,second\n')
        js.write_text('["REQ-C", "REQ-D"]')
        self.assertEqual(cli.read_catalogue(txt), {'REQ-A', 'REQ-B'})
        self.assertEqual(cli.read_catalogue(js), {'REQ-C', 'REQ-D'})


class Releases(Scratch):
    def test_each_interface_is_frozen_in_the_releases_folder_of_its_node(self):
        for p in self.root.rglob('model/releases/*.contract.kdl'):
            p.unlink()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['--root', str(self.root), 'snapshot']), 0)
        found = sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob('model/releases/*.contract.kdl'))
        self.assertEqual(found, [
            f'{ROT}/model/releases/Turbine.BrakeSystem.BrakeApplyAllowedRotorSpeed.IBrakeApplyAllowedRotorSpeed@1.0.0.contract.kdl',
            f'{V1}/model/releases/Turbine.BrakeSystem.BrakeVariant1.IBrakeVariant1@1.0.0.contract.kdl',
            f'{SYS}/model/releases/Turbine.BrakeSystem.IBrakeSystem@1.0.0.contract.kdl'])

    def test_versions_are_major_minor_patch(self):
        self.assertEqual(compat.next_version('1.4.2', 'minor'), '1.5.0')
        self.assertEqual(compat.next_version('1.4.2', 'major'), '2.0.0')
        self.assertTrue(compat.bump_ok('1.4.2', '1.4.3', 'none'))
        self.assertFalse(compat.bump_ok('1.4.2', '1.4.3', 'minor'))
        self.assertTrue(compat.bump_ok('1.4.2', '1.5.0', 'minor'))

    def test_changing_one_component_does_not_touch_the_snapshot_of_the_other(self):
        p = self.root / ROT / 'model' / 'Signals.kdl'
        text = p.read_text()
        i = text.index('signal "FilteredRotorSpeed"')
        j = text.index('sampleRateHz 10', i)  # any contract change of this component's signal will do
        p.write_text(text[:j] + 'sampleRateHz 5' + text[j + len('sampleRateHz 10'):])
        m = load(self.root)
        sub = m.node_at('Turbine::BrakeSystem::BrakeApplyAllowedRotorSpeed').interfaces['IBrakeApplyAllowedRotorSpeed']
        main = m.node_at('Turbine::BrakeSystem::BrakeVariant1').interfaces['IBrakeVariant1']
        self.assertTrue(any('released' in e for e in compat.check_interface(m, sub)[1]))
        untouched = load(ROOT)
        self.assertEqual(compat.snapshot(m, main)['hash'],
                         compat.snapshot(untouched, untouched.node_at('Turbine::BrakeSystem::BrakeVariant1').interfaces['IBrakeVariant1'])['hash'])

    def test_a_change_of_the_functional_contract_reaches_every_interface_that_extends_it(self):
        p = self.root / SYS / 'model' / 'Signals.kdl'
        text = p.read_text()
        i = text.index('signal "BrakeApplyAllowed"')
        j = text.index('timestamp #false', i)
        p.write_text(text[:j] + 'timestamp #true' + text[j + len('timestamp #false'):])
        m = load(self.root)
        for ns, name in (('Turbine::BrakeSystem', 'IBrakeSystem'), ('Turbine::BrakeSystem::BrakeVariant1', 'IBrakeVariant1')):
            errs = compat.check_interface(m, m.node_at(ns).interfaces[name])[1]
            self.assertTrue(any('released' in e for e in errs), name)


if __name__ == '__main__':
    unittest.main()
