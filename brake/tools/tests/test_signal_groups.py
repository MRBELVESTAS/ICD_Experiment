"""Tests of signal groups: signals of one node that carry the same `group="Name"`. An interface provides / requires them as ONE port.
Run: <python with ckdl+jinja2> -m unittest discover -s tools/tests -v"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))

from icdlib import codegen, compat, export  # noqa: E402
from icdlib.model import Model  # noqa: E402
from icdlib.validate import validate  # noqa: E402

CATALOGUE = {'Pressure': ('SIG-S-0001', 'Pressure', 'bar'), 'Applied': ('SIG-S-0002', 'Boolean', 'none'),
             'Extra': ('SIG-S-0003', 'Boolean', 'none'), 'Alone': ('SIG-S-0004', 'Boolean', 'none')}


def sig(name: str, group: str | None = 'Status', unit: str | None = None, rate: int = 10, extra: str = '') -> str:
    ident, type_, default_unit = CATALOGUE[name]
    g = f' group="{group}"' if group else ''
    return (f'signal "{name}" id="{ident}" since="1.0.0"{g} {{\n    description "{name}"\n    internalName "Src/{name}"\n'
            f'    type "{type_}"\n    unit "{unit or default_unit}"\n    quality "good" "invalid"\n    sampleRateHz {rate}\n'
            f'    timeoutMs 500\n{extra}}}\n')


def write_model(root: Path, members=('Pressure', 'Applied'), signals=None, standalone=('Alone',)) -> None:
    """Node Src provides the group `Status` (and the standalone signals); node Dst requires the whole group.
    Tools, templates and runtime are copied from this repository."""
    shutil.copytree(ROOT / 'tools', root / 'tools', ignore=shutil.ignore_patterns('__pycache__', 'tests'))
    for d in ('templates', 'runtime'):
        shutil.copytree(ROOT / d, root / d, ignore=shutil.ignore_patterns('__pycache__'))
    for node in ('', 'Src', 'Dst'):
        (root / 'Turbine' / node / 'model').mkdir(parents=True)
    shutil.copy(ROOT / 'Turbine' / 'model' / 'Datatypes.kdl', root / 'Turbine' / 'model' / 'Datatypes.kdl')
    (root / 'Turbine' / 'model' / 'Architecture.kdl').write_text(
        'node "Turbine" kind="system" version="1.0.0" {\n    include "Datatypes.kdl"\n    child "Src"\n    child "Dst"\n}\n')
    src, dst = root / 'Turbine' / 'Src' / 'model', root / 'Turbine' / 'Dst' / 'model'
    signals = signals or [sig(m) for m in members] + [sig(n, None) for n in standalone]
    src.joinpath('Signals.kdl').write_text('\n'.join(signals))
    listed = ''.join(f'        signal "{n}"\n' for n in members) + ''.join(f'        signal "{n}"\n' for n in standalone)
    src.joinpath('Interface.kdl').write_text(
        f'interface "ISrc" id="IF-S" since="1.0.0" version="1.0.0" {{\n    description "source"\n    provided {{\n{listed}    }}\n}}\n')
    src.joinpath('Architecture.kdl').write_text(
        'node "Src" kind="function" version="1.0.0" {\n    component "CSrc" {\n        implements "ISrc"\n        cycleMs 100\n    }\n'
        '    include "Signals.kdl"\n    include "Interface.kdl"\n}\n')
    required = ''.join(f'        signal "Src::{n}"\n' for n in members)
    dst.joinpath('Interface.kdl').write_text(
        'interface "IDst" id="IF-D" since="1.0.0" version="1.0.0" {\n    description "receiver"\n'
        f'    requires interface="Src::ISrc" version="1.0"\n    required {{\n{required}    }}\n}}\n')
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

    def codes(self) -> list[str]:
        return errors(load(self.root))


class GroupRules(Base):
    def test_the_group_is_derived_from_the_signals_in_declaration_order(self):
        m = load(self.root)
        self.assertEqual(errors(m), [])
        g = m.node_at('Turbine::Src').elements['signal-group']['Status']
        self.assertEqual([s.name for s in m.group_members(g)], ['Pressure', 'Applied'])
        self.assertEqual(g.attrs['internalName'], 'Turbine/Src/Status')  # the port tag follows the architecture path
        self.assertIsNone(m.group_of(m.node_at('Turbine::Src').elements['signal']['Alone']))

    def test_the_interface_item_is_the_group_not_its_members(self):
        m = load(self.root)
        items = m.effective_items(m.node_at('Turbine::Src').interfaces['ISrc'])
        self.assertEqual([(i.kind, i.name) for i in items], [('signal-group', 'Status'), ('signal', 'Alone')])
        raw = m.effective_items(m.node_at('Turbine::Src').interfaces['ISrc'], collapse=False)
        self.assertEqual([i.name for i in raw], ['Pressure', 'Applied', 'Alone'])

    def test_an_interface_lists_all_members_of_a_group_or_none(self):
        self.edit('Turbine/Src/model/Interface.kdl', '        signal "Applied"\n', '')
        self.assertTrue(any('GRP010' in e and 'Applied' in e for e in self.codes()))

    def test_a_receiver_lists_all_members_of_a_group_or_none(self):
        self.edit('Turbine/Dst/model/Interface.kdl', '        signal "Src::Applied"\n', '')
        self.assertTrue(any('GRP010' in e for e in self.codes()))

    def test_a_group_is_not_listed_as_an_item(self):
        self.edit('Turbine/Src/model/Interface.kdl', '        signal "Pressure"\n', '        signal-group "Status"\n        signal "Pressure"\n')
        self.assertTrue(any('IFC011' in e for e in self.codes()))

    def test_required_members_must_come_from_a_required_interface(self):
        self.edit('Turbine/Dst/model/Interface.kdl', '    requires interface="Src::ISrc" version="1.0"\n', '')
        self.assertTrue(any('IFC005' in e for e in self.codes()))

    def test_members_must_share_rate_and_timeout(self):
        self.edit('Turbine/Src/model/Signals.kdl', 'sampleRateHz 10\n    timeoutMs 500\n}\n', 'sampleRateHz 20\n    timeoutMs 500\n}\n')
        self.assertTrue(any('GRP006' in e for e in self.codes()))

    def test_a_gate_signal_cannot_be_a_member(self):
        self.edit('Turbine/Src/model/Signals.kdl', '    internalName "Src/Pressure"\n', '    internalName "Src/Pressure"\n    gate "Gx_Pressure"\n')
        self.assertTrue(any('GRP007' in e and 'Gx_Pressure' in e for e in self.codes()))

    def test_group_name_must_be_an_identifier(self):
        self.edit('Turbine/Src/model/Signals.kdl', 'group="Status"', 'group="not valid"')
        self.assertTrue(any('GRP009' in e for e in self.codes()))

    def test_group_name_may_not_collide_with_a_signal(self):
        self.edit('Turbine/Src/model/Signals.kdl', 'signal "Applied" id="SIG-S-0002" since="1.0.0" group="Status"', 'signal "Applied" id="SIG-S-0002" since="1.0.0" group="Alone"')
        self.edit('Turbine/Src/model/Signals.kdl', 'signal "Pressure" id="SIG-S-0001" since="1.0.0" group="Status"', 'signal "Pressure" id="SIG-S-0001" since="1.0.0" group="Alone"')
        self.assertTrue(any('GRP005' in e for e in self.codes()))

    def test_group_tag_may_not_equal_a_signal_tag(self):
        self.edit('Turbine/Src/model/Signals.kdl', 'internalName "Src/Alone"', 'internalName "Turbine/Src/Status"')
        self.assertTrue(any('DUP002' in e for e in self.codes()))

    def test_a_single_member_group_is_a_warning(self):
        self.edit('Turbine/Src/model/Signals.kdl', 'signal "Alone" id="SIG-S-0004" since="1.0.0"', 'signal "Alone" id="SIG-S-0004" since="1.0.0" group="One"')
        m = load(self.root)
        self.assertEqual(errors(m), [])
        self.assertTrue(any(i.code == 'GRP011' for i in m.issues))

    def test_unknown_item_kind_is_reported_instead_of_crashing(self):
        self.edit('Turbine/Src/model/Interface.kdl', '        signal "Alone"', '        signalsgroup "Alone"')
        self.assertTrue(any('IFC008' in e for e in self.codes()))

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

    def test_appending_a_member_is_minor_for_the_provider_and_major_for_a_receiver(self):
        old = self.model('old')
        new = self.model('new', members=('Pressure', 'Applied', 'Extra'))
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc'), ('minor', {'ATTR-SIGNALS'}))
        self.assertEqual(self.level(old, new, 'Turbine::Dst', 'IDst'), ('major', {'ATTR-SIGNALS'}))

    def test_reordering_or_removing_members_is_major(self):
        old = self.model('old')
        self.assertEqual(self.level(old, self.model('reordered', members=('Applied', 'Pressure')), 'Turbine::Src', 'ISrc')[0], 'major')
        self.assertEqual(self.level(old, self.model('removed', members=('Pressure',)), 'Turbine::Src', 'ISrc')[0], 'major')

    def test_inserting_a_member_in_the_middle_is_major(self):
        old = self.model('old')
        new = self.model('new', members=('Pressure', 'Extra', 'Applied'))
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc')[0], 'major')

    def test_the_contract_of_a_member_is_part_of_the_group_contract(self):
        old = self.model('old')
        new = self.model('new', signals=[sig('Pressure', unit='none'), sig('Applied'), sig('Alone', None)])
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc'), ('major', {'ATTR-UNIT'}))

    def test_moving_a_signal_out_of_the_group_is_major(self):
        old = self.model('old')
        new = self.model('new', members=('Pressure',), standalone=('Applied', 'Alone'))
        level, codes = self.level(old, new, 'Turbine::Src', 'ISrc')
        self.assertEqual(level, 'major')

    def test_renaming_the_group_is_major(self):
        old = self.model('old')
        new = self.model('new', signals=[sig('Pressure', group='Renamed'), sig('Applied', group='Renamed'), sig('Alone', None)])
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc')[0], 'major')

    def test_binding_and_description_changes_are_invisible(self):
        old = self.model('old')
        p = self.tmp / 'old' / 'Turbine/Src/model/Signals.kdl'
        new_root = self.tmp / 'new'
        write_model(new_root)
        q = new_root / 'Turbine/Src/model/Signals.kdl'
        q.write_text(p.read_text().replace('description "Pressure"', 'description "Reworded"').replace('"Src/Applied"', '"Src/Other"'))
        new = load(new_root)
        self.assertEqual(self.level(old, new, 'Turbine::Src', 'ISrc'), ('none', set()))


@unittest.skipUnless(shutil.which('c++'), 'no C++ compiler')
class GeneratedCode(Base):
    MAIN = r"""
#include <cstdio>
#include "Turbine/Src/gen/CSrc.h"
#include "Turbine/Dst/gen/CDst.h"

struct Src : Turbine::Src::CSrc {
    using CSrc::CSrc;
    void setStatus(double p, bool a) { m_Status.edit().Pressure = p; m_Status.edit().Applied = a; }  // members of the provided group
};
struct Dst : Turbine::Dst::CDst {
    using CDst::CDst;
    double pressure() const { return m_Status.get().Pressure; }     // member of the fetched group
    const Turbine::Src::Status& all() const { return m_Status.get(); }
};

int main() {
    dao::bus::instance().reset();
    Dst d("dst");
    Src s("src");
    s.setStatus(12.5, true);
    int fail = 0;
    if (d.pressure() != 0.0) { std::printf("FAIL group published before the cycle ended\n"); ++fail; }
    s.step();                                   // the group is published once, at the end of the cycle
    if (d.pressure() != 12.5) { std::printf("FAIL pressure %f\n", d.pressure()); ++fail; }
    if (d.all().Pressure != 12.5 || !d.all().Applied) { std::printf("FAIL struct\n"); ++fail; }
    if (Src::kSignalCount != 3 || Dst::kSignalCount != 2) { std::printf("FAIL meta\n"); ++fail; }
    std::printf(fail ? "FAILED\n" : "OK\n");
    return fail;
}
"""

    def test_generated_cpp_compiles_and_the_receiver_fetches_the_whole_group(self):
        m = load(self.root)
        self.assertEqual(errors(m), [])
        for path, text in codegen.generate(m).items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        self.assertIn('struct Status {', (self.root / 'Turbine/Src/gen/Datatypes.h').read_text())
        dst_header = (self.root / 'Turbine/Dst/gen/CDst.h').read_text()
        self.assertIn('dao::input<Turbine::Src::Status> m_Status;', dst_header)
        self.assertNotIn('m_Pressure', dst_header)  # members are reached through the group port, not as ports of their own
        self.assertIn('#include "Turbine/Src/gen/Datatypes.h"', dst_header)
        (self.root / 'main.cpp').write_text(self.MAIN)
        sources = sorted(str(p) for p in (self.root / 'Turbine').rglob('gen/*.cpp'))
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
                         [('CDst', 'dao::input', 'Turbine/Src/Status'), ('CSrc', 'dao::output', 'Src/Alone'),
                          ('CSrc', 'dao::output', 'Turbine/Src/Status')])


if __name__ == '__main__':
    unittest.main()
