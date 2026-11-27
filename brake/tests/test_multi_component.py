"""Tests of the "several components per node" rules. Run: <python with ckdl+jinja2> -m unittest discover -s tests -v"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

from icdlib import codegen, compat  # noqa: E402
from icdlib.model import Model  # noqa: E402
from icdlib.validate import validate  # noqa: E402

NODE = 'Turbine/BrakeVariant1'
MAIN, SUB = 'CBrakeVariant1', 'CBrakeApplyAllowedRotorSpeed'


def load(root: Path) -> Model:
    m = Model.load(root)
    validate(m)
    return m


def errors(m: Model) -> list[str]:
    return [f'{i.code} {i.message}' for i in m.issues if i.severity == 'error']


class Scratch(unittest.TestCase):
    """A throw-away copy of the model that tests may mutate."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / 'm'
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns('__pycache__', 'exports', '.git', 'analysis', 'currentRepo'))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit(self, rel: str, old: str, new: str):
        p = self.root / rel
        text = p.read_text()
        self.assertIn(old, text)
        p.write_text(text.replace(old, new, 1))

    def add_behavior(self, text: str):
        (self.root / NODE / 'Behavior.kdl').write_text(text)
        self.edit(f'{NODE}/Architecture.kdl', '    include "Versioning.kdl"', '    include "Behavior.kdl"\n    include "Versioning.kdl"')


class SeveralComponents(Scratch):
    def test_both_components_live_in_one_node_and_keep_their_namespace(self):
        m = load(self.root)
        self.assertEqual(errors(m), [])
        node = m.node_at('Turbine::BrakeVariant1')
        self.assertEqual([c['name'] for c in node.components], [MAIN, SUB])
        self.assertEqual({c.ns for c in m.components()},
                         {f'Turbine::BrakeVariant1::{MAIN}', f'Turbine::BrakeVariant1::{SUB}'})

    def test_each_component_gets_its_own_interface_and_generated_files(self):
        m = load(self.root)
        self.assertEqual({c.name: m.interface_of(c).name for c in m.components()},
                         {MAIN: 'IBrakeVariant1', SUB: 'IBrakeApplyAllowedRotorSpeed'})
        generated = {p.name for p in codegen.generate(m)}
        self.assertTrue({f'{MAIN}.h', f'{MAIN}.cpp', f'{SUB}.h', f'{SUB}.cpp'} <= generated)

    def test_duplicate_component_name_is_rejected(self):
        self.edit(f'{NODE}/Architecture.kdl', f'component "{SUB}"', f'component "{MAIN}"')
        self.assertTrue(any('ARC005' in e for e in errors(load(self.root))))

    def test_two_components_may_not_implement_the_same_interface(self):
        self.edit(f'{NODE}/Architecture.kdl', 'implements "IBrakeApplyAllowedRotorSpeed"', 'implements "IBrakeVariant1"')
        self.assertTrue(any('ARC007' in e for e in errors(load(self.root))))

    def test_component_name_may_not_clash_with_a_child_node(self):
        child = self.root / NODE / MAIN
        child.mkdir(exist_ok=True)
        (child / 'Architecture.kdl').write_text(f'node "{MAIN}" kind="function" version="1.0.0" {{\n}}\n')
        self.edit(f'{NODE}/Architecture.kdl', '    include "Versioning.kdl"',
                  f'    include "Versioning.kdl"\n    include "{MAIN}/Architecture.kdl"')
        self.assertTrue(any('ARC006' in e for e in errors(load(self.root))))

    def test_supervision_belongs_to_the_component_that_provides_the_alarm(self):
        # BrakeLeakageLevel1 has no supervision in the committed model, so adding one cannot clash with Behavior.kdl of the component
        self.add_behavior('supervision "BrakeLeakageLevel1" when="BrakeThermistorOK"\n')
        m = load(self.root)
        self.assertEqual(errors(m), [])
        comps = {c.name: c for c in m.components()}
        self.assertIn('BrakeLeakageLevel1', m.supervisions_of(comps[MAIN]))
        self.assertEqual(m.supervisions_of(comps[SUB]), {})
        self.assertIn('supervision:BrakeLeakageLevel1', compat.snapshot(m, m.interface_of(comps[MAIN]))['behavior'])
        self.assertEqual(compat.snapshot(m, m.interface_of(comps[SUB]))['behavior'], {})

    def test_a_supervision_or_statemachine_defined_twice_is_rejected(self):
        self.add_behavior('supervision "BrakeWorn" when="BrakeThermistorOK"\nsupervision "BrakeWorn" when="BrakeThermistorOK"\n')
        self.assertTrue(any('DUP004' in e and 'BrakeWorn' in e for e in errors(load(self.root))))
        m_ = 'statemachine "BrakeActualState" id="BEH-X" since="1.0.0" initial="A" codegen=#false { state "A" }\n'
        self.add_behavior(m_ + m_)
        self.assertTrue(any('DUP004' in e and 'BrakeActualState' in e for e in errors(load(self.root))))

    def test_supervision_of_an_alarm_nobody_provides_is_rejected(self):
        self.add_behavior('supervision "NoSuchAlarm" when="BrakeThermistorOK"\n')
        self.assertTrue(any('REF001' in e and 'any component' in e for e in errors(load(self.root))))

    def test_changing_one_component_does_not_touch_the_snapshot_of_the_other(self):
        p = self.root / NODE / SUB / 'Signals.kdl'
        text = p.read_text()
        i = text.index('signal "FilteredRotorSpeed"')
        j = text.index('sampleRateHz 10', i)  # any contract change of this component's signal will do
        p.write_text(text[:j] + 'sampleRateHz 5' + text[j + len('sampleRateHz 10'):])
        m = load(self.root)
        ifaces = m.node_at('Turbine::BrakeVariant1').interfaces
        _, main_errors, _ = compat.check_interface(m, ifaces['IBrakeVariant1'])
        _, sub_errors, _ = compat.check_interface(m, ifaces['IBrakeApplyAllowedRotorSpeed'])
        self.assertTrue(any('released' in e for e in sub_errors))
        # the main interface is judged on its own contract only: the sub-component change must not alter its snapshot
        main_hash = compat.snapshot(m, ifaces['IBrakeVariant1'])['hash']
        untouched = load(ROOT)
        self.assertEqual(main_hash, compat.snapshot(untouched, untouched.node_at('Turbine::BrakeVariant1').interfaces['IBrakeVariant1'])['hash'])


class ComponentFolders(Scratch):
    """`folder "X"` groups the files of a component in a subfolder; the namespace is still node::component."""

    def test_files_live_in_the_component_folder_and_the_namespace_is_unchanged(self):
        m = load(self.root)
        self.assertEqual(errors(m), [])
        comps = {c.name: c for c in m.components()}
        self.assertEqual(comps[SUB].dir, m.node_at('Turbine::BrakeVariant1').dir / SUB)
        self.assertEqual(comps[SUB].ns, f'Turbine::BrakeVariant1::{SUB}')
        self.assertEqual(codegen.header_path(comps[SUB]), self.root / NODE / SUB / f'{SUB}.h')
        self.assertEqual(m.interface_of(comps[SUB]).file, f'{NODE}/{SUB}/Interface.kdl')

    def test_component_without_folder_keeps_the_node_folder(self):
        self.edit(f'{NODE}/Architecture.kdl', f'        folder "{MAIN}"  // files of this component; the namespace stays Turbine::BrakeVariant1::{MAIN}\n', '')
        for name in ('Interface', 'Signals', 'Parameters', 'Commands', 'Alarms'):
            (self.root / NODE / MAIN / f'{name}.kdl').rename(self.root / NODE / f'{name}.kdl')
            self.edit(f'{NODE}/Architecture.kdl', f'"{MAIN}/{name}.kdl"', f'"{name}.kdl"')
        m = load(self.root)
        self.assertEqual(errors(m), [])
        self.assertEqual({c.name: c.dir for c in m.components()}[MAIN], m.node_at('Turbine::BrakeVariant1').dir)

    def test_missing_folder_is_rejected(self):
        self.edit(f'{NODE}/Architecture.kdl', f'folder "{SUB}"', 'folder "Nowhere"')
        self.assertTrue(any('ARC009' in e and 'does not exist' in e for e in errors(load(self.root))))

    def test_a_folder_with_its_own_manifest_is_a_child_node_not_a_component_folder(self):
        (self.root / NODE / SUB / 'Architecture.kdl').write_text(f'node "{SUB}" kind="function" version="1.0.0" {{\n}}\n')
        self.assertTrue(any('ARC009' in e and 'child node' in e for e in errors(load(self.root))))

    def test_two_components_may_not_share_a_folder(self):
        self.edit(f'{NODE}/Architecture.kdl', f'folder "{SUB}"', f'folder "{MAIN}"')
        self.assertTrue(any('ARC010' in e for e in errors(load(self.root))))

    def test_orphan_file_in_a_component_folder_is_reported(self):
        (self.root / NODE / SUB / 'Stray.kdl').write_text('// not included\n')
        m = load(self.root)
        self.assertTrue(any(i.code == 'INC002' and 'Stray.kdl' in i.where for i in m.issues))

    def test_security_and_versioning_may_be_defined_once_per_node(self):
        (self.root / NODE / SUB / 'Versioning.kdl').write_text('versioning scheme="MAJOR.MINOR" {\n}\n')
        self.edit(f'{NODE}/Architecture.kdl', '    include "Versioning.kdl"', f'    include "Versioning.kdl"\n    include "{SUB}/Versioning.kdl"')
        self.assertTrue(any('DUP003' in e for e in errors(load(self.root))))


if __name__ == '__main__':
    unittest.main()
