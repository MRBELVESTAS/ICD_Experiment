#!/usr/bin/env python3
"""Extract the Brake slice of attach.jsonl.

Reads the clang attach dump (one JSON object per translation unit), classifies every
`attach()` call that belongs to a Brake-related component, resolves same-tag peers across
the whole system and writes two small JSON files into analysis/data/:

  brake_scope.json  per-component port/parameter/alarm/command inventory (deduplicated)
  peers.json        for every core Brake input/output: who provides / consumes the same tag

Usage:  python3 extract_attach.py /path/to/attach.jsonl
Only the Python standard library is needed.
"""
import json
import re
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path

OUT = Path(__file__).parent / 'data'

# Components that make up the production Brake model (ICD scope).
CORE = [
    'Turbine::Brake|CBrake',
    'Turbine::BrakeVariant1|CBrakeVariant1',
    'Turbine::BrakeVariant1|CBrakeApplyAllowedRotorSpeed',
]
# Stubs / deployment wrappers that live in the Brake namespaces (not part of the contract).
STUBS = [
    'Turbine::Brake|CBrakeGateInputStub',
    'Turbine::Brake|CBrakeGateInputStub2',
    'Turbine::Brake|CBrakePressureOKStub',
    'Turbine::BrakeVariant1|CBrakeVariant1Deployment',
]

DIM = {  # halo::si dimension (L, M, T) -> alias
    (0, 0, 1): 'halo::si::time', (-1, 1, -2): 'halo::si::pressure', (1, 0, -1): 'halo::si::speed',
    (0, 0, -1): 'halo::si::angular_velocity', (3, 0, -1): 'halo::si::volume_flow_rate',
    (0, 0, 0): 'halo::si::plane_angle', (1, 0, -2): 'halo::si::acceleration', (3, 0, 0): 'halo::si::volume',
}


def norm_type(t: str) -> str:
    m = re.search(r'static_dimension<(-?\d+), (-?\d+), (-?\d+)', t)
    if 'static_quantity' in t and m and 'halo::si::' not in t.split('<')[0].replace('halo::si::static_quantity', ''):
        return DIM.get(tuple(int(x) for x in m.groups()), t)
    return t


def value_type(t: str) -> str:
    t = re.sub(r'^(dao::(input|output|parameter)|signals::S(Input|Output)AndStatus(Derived)?|gate::COutput)<', '', t)
    return norm_type(t[:-1] if t.endswith('>') else t)


def classify(c: dict):
    a = c['args']
    if not a:
        return None
    t0 = a[0].get('pretty_type') or a[0].get('type', '')
    raw0 = a[0].get('type', '')
    name = tagid = None
    for x in a[1:]:
        if x.get('name') in ('name', 'ObjectID', 'stateName') and 'value' in x:
            name, tagid = x['value'], x.get('identifier')
            break
    if name is None:
        for x in a[1:]:
            if 'value' in x and x.get('type', '').startswith(('const char', 'halo::string')):
                name, tagid = x['value'], x.get('identifier')
                break
    base = dict(tag=name, tagid=tagid, member=a[0].get('identifier'), loc=c['callsite'], callee=c['callee'])
    if t0.startswith('dao::input<') or t0 == 'dao::input_base' or 'SInputAndStatus' in t0 or t0.startswith('status::CInput'):
        return dict(base, kind='Input', type=value_type(t0))
    if len(a) > 1 and 'persistent_output' in a[1].get('type', ''):
        return dict(base, kind='PersistentOutput', type=a[1].get('pretty_type', ''), tag=a[2].get('value') if len(a) > 2 else name)
    if t0.startswith(('dao::output<', 'gate::COutput')) or t0 == 'dao::output_base' or 'SOutputAndStatus' in t0 \
            or t0.startswith('status::COutput'):
        return dict(base, kind='Output', type=value_type(t0), gate=t0.startswith('gate::'),
                    derived='Derived' in t0)
    if t0.startswith('dao::parameter<') or t0 == 'dao::parameter_base':
        return dict(base, kind='Parameter', type=value_type(t0))
    if 'command::cmds' in ''.join(x.get('type', '') for x in a):
        return dict(base, kind='Command', type=a[-1].get('type', ''))
    if 'CSupervisionObject' in raw0:
        return dict(base, kind='Supervision', type='')
    if raw0.startswith('dao::state'):
        return dict(base, kind='State', type=raw0)
    if 'countdown_timer' in raw0 or 'stopwatch_timer' in raw0 or raw0 == 'dao::timer':
        return dict(base, kind='Timer', type=raw0)
    if 'COprState' in raw0 or 'COprActivity' in raw0 or 'COprCmd' in raw0:
        return dict(base, kind='OprState', type=raw0)
    if 'app::component<' in raw0:
        m = re.search(r'app::component<([^>]*)>', raw0)
        return dict(base, kind='SubComponent', type=m.group(1) if m else raw0, tag=None)
    if 'Sim' in raw0 and 'Sensor' in raw0:
        return dict(base, kind='SimSensor', type=raw0)
    return dict(base, kind='Other', type=raw0)


def is_brake(ns: str, comp: str) -> bool:
    return 'brake' in (ns + comp).lower()


def dedup(rows):
    seen = OrderedDict()
    for r in rows:
        k = (r['kind'], r['tag'] or r['member'], r['member'] if r['kind'] in ('State', 'Timer', 'Command') else '')
        seen.setdefault(k, r)
    return list(seen.values())


def role(comp: str) -> str:
    ns, _, name = comp.rpartition('::')
    if comp.startswith('Sim::') or 'Sim' in name:
        return 'sim'
    if 'Stub' in name:
        return 'stub'
    if 'TestFunction' in comp or comp.startswith('TestController'):
        return 'test'
    return 'prod'


def main(path: str):
    per = defaultdict(list)
    glob = defaultdict(lambda: defaultdict(set))  # tag -> kind -> components (whole system)
    with open(path) as f:
        for line in f:
            d = json.loads(line)
            for c in d.get('calls', []):
                if 'this_ns' not in c:
                    continue
                r = classify(c)
                if r is None:
                    continue
                key = f"{c['this_ns']}|{c['this_type']}"
                r['tu'] = d['tu']
                if r['kind'] in ('Input', 'Output', 'PersistentOutput', 'Parameter') and r['tag']:
                    glob[r['tag'].strip('/')][r['kind']].add(f"{c['this_ns']}::{c['this_type']}")
                if is_brake(c['this_ns'], c['this_type']) or key in CORE + STUBS:
                    per[key].append(r)

    scope = {k: dedup(v) for k, v in sorted(per.items())}
    (OUT / 'brake_scope.json').write_text(json.dumps(scope, indent=1))

    peers = []
    for key in CORE + STUBS:
        ns, comp = key.split('|')
        me = f'{ns}::{comp}'
        seen = set()
        for r in scope.get(key, []):
            if r['kind'] not in ('Input', 'Output') or not r['tag']:
                continue
            t = r['tag'].strip('/')
            if (r['kind'], t) in seen:
                continue
            seen.add((r['kind'], t))
            g = glob[t]
            other = g['Output'] | g['PersistentOutput'] if r['kind'] == 'Input' else g['Input']
            same = g['Input'] if r['kind'] == 'Input' else g['Output'] | g['PersistentOutput']
            opp = sorted(other - {me})
            sm = sorted(same - {me})
            peers.append(dict(comp=me, dir=r['kind'], tag=t, type=r['type'],
                              opposite={k: [c for c in opp if role(c) == k] for k in ('prod', 'sim', 'stub', 'test')},
                              same_direction={k: [c for c in sm if role(c) == k] for k in ('prod', 'sim', 'stub', 'test')}))
    (OUT / 'peers.json').write_text(json.dumps(peers, indent=1))
    print(f'{len(scope)} Brake-related components, {len(peers)} core/stub port peers written to {OUT}')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '/home/mrbel/software-interface-management/model/attach.jsonl')
