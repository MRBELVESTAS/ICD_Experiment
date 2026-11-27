"""Tests of the ICD tooling. Run: <python with ckdl+jinja2> -m unittest discover -s tests -v"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

from icdlib import codegen, compat, export  # noqa: E402
from icdlib.model import Model  # noqa: E402
from icdlib.validate import compatible, validate  # noqa: E402

V3 = 'Turbine/FireProtection/FireSuppression/Variant3'
IFACE = 'Turbine::FireProtection::FireSuppression::Variant3::IFireSuppressionVariant3'


def load(root: Path = ROOT) -> Model:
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
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns('__pycache__', 'exports', '.git'))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit(self, rel: str, old: str, new: str):
        p = self.root / rel
        s = p.read_text()
        self.assertIn(old, s)
        p.write_text(s.replace(old, new, 1))

    def changes(self) -> list[compat.Change]:
        m = load(self.root)
        self.assertEqual(errors(m), [])
        iface = m.node_at('Turbine::FireProtection::FireSuppression::Variant3').interfaces['IFireSuppressionVariant3']
        old = compat.load_snapshot(compat.snapshots_for(m, iface.fqn)[0][1])  # 1.0.0
        return compat.diff(m, old, compat.snapshot(m, iface))


class ModelTests(unittest.TestCase):
    def test_model_is_valid(self):
        m = load()
        self.assertEqual([str(i) for i in m.issues], [])

    def test_namespace_follows_folders(self):
        m = load()
        self.assertEqual([c.ns for c in m.components()], [
            'Turbine::FireProtection::FireDetection::Variant1::CFireDetectionVariant1',
            'Turbine::FireProtection::FireSuppression::Variant3::CFireSuppressionVariant3'])
        for n in m.all_nodes():
            self.assertEqual(n.dir, ROOT.joinpath(*n.path))

    def test_rollup_aggregates_children_and_resolves_flows(self):
        m = load()
        text = export.rollup(m, 'Turbine::FireProtection')
        self.assertIn('2 components', text)
        self.assertIn('Totals: S12 P8 C5 A4', text)
        flows = {(fqn.split('::')[-1], p.name, c.name) for p, fqn, c in export.connections(m)}
        self.assertIn(('FD_NacelleSmokeDetected', 'CFireDetectionVariant1', 'CFireSuppressionVariant3'), flows)
        self.assertIn('RawNacelleSmokeObscuration | (external, outside the model)', text)

    def test_interface_inheritance_and_facade(self):
        m = load()
        v3 = m.node_at('Turbine::FireProtection::FireSuppression::Variant3').interfaces['IFireSuppressionVariant3']
        inherited = {i.name for i in m.effective_items(v3) if i.inherited_from}
        self.assertEqual(inherited, {'FS_SuppressionState', 'FS_DischargeActive', 'SuppressionDischarged'})
        facade = m.node_at('Turbine::FireProtection').interfaces['IFireProtection']
        self.assertEqual({i.element.node.name for i in m.effective_items(facade)}, {'FireSuppression', 'Variant1'})

    def test_generated_files_are_current(self):
        m = load()
        for path, text in codegen.generate(m).items():
            self.assertEqual(path.read_text(), text, f'{path} is stale, run `icd gen`')

    def test_trace_symbols_exist_in_generated_code(self):
        rows = export.trace_rows(load())
        self.assertTrue(rows)
        self.assertFalse([r for r in rows if 'MISSING' in r['code']])
        self.assertTrue(all(r['requirement'] for r in rows))


class ValidationTests(Scratch):
    def test_missing_mandatory_attribute(self):
        self.edit(f'{V3}/Signals.kdl', '    timeoutMs 500\n    ipProtected #false\n', '    ipProtected #false\n')
        self.assertTrue(any('TPL001' in e and 'timeoutMs' in e for e in errors(load(self.root))))

    def test_unknown_reference_and_enum_value(self):
        self.edit(f'{V3}/Alarms.kdl', 'signals "FS3_AgentPressure"', 'signals "FS3_Nope"')
        self.edit(f'{V3}/Signals.kdl', 'unit "bar"', 'unit "psi"', )
        e = errors(load(self.root))
        self.assertTrue(any('REF001' in x and 'FS3_Nope' in x for x in e))
        self.assertTrue(any('TYP002' in x and 'psi' in x for x in e))

    def test_guard_must_use_known_names(self):
        self.edit(f'{V3}/Behavior.kdl', 'guard="AgentPressureLowFault"', 'guard="AgentPressureLowFaultX"')
        self.assertTrue(any('EXP001' in x for x in errors(load(self.root))))

    def test_command_without_authorization_is_rejected(self):
        self.edit(f'{V3}/Security.kdl', '    authorize command="FS3_ReleaseInhibit"   roles="ServiceTechnician"              audit=#true\n', '')
        self.assertTrue(any('SEC001' in x and 'FS3_ReleaseInhibit' in x for x in errors(load(self.root))))

    def test_duplicate_alarm_id_and_folder_mismatch(self):
        self.edit(f'{V3}/Alarms.kdl', 'vmp-global-id 5101', 'vmp-global-id 5100')
        self.assertTrue(any('DUP002' in x for x in errors(load(self.root))))
        self.edit(f'{V3}/Architecture.kdl', 'node "Variant3"', 'node "Variant4"')
        self.assertTrue(any('ARC002' in x for x in errors(load(self.root))))

    def test_required_item_must_come_from_a_required_interface(self):
        self.edit(f'{V3}/Interface.kdl', '    requires interface="FireDetection::Variant1::IFireDetectionVariant1" version="1.0"\n', '')
        self.assertTrue(any('IFC005' in x for x in errors(load(self.root))))

    def test_provider_minor_too_old_is_incompatible(self):
        self.edit(f'{V3}/Interface.kdl', 'IFireDetectionVariant1" version="1.0"', 'IFireDetectionVariant1" version="1.3"')
        self.assertTrue(any('VER010' in x for x in errors(load(self.root))))

    def test_version_rule(self):
        self.assertTrue(compatible('1.0', '1.3'))
        self.assertFalse(compatible('1.3', '1.0'))
        self.assertFalse(compatible('1.0', '2.0'))


class CompatibilityTests(Scratch):
    def levels(self) -> dict:
        return {c.code + ':' + c.subject: c.level for c in self.changes()}

    def test_current_model_is_a_minor_step(self):
        ch = self.changes()
        self.assertEqual(compat.required_level(ch), 'minor')
        self.assertEqual({c.code for c in ch}, {'ATTR-RANGE', 'ITEM-ADDED', 'DEPRECATED'})

    def test_binding_and_editorial_changes_are_invisible(self):
        before = self.levels()
        self.edit(f'{V3}/Signals.kdl', 'internalPath "Turbine/FireProtection/FireSuppression/Variant3/Cylinder/Pressure"', 'internalPath "Other/Place"')
        self.edit(f'{V3}/Signals.kdl', 'description "Extinguishing agent cylinder pressure"', 'description "Reworded"')
        self.assertEqual(self.levels(), before)

    def test_narrowing_range_is_major(self):
        self.edit(f'{V3}/Signals.kdl', 'range min=0.0 max=250.0', 'range min=0.0 max=150.0')
        self.assertEqual(self.levels()['ATTR-RANGE:FS3_AgentPressure'], 'major')

    def test_unit_timeout_and_rate_changes(self):
        self.edit(f'{V3}/Signals.kdl', 'sampleRateHz 10\n    timeoutMs 500\n    ipProtected #false', 'sampleRateHz 5\n    timeoutMs 800\n    ipProtected #false')
        lv = self.levels()
        self.assertEqual(lv['ATTR-SAMPLERATEHZ:FS3_AgentPressure'], 'major')
        self.assertEqual(lv['ATTR-TIMEOUTMS:FS3_AgentPressure'], 'major')

    def test_removed_and_mandatory_required_items(self):
        self.edit(f'{V3}/Interface.kdl', '        signal "FS3_AgentPressureLowFlag"\n', '')
        self.edit(f'{V3}/Interface.kdl', ' optional=#true', '')
        lv = self.levels()
        self.assertEqual(lv['ITEM-REMOVED:FS3_AgentPressureLowFlag'], 'major')
        self.assertEqual(lv['OPTIONAL-TO-MANDATORY:FD_TowerBaseSmokeDetected'], 'major')

    def test_enum_extension_minor_removal_major(self):
        self.edit('Turbine/FireProtection/Datatypes.kdl', '    value "Fault" 6\n', '    value "Fault" 6\n    value "Maintenance" 7\n')
        self.assertEqual(self.levels()['ENUM-EXTENDED:SuppressionState'], 'minor')
        self.edit('Turbine/FireProtection/Datatypes.kdl', '    value "Fault" 6\n', '    value "Fault" 9\n')
        self.assertEqual(self.levels()['ENUM-CHANGED:SuppressionState'], 'major')

    def test_behavior_change_is_major(self):
        self.edit(f'{V3}/Behavior.kdl', 'transition from="Armed" to="Idle" on="step"', 'transition from="Armed" to="Fault" on="step"')
        self.assertEqual(self.levels()['BEHAVIOR:SuppressionControl'], 'major')

    def test_check_demands_matching_version_step(self):
        self.edit(f'{V3}/Signals.kdl', 'range min=0.0 max=250.0', 'range min=0.0 max=150.0')
        m = load(self.root)
        iface = m.node_at('Turbine::FireProtection::FireSuppression::Variant3').interfaces['IFireSuppressionVariant3']
        # 1.1.0 is frozen, so the edit is reported as a changed release
        _, errs, _ = compat.check_interface(m, iface)
        self.assertTrue(any('released' in e for e in errs))
        # without the frozen 1.1.0 snapshot, the declared MINOR step is too small for a narrowed range
        next(p for v, p in compat.snapshots_for(m, iface.fqn) if v == '1.1.0').unlink()
        _, errs, _ = compat.check_interface(m, iface)
        self.assertTrue(any('require at least 2.0' in e for e in errs), errs)
        self.edit(f'{V3}/Interface.kdl', 'version="1.1.0" extends', 'version="2.0.0" extends')
        self.edit(f'{V3}/Versioning.kdl', 'release "1.1.0"', 'release "2.0.0"')
        m = load(self.root)
        iface = m.node_at('Turbine::FireProtection::FireSuppression::Variant3').interfaces['IFireSuppressionVariant3']
        self.assertEqual(compat.check_interface(m, iface)[1], [])

    def test_snapshot_round_trips_through_kdl(self):
        m = load()
        iface = m.node_at('Turbine::FireProtection::FireSuppression::Variant3').interfaces['IFireSuppressionVariant3']
        snap = compat.snapshot(m, iface)
        tmp = self.tmp / 's.kdl'
        tmp.write_text(compat.snapshot_text(snap))
        self.assertEqual(compat.diff(m, compat.load_snapshot(tmp), snap), [])


class ExportTests(unittest.TestCase):
    def test_attach_jsonl_has_one_call_per_port(self):
        m = load()
        rows = [json.loads(line) for line in export.attach_jsonl(m).splitlines()]
        self.assertIn('clang_version', rows[0])
        calls = {r['tu'].split('/')[-1]: r['calls'] for r in rows[1:]}
        self.assertEqual(len(calls['CFireSuppressionVariant3.cpp']), 4 + 7 + 6)
        self.assertEqual(len(calls['CFireDetectionVariant1.cpp']), 1 + 5 + 2)

    @unittest.skipUnless(Path('/home/mrbel/software-interface-management/model/.venv').exists(), 'SWIM not available')
    def test_swim_reads_the_export_and_finds_every_port(self):
        m = load()
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / 'attach.jsonl').write_text(export.attach_jsonl(m))
            swim = Path('/home/mrbel/software-interface-management/model')
            out = subprocess.run([str(swim / '.venv/bin/python'), '-m', 'swim.cli.incubator', str(tmp / 'attach.jsonl')],
                                 cwd=swim, capture_output=True, text=True, check=True).stdout
        finally:
            shutil.rmtree(tmp)
        expected = 0
        for comp in m.components():
            expected += sum(1 for i in m.effective_items(m.interface_of(comp)) if i.kind in ('signal', 'parameter'))
        found = sum(1 for line in out.splitlines() if line.strip().split(' ')[0] in ('input', 'output', 'parameter'))
        self.assertEqual(found, expected)


if __name__ == '__main__':
    unittest.main()
