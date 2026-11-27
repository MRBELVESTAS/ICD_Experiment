"""Tests of signal-groups: a named structure of signals that an interface provides / requires as ONE item.
Run: <python with ckdl+jinja2> -m unittest discover -s tests -v"""
from __future__ import annotations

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
from icdlib.validate import validate  # noqa: E402


def sig(name: str, ident: str, type_: str = 'Boolean', unit: str = 'none', rate: int = 10, extra: str = '') -> str:
    return (f'signal "{name}" id="{ident}" since="1.0.0" {{\n    description "{name}"\n    internalName "Src/{name}"\n'
            f'    type "{type_}"\n    unit "{unit}"\n    quality "good" "invalid"\n    sampleRateHz {rate}\n    timeoutMs 500\n{extra}}}\n')


def write_model(root: Path, members=('Pressure', 'Applied'), signals=None, behavior=False) -> None:
    """Src provides group `Status`; Dst requires it. Tools, templates and runtime are copied from this repository."""
    for d in ('tools', 'templates', 'runtime'):
        shutil.copytree(ROOT / d, root / d, ignore=shutil.ignore_patterns('__pycache__'))
    (root / 'Turbine' / 'Src').mkdir(parents=True)
    (root / 'Turbine' / 'Dst').mkdir(parents=True)
    shutil.copy(ROOT / 'Turbine' / 'Datatypes.kdl', root / 'Turbine' / 'Datatypes.kdl')
    (root / 'Turbine' / 'Architecture.kdl').write_text(
        'node "Turbine" kind="system" version="1.0.0" {\n    include "Datatypes.kdl"\n    include "Src/Architecture.kdl"\n'
        '    include "Dst/Architecture.kdl"\n}\n')
    signals = signals or [sig('Pressure', 'SIG-S-0001', 'Pressure', 'bar'), sig('Applied', 'SIG-S-0002')]
    src = root / 'Turbine' / 'Src'
    src.joinpath('Signals.kdl').write_text('\n'.join(signals))
    src.joinpath('Groups.kdl').write_text(
        'signal-group "Status" id="GRP-S-0001" since="1.0.0" {\n    description "Source status"\n    internalName "Src/Status"\n'
        f'    signals {" ".join(chr(34) + m + chr(34) for m in members)}\n    trace requirement="REQ-1"\n}}\n')
    src.joinpath('Interface.kdl').write_text(
        'interface "ISrc" id="IF-S" since="1.0.0" version="1.0.0" {\n    description "source"\n'
        '    provided {\n        signal-group "Status"\n    }\n}\n')
    comp = '    component "CSrc" {\n        implements "ISrc"\n        cycleMs 100\n' + ('        behavior "Ctl"\n' if behavior else '') + '    }\n'
    includes = '    include "Signals.kdl"\n    include "Groups.kdl"\n    include "Interface.kdl"\n' + ('    include "Behavior.kdl"\n' if behavior else '')
    src.joinpath('Architecture.kdl').write_text(f'node "Src" kind="function" version="1.0.0" {{\n{comp}{includes}}}\n')
    if behavior:
        src.joinpath('Behavior.kdl').write_text(
            'statemachine "Ctl" id="BEH-S-0001" since="1.0.0" initial="Idle" {\n    description "drives a group member"\n'
            '    default-output "Applied" #false\n    state "Idle" { output "Applied" #false }\n    state "Active" { output "Applied" #true }\n'
            '    transition from="Idle" to="Active" on="step"\n}\n')
    dst = root / 'Turbine' / 'Dst'
    dst.joinpath('Interface.kdl').write_text(
        'interface "IDst" id="IF-D" since="1.0.0" version="1.0.0" {\n    description "receiver"\n'
        '    requires interface="Src::ISrc" version="1.0"\n    required {\n        signal-group "Src::Status"\n    }\n}\n')
    dst.joinpath('Architecture.kdl').write_text(
        'node "Dst" kind="function" version="1.0.0" {\n    component "CDst" {\n        implements "IDst"\n        cycleMs 100\n    }\n'
        '    include "Interface.kdl"\n}\n')


def load(root: Path) -> Model:
    m = Model.load(root)
    validate(m)
    return m


def errors(m: Model) -> list[str]:
    return [f'{i.code} {i.message}' for i in m.issues if i.severity == 'error']


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.root = self.tmp / 'm'
        write_model(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit(self, rel: str, old: str, new: str):
        p = self.root / rel
        text = p.read_text()
        self.assertIn(old, text)
        p.write_text(text.replace(old, new, 1))


class GroupRules(Base):
    def test_valid_group_provided_by_one_interface_and_required_by_another(self):
        m = load(self.root)
        self.assertEqual(errors(m), [])
        self.assertEqual([s.name for s in m.group_members(m.node_at('Turbine::Src').elements['signal-group']['Status'])],
                         ['Pressure', 'Applied'])

    def test_a_grouped_signal_cannot_be_provided_on_its_own(self):
        self.edit('Turbine/Src/Interface.kdl', '        signal-group "Status"', '        signal-group "Status"\n        signal "Pressure"')
        self.assertTrue(any('IFC009' in e for e in errors(load(self.root))))

    def test_a_grouped_signal_cannot_be_required_on_its_own(self):
        self.edit('Turbine/Dst/Interface.kdl', '        signal-group "Src::Status"', '        signal-group "Src::Status"\n        signal "Src::Pressure"')
        self.assertTrue(any('IFC009' in e for e in errors(load(self.root))))

    def test_required_group_must_come_from_a_required_interface(self):
        self.edit('Turbine/Dst/Interface.kdl', '    requires interface="Src::ISrc" version="1.0"\n', '')
        self.assertTrue(any('IFC005' in e for e in errors(load(self.root))))

    def test_members_must_be_signals_of_the_same_node(self):
        (self.root / 'Turbine/Dst/Groups.kdl').write_text(
            'signal-group "Bad" id="GRP-D-0001" since="1.0.0" {\n    description "x"\n    internalName "Dst/Bad"\n    signals "Src::Pressure"\n}\n')
        self.edit('Turbine/Dst/Architecture.kdl', '    include "Interface.kdl"', '    include "Interface.kdl"\n    include "Groups.kdl"')
        self.assertTrue(any('GRP002' in e for e in errors(load(self.root))))

    def test_unknown_member_is_a_reference_error(self):
        self.edit('Turbine/Src/Groups.kdl', 'signals "Pressure" "Applied"', 'signals "Pressure" "Nope"')
        self.assertTrue(any('REF001' in e and 'Nope' in e for e in errors(load(self.root))))

    def test_a_signal_belongs_to_at_most_one_group(self):
        with (self.root / 'Turbine/Src/Groups.kdl').open('a') as f:
            f.write('signal-group "Other" id="GRP-S-0002" since="1.0.0" {\n    description "x"\n    internalName "Src/Other"\n    signals "Pressure"\n}\n')
        self.edit('Turbine/Src/Interface.kdl', '        signal-group "Status"', '        signal-group "Status"\n        signal-group "Other"')
        self.assertTrue(any('GRP004' in e for e in errors(load(self.root))))

    def test_members_must_share_rate_and_timeout(self):
        self.edit('Turbine/Src/Signals.kdl', 'sampleRateHz 10\n    timeoutMs 500\n}\n', 'sampleRateHz 20\n    timeoutMs 500\n}\n')
        self.assertTrue(any('GRP006' in e for e in errors(load(self.root))))

    def test_duplicate_member_and_name_collision(self):
        self.edit('Turbine/Src/Groups.kdl', 'signals "Pressure" "Applied"', 'signals "Pressure" "Pressure"')
        self.assertTrue(any('GRP003' in e for e in errors(load(self.root))))
        self.edit('Turbine/Src/Groups.kdl', 'signal-group "Status"', 'signal-group "Pressure"')
        self.edit('Turbine/Src/Interface.kdl', 'signal-group "Status"', 'signal-group "Pressure"')
        self.edit('Turbine/Dst/Interface.kdl', 'Src::Status', 'Src::Pressure')
        self.assertTrue(any('GRP005' in e for e in errors(load(self.root))))

    def test_unknown_item_kind_is_reported_instead_of_crashing(self):
        self.edit('Turbine/Src/Interface.kdl', '        signal-group "Status"', '        signalsgroup "Status"')
        self.assertTrue(any('IFC008' in e for e in errors(load(self.root))))

    def test_only_signals_can_be_external(self):
        self.edit('Turbine/Dst/Interface.kdl', 'signal-group "Src::Status"', 'signal-group "Src::Status" external=#true type="Boolean"')
        self.assertTrue(any('IFC010' in e for e in errors(load(self.root))))

    def test_group_tag_may_not_equal_a_signal_tag(self):
        self.edit('Turbine/Src/Groups.kdl', 'internalName "Src/Status"', 'internalName "Src/Pressure"')
        self.assertTrue(any('DUP002' in e for e in errors(load(self.root))))

    def test_group_members_count_as_used(self):
        m = load(self.root)
        self.assertFalse([i for i in m.issues if i.code == 'IFC006'])


class GroupCompatibility(unittest.TestCase):
    """Classification of changes to a group, from the provider's and from the receiver's point of view."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def model(self, name: str, **kw) -> Model:
        root = self.tmp / name
        write_model(root, **kw)
        m = load(root)
        self.assertEqual(errors(m), [], name)
        return m

    def level(self, old: Model, new: Model, node: str, iface: str) -> tuple[str, set]:
        o = compat.snapshot(old, old.node_at(node).interfaces[iface])
        n = compat.snapshot(new, new.node_at(node).interfaces[iface])
        changes = compat.diff(new, o, n)
        return compat.required_level(changes), {c.code for c in changes}

    def three(self):
        return [sig('Pressure', 'SIG-S-0001', 'Pressure', 'bar'), sig('Applied', 'SIG-S-0002'), sig('Extra', 'SIG-S-0003')]

    def test_appending_a_member_is_minor_for_the_provider_and_major_for_a_receiver(self):
        old = self.model('old')
        new = self.model('new', members=('Pressure', 'Applied', 'Extra'), signals=self.three())
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc'), ('minor', {'ATTR-SIGNALS'}))
        self.assertEqual(self.level(old, new, 'Turbine::Dst', 'IDst'), ('major', {'ATTR-SIGNALS'}))

    def test_reordering_or_removing_members_is_major(self):
        old = self.model('old')
        reordered = self.model('reordered', members=('Applied', 'Pressure'))
        self.assertEqual(self.level(old, reordered, 'Turbine::Src', 'ISrc')[0], 'major')
        removed = self.model('removed', members=('Pressure',))
        self.assertEqual(self.level(old, removed, 'Turbine::Src', 'ISrc')[0], 'major')

    def test_inserting_a_member_in_the_middle_is_major(self):
        old = self.model('old')
        new = self.model('new', members=('Pressure', 'Extra', 'Applied'), signals=self.three())
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc')[0], 'major')

    def test_the_contract_of_a_member_is_part_of_the_group_contract(self):
        old = self.model('old')
        new = self.model('new', signals=[sig('Pressure', 'SIG-S-0001', 'Pressure', 'none'), sig('Applied', 'SIG-S-0002')])
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc'), ('major', {'ATTR-UNIT'}))

    def test_renaming_a_member_is_major(self):
        old = self.model('old')
        new = self.model('new', members=('Pressure', 'Pushed'),
                         signals=[sig('Pressure', 'SIG-S-0001', 'Pressure', 'bar'), sig('Pushed', 'SIG-S-0002')])
        level, codes = self.level(old, new, 'Turbine::Src', 'ISrc')
        self.assertEqual(level, 'major')
        self.assertIn('RENAMED', codes)

    def test_binding_and_description_changes_are_invisible(self):
        old = self.model('old')
        new = self.model('new')
        p = self.tmp / 'new' / 'Turbine/Src/Groups.kdl'
        p.write_text(p.read_text().replace('Source status', 'Reworded').replace('"Src/Status"', '"Src/Other"'))
        new = load(self.tmp / 'new')
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc'), ('none', set()))


@unittest.skipUnless(shutil.which('c++'), 'no C++ compiler')
class GeneratedCode(Base):
    MAIN = r'''
#include <cstdio>
#include "Turbine/Src/CSrc.h"
#include "Turbine/Dst/CDst.h"

struct Src : Turbine::Src::CSrc::CSrc {
    using CSrc::CSrc;
    void setPressure(double v) { m_Status.edit().Pressure = v; }       // member of the provided group
    bool applied() const { return m_Status.get().Applied; }
};
struct Dst : Turbine::Dst::CDst::CDst {
    using CDst::CDst;
    double pressure() const { return m_Status.get().Pressure; }     // member of the fetched group
    bool applied() const { return m_Status.get().Applied; }
    const Turbine::Src::Status& all() const { return m_Status.get(); }
};

int main() {
    dao::bus::instance().reset();
    Dst d("dst");
    Src s("src");
    s.setPressure(12.5);
    int fail = 0;
    if (d.pressure() != 0.0) { std::printf("FAIL group published before the cycle ended\n"); ++fail; }
    s.step();                                   // behaviour drives Applied; the group is published once, at the end of the cycle
    if (d.pressure() != 12.5) { std::printf("FAIL pressure %f\n", d.pressure()); ++fail; }
    if (d.all().Pressure != 12.5 || !d.all().Applied) { std::printf("FAIL struct\n"); ++fail; }
    if (!s.applied() || !d.applied()) { std::printf("FAIL behaviour member %d %d\n", s.applied(), d.applied()); ++fail; }
    if (Src::kSignalCount != 2 || Dst::kSignalCount != 2) { std::printf("FAIL meta\n"); ++fail; }
    std::printf(fail ? "FAILED\n" : "OK\n");
    return fail;
}
'''

    def test_generated_cpp_compiles_and_the_receiver_fetches_the_whole_group(self):
        shutil.rmtree(self.root)
        write_model(self.root, behavior=True)
        m = load(self.root)
        self.assertEqual(errors(m), [])
        for path, text in codegen.generate(m).items():
            path.write_text(text)
        datatypes = (self.root / 'Turbine/Src/Datatypes.h').read_text()
        self.assertIn('struct Status {', datatypes)
        dst_header = (self.root / 'Turbine/Dst/CDst.h').read_text()
        self.assertIn('dao::input<Turbine::Src::Status> m_Status;', dst_header)
        self.assertNotIn('m_Pressure', dst_header)  # members are reached through the group port, not as ports of their own
        self.assertIn('#include "Turbine/Src/Datatypes.h"', dst_header)
        (self.root / 'main.cpp').write_text(self.MAIN)
        sources = sorted(str(p) for p in (self.root / 'Turbine').rglob('C*.cpp'))
        exe = self.tmp / 'groups'
        build = subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Wpedantic', '-Werror', '-I', str(self.root / 'runtime'),
                                '-I', str(self.root), str(self.root / 'main.cpp'), *sources, '-o', str(exe)],
                               capture_output=True, text=True)
        self.assertEqual(build.returncode, 0, build.stderr)
        run = subprocess.run([str(exe)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout)

    def test_export_has_one_port_per_group_and_connects_provider_and_receiver(self):
        m = load(self.root)
        flows = export.connections(m)
        self.assertEqual([(f.rpartition('::')[2], p.name, c.name) for p, f, c in flows], [('Status', 'CSrc', 'CDst')])
        rows = [json.loads(line) for line in export.attach_jsonl(m).splitlines()[1:]]
        calls = [c for r in rows for c in r['calls']]
        self.assertEqual(sorted((c['this_type'], c['args'][0]['type'].split('<')[0], c['args'][1]['value']) for c in calls),
                         [('CDst', 'dao::input', 'Src/Status'), ('CSrc', 'dao::output', 'Src/Status')])


import json  # noqa: E402

if __name__ == '__main__':
    unittest.main()
