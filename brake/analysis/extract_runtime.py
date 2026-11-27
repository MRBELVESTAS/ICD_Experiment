#!/usr/bin/env python3
"""Extract the evidence of the RUNTIME implementation of BrakeVariant1 (final source of truth).

Inputs  (all under brake/currentRepo/):
  phBrakeVariant1/Source/BrakeVariant1/{BrakeVariant1,BrakeApplyAllowedRotorSpeed}.{h,cpp}, public.h   C++ ports, conditions, enums
  phBrakeVariant1/Models/SubSys/BrakeVariant1/BrakeVariant1.pmx                                         parameter defaults / units / update conditions / variant relations
  phBrakeVariant1/Source/BrakeVariant1/Test/*.cpp, ContacT/*.sui                                        unit-test coverage and test configurations
  phBrakeVariant1/docs/**, phBrakeVariant1/BrakeVariant1.yml                                            functional description, deployment
  BrakeVariant1/*.yml                                                                                   alarm / log / signal / parameter data-model definitions
  DataModel/Catalog/**                                                                                  signal catalog (rate, latency, domain, owner system)
Output: analysis/data/runtime_evidence.json   (consumed by extend_icd.py, make_delta.py and tests/test_runtime_evidence.py)

Usage: python3 analysis/extract_runtime.py [--no-datamodel]
"""
import argparse
import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / 'currentRepo'
PH = REPO / 'phBrakeVariant1'
SRC = PH / 'Source' / 'BrakeVariant1'
OUT = Path(__file__).parent / 'data' / 'runtime_evidence.json'
REL = 'currentRepo/phBrakeVariant1/Source/BrakeVariant1/'


# ------------------------------------------------------------------ helpers
def read(p: Path) -> str:
    return p.read_text(encoding='utf-8-sig', errors='replace')


def strip_comments(t: str) -> str:
    """Remove comments but keep the line structure (line numbers stay valid)."""
    t = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), t, flags=re.S)
    return re.sub(r'//[^\n]*', '', t)


# ------------------------------------------------------------------ public.h: tags and enums
def parse_public_h():
    t = read(SRC / 'public.h')
    tags = dict(re.findall(r'const static char\* const (\w+)\s*=\s*"([^"]*)"', re.sub(r'\n\s+"', ' "', t)))
    enums = {}
    for m in re.finditer(r'enum\s+(E\w+)\s*\{(.*?)\}', t, re.S):
        names = [re.sub(r'\s*=.*', '', x.strip()) for x in re.sub(r'//[^\n]*', '', m.group(2)).split(',') if x.strip()]
        enums[m.group(1)] = names
    return tags, enums


# ------------------------------------------------------------------ header declarations (name -> declared type)
DECL = re.compile(r'^\s*(?P<cls>signals::SInputAndStatus|signals::SOutputAndStatusDerived|signals::SOutputAndStatus|'
                  r'dao::input|dao::output|dao::parameter|gate::COutput)<(?P<t>[^;]+)>\s+(?P<n>\w+);', re.M)


def parse_decls(*paths):
    out = {}
    for p in paths:
        for m in DECL.finditer(strip_comments(read(p))):
            out[m.group('n')] = dict(cls=m.group('cls'), type=m.group('t').strip())
    return out


# ------------------------------------------------------------------ conditions of the conditional attach helpers
def line_conditions(lines, first, last):
    """Condition stack per line for an if/else-structured region (clang-format style code)."""
    stack, pending, res, prev_closed = [], None, {}, None
    for i in range(first, last + 1):
        s = lines[i - 1].strip()
        res[i] = ' && '.join(c for c in stack if c) or None
        m = re.match(r'(?:\}\s*)?else\s+if\s*\((.*)\)\s*\{?$', s)
        if re.match(r'\}\s*else\s*\{', s):
            neg = stack[-1] if stack else None
            stack[-1:] = [f'!({neg})' if neg else '']
            continue
        m = re.match(r'if\s*\((.*)\)\s*(\{)?$', s)
        if m:
            cond = m.group(1).strip()
            if m.group(2):
                stack.append(cond)
            else:
                pending = cond
            continue
        if pending and s.startswith('{'):
            stack.append(pending)
            pending = None
            continue
        if s == '}':
            prev_closed = stack.pop() if stack else None
    return res


def norm_cond(c):
    if not c:
        return None
    c = re.sub(r'\bPx_(\w+)', r'\1', c)
    return re.sub(r'!\(!(\w+)\)', r'\1', c)


# ------------------------------------------------------------------ C++ source: ports
def parse_cpp(cpp: Path, hdr: Path, comp: str, tags: dict):
    text = read(cpp)
    lines = text.splitlines()
    code = strip_comments(text)
    clines = code.splitlines()
    decls = parse_decls(hdr)
    # region of the conditional attach helpers (functions Attach*)
    conds = {}
    for m in re.finditer(r'^void CBrakeVariant1::(Attach\w*)\(\)\s*\{', code, re.M):
        start = code[:m.start()].count('\n') + 1
        depth, i = 0, start
        while i <= len(clines):
            depth += clines[i - 1].count('{') - clines[i - 1].count('}')
            if depth == 0:
                break
            i += 1
        conds.update(line_conditions(clines, start + 1, i - 1))
    ports = []

    def lineno(pos):
        return code[:pos].count('\n') + 1

    def add(kind, member, tagexpr, pos, **kw):
        ln = lineno(pos)
        d = decls.get(member, {})
        t = tagexpr.split('::')[-1] if tagexpr else None
        ports.append(dict(comp=comp, kind=kind, member=member, tag_symbol=tagexpr, tag=tags.get(t), cond=norm_cond(conds.get(ln)),
                          cls=d.get('cls'), cpp_type=d.get('type'), loc=f'{REL}{cpp.name}:{ln}', **kw))

    flat = re.sub(r'\s+', ' ', code)
    offs = []  # map flat positions back to code lines
    for m in re.finditer(r'\battach\(\s*(\w+)\s*,\s*([\w:]+)\s*(?:,[^;]*?)?\)\s*;', code, re.S):
        member, tag = m.group(1), m.group(2)
        d = decls.get(member)
        if member.startswith(('Tx_', 'Hx_', 'Sx_')) or d is None:
            continue
        kind = {'dao::parameter': 'parameter', 'dao::input': 'input', 'signals::SInputAndStatus': 'input'}.get(d['cls'], 'output')
        add(kind, member, tag, m.start())
    for m in re.finditer(r'\battach\(\s*(Sx_\w+)\s*,\s*([\w:]+)', code):
        add('supervision', m.group(1), m.group(2), m.start())
    for m in re.finditer(r'(\w+)\.AttachGate\(\s*[^,]+,\s*([\w:]+)\s*,\s*([\w:]+)\s*\)', code, re.S):
        add('gate', m.group(1), m.group(3), m.start(), gate=m.group(2).split('::')[-1])
    for m in re.finditer(r'Cix_BrakeManualCtrl\.attach\(\s*(tag::\w+)\s*,\s*this\s*,\s*&CBrakeVariant1::(\w+)\)', code):
        add('command', m.group(2), m.group(1), m.start(), source=tags.get('Cix_BrakeManualCtrl') or 'tag::Cix_BrakeManualCtrl')
    for m in re.finditer(r'(m_Man\w+Command)\.Attach\((.*?)\);', code, re.S):
        body = re.sub(r'\s+', ' ', m.group(2))
        grp = re.search(r'(\w+Command)::(PGx_\w+|Cix_ExtCmd)', body)
        on = re.search(r'&CBrakeVariant1::(\w+)', body)
        add('external-command', m.group(1), (grp.group(0) if grp else None), m.start(),
            group=grp.group(1) if grp else None, on=on.group(1) if on else None)
    for m in re.finditer(r'\battach\(\s*(m_\w+ReturnState)\s*,\s*([\w:]+)\)', code):
        add('oprstate', m.group(1), m.group(2), m.start())
    if re.search(r'm_OprCmd\.Attach', code):
        add('oprcmd', 'm_OprCmd', 'tag::SubSystemName', code.index('m_OprCmd.Attach'))
    for m in re.finditer(r'attach<(\w+)>\((\w+)\)', code):
        add('subcomponent', m.group(2), m.group(1), m.start())
    return ports


# ------------------------------------------------------------------ PMX
def parse_pmx():
    r = ET.parse(PH / 'Models/SubSys/BrakeVariant1/BrakeVariant1.pmx').getroot()
    clean = lambda s: re.sub(r'\{[VP],"[0-9a-f-]+",\s*', '{', s or '')
    params = {}
    for g in r.iter('group'):
        if g.get('name') == 'TargetParameters':
            for v in g.findall('variable'):
                pv = {p.get('name'): p.text for p in (v.find('property_values') if v.find('property_values') is not None else [])}
                d = v.find('description')
                params[v.get('name')] = dict(type=v.get('type'), const=pv.get('ConstValue'), si_type=pv.get('SIType'),
                                             si_unit=pv.get('SIUnit'), update=pv.get('UpdateCondition'),
                                             writable=pv.get('Writable'), visible=pv.get('Visible'),
                                             note=(d.text.strip() if d is not None and d.text else None))
            break
    rels = []
    for rel in r.iter('relation'):
        cols = [c.get('variable_name').split('.')[-1] for c in rel.find('relation_columns')]
        rows = [[clean(x.text) for x in row] for row in rel.find('relation_values')]
        rels.append(dict(name=rel.get('name'), columns=cols, rows=rows))
    helpers = []
    for g in r.iter('group'):
        if g.get('name') == 'HelperParameters':
            helpers = [dict(name=v.get('name'), type=v.get('type')) for v in g.findall('variable')]
            break
    return dict(parameters=params, relations=rels, helper_parameters=helpers)


# ------------------------------------------------------------------ data-model yml
class _L(yaml.SafeLoader):
    pass


_L.add_multi_constructor('!', lambda l, s, n: l.construct_mapping(n) if isinstance(n, yaml.MappingNode) else l.construct_scalar(n))


def parse_yml():
    out = dict(alarms={}, signals={}, parameters={}, logs={})
    for f in sorted((REPO / 'BrakeVariant1').glob('*.yml')):
        d = yaml.load(read(f), _L)
        for name, body in d['Turbine']['BrakeVariant1'].items():
            if f.name.endswith('Sx.yml'):
                out['alarms'][name] = dict(body, file=f.name)
            elif f.name.endswith('Signals.yml'):
                out['signals'][name] = body
            elif f.name.endswith('Parameters.yml'):
                out['parameters'][name] = body
            elif f.name.endswith('Logs.yml'):
                out['logs'][name] = body
    return out


# ------------------------------------------------------------------ tests
def parse_tests():
    t = read(SRC / 'Test/BrakeVariant1Test.cpp')
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'^class (C\w+Test)\b', t, re.M)]
    cover = {}
    for i, (pos, cls) in enumerate(starts):
        body = t[pos:starts[i + 1][0] if i + 1 < len(starts) else len(t)]
        for tok in set(re.findall(r'\b((?:Sx|Ix|Ox|Px|Cx)_\w+|Lx_\w+)', body)):
            cover.setdefault(tok.split('_', 1)[1], set()).add(cls)
    cls_descr = {}
    for pos, cls in starts:
        cls_descr[cls] = len(re.findall(r'TEST_DESCR', t[pos:pos + 200000].split('\nclass ')[0]))
    rt = read(SRC / 'Test/BrakeApplyAllowedRotorSpeedTest.cpp')
    for tok in set(re.findall(r'\b((?:Ix|Ox|Px)_\w+)', rt)):
        cover.setdefault(tok.split('_', 1)[1], set()).add('CBrakeApplyAllowedRotorSpeedTest')
    suites = {}
    for f in sorted((PH / 'ContacT').glob('PC_BrakeVariant1_Comp1_*.sui')):
        for m in re.finditer(r'BrakeVariant1Test\(PC,\s*(\w+),([\w.]+)\)', read(f)):
            suites.setdefault(m.group(1), {}).setdefault(f.name, set()).add(m.group(2))
    return dict(coverage={k: sorted(v) for k, v in cover.items()}, test_cases=cls_descr,
                suites={c: {f: sorted(p) for f, p in d.items()} for c, d in suites.items()},
                files=['Test/BrakeVariant1Test.cpp', 'Test/BrakeApplyAllowedRotorSpeedTest.cpp', 'Test/BrakeVariant1UnitTest.cpp'])


# ------------------------------------------------------------------ DataModel catalog (signal attributes)
def prop(d, name):
    for p in d.get('Properties', []):
        if p.get('Name') == name:
            return p.get('Value')
    return None


def parse_datamodel(tagset):
    cat = REPO / 'DataModel' / 'Catalog' / 'MeasurementAndAction'
    hits = {}
    for dp, _, files in os.walk(cat):
        for f in files:
            if f.endswith('.json'):
                b = f[:-5].split('@')[-1]
                if b in tagset:
                    hits.setdefault(b, []).append(os.path.join(dp, f))
    out = {}
    for tag, paths in hits.items():
        entries = []
        for p in sorted(paths):
            d = json.loads(read(Path(p)))
            rel = os.path.relpath(p, cat)
            entries.append(dict(file=rel, system=rel.split(os.sep)[0], path=[x for x in Path(rel).name[:-5].split('@') if x][:-1],
                                data_type=prop(d, '[DataType]'), domain=prop(d, '[Domain]'), id=prop(d, '[ID]'),
                                rate_ms=prop(d, '[Rate]'), latency_ms=prop(d, '[Latency]'), sequence=prop(d, '[Sequence]'),
                                type=prop(d, '[Type]')))
        out[tag] = entries
    return out


# ------------------------------------------------------------------ deployment / docs
def parse_deployment():
    d = yaml.safe_load(read(PH / 'BrakeVariant1Integration.yml').replace('\t', '  '))
    return d


def parse_safety_sim():
    """Signals produced / consumed by the safety-system protocol simulator ('signal protocol signals owned by BrakeVariant1')."""
    t = strip_comments(read(SRC / 'BrakeVariant1SafetySystemSim.h'))
    outs = re.findall(r'(?:sim::CDigitalSensorSim|dao::output<[^>]+>)\s+Ox_(\w+);', t)
    ins = re.findall(r'dao::input<[^>]+>\s+Ix_(\w+);', t)
    return dict(outputs=outs, inputs=ins)


def parse_docs():
    docs = {}
    for f in sorted((PH / 'docs' / 'functions').glob('*.md')):
        docs[f.stem] = dict(title=read(f).splitlines()[0].lstrip('# ').strip(), tokens=sorted(set(re.findall(r'\b((?:Sx|Ix|Ox|Px|Sw)_\w+)', read(f)))))
    return docs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-datamodel', action='store_true')
    args = ap.parse_args()
    tags, enums = parse_public_h()
    main_ports = parse_cpp(SRC / 'BrakeVariant1.cpp', SRC / 'BrakeVariant1.h', 'CBrakeVariant1', tags)
    sub_ports = parse_cpp(SRC / 'BrakeApplyAllowedRotorSpeed.cpp', SRC / 'BrakeApplyAllowedRotorSpeed.h', 'CBrakeApplyAllowedRotorSpeed', tags)
    ports = main_ports + sub_ports
    io_names = {re.sub(r'^(?:Ix|Ox)_', '', p['member']) for p in ports if p['kind'] in ('input', 'output')}
    io_names |= {'WindSpeedExpMean100s', 'BrakeFeedbackApplied', 'BrakeFeedbackReleased', 'BrakeState', 'ProductionControllerMainState'}
    ev = dict(
        source=dict(public_tags=tags, enums=enums),
        ports=ports,
        pmx=parse_pmx(),
        datamodel_yml=parse_yml(),
        tests=parse_tests(),
        deployment=parse_deployment(),
        docs=parse_docs(),
        safety_sim=parse_safety_sim(),
        datamodel_catalog={} if args.no_datamodel else parse_datamodel(io_names),
    )
    OUT.write_text(json.dumps(ev, indent=1, default=list))
    c = {}
    for p in ports:
        c[(p['comp'], p['kind'])] = c.get((p['comp'], p['kind']), 0) + 1
    for k, v in sorted(c.items()):
        print(k, v)
    print('conditional ports:', sum(1 for p in ports if p['cond']))
    print('pmx parameters:', len(ev['pmx']['parameters']), 'alarms yml:', len(ev['datamodel_yml']['alarms']),
          'catalog tags:', len(ev['datamodel_catalog']))


if __name__ == '__main__':
    main()
