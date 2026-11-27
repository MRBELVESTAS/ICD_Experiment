"""Views and exports of the model: tree, roll-up, README files, traceability table, SWIM/visualizer JSONL."""
from __future__ import annotations

import csv
import io
import json
import re
from collections import defaultdict
from pathlib import Path

from . import codegen
from .expr import TOKEN
from .model import ELEMENT_KINDS, Component, Model, Node

SHORT = {'signal': 'S', 'parameter': 'P', 'command': 'C', 'alarm': 'A', 'signal-group': 'G'}


def own_counts(node: Node) -> dict:
    return {k: len(node.elements[k]) for k in ELEMENT_KINDS}


def subtree_counts(node: Node) -> dict:
    total = {k: 0 for k in ELEMENT_KINDS}
    for n in node.walk():
        for k, v in own_counts(n).items():
            total[k] += v
    return total


def _fmt_counts(c: dict) -> str:
    return ' '.join(f'{SHORT[k]}{c[k]}' for k in ELEMENT_KINDS if c[k]) or '-'


# ------------------------------------------------------------------------ tree

def tree(model: Model, ns: str, elements: bool = False) -> str:
    root = model.node_at(ns)
    if root is None:
        return f'unknown node {ns}'
    lines = [_node_label(root)]

    def rec(node: Node, prefix: str):
        entries = [('node', c) for c in node.children] + [('component', c) for c in node.components]
        for idx, (what, obj) in enumerate(entries):
            last = idx == len(entries) - 1
            branch, nxt = ('└─ ', '    ') if last else ('├─ ', '│   ')
            if what == 'component':
                lines.append(f'{prefix}{branch}{obj["name"]}  [component] implements {obj["implements"]}')
                continue
            lines.append(f'{prefix}{branch}{_node_label(obj)}')
            if elements:
                for k in ELEMENT_KINDS:
                    for n in obj.elements[k]:
                        lines.append(f'{prefix}{nxt}    · {k} {n}')
            rec(obj, prefix + nxt)

    if elements:
        for k in ELEMENT_KINDS:
            for n in root.elements[k]:
                lines.append(f'    · {k} {n}')
    rec(root, '')
    return '\n'.join(lines)


def _node_label(node: Node) -> str:
    ifs = ', '.join(f'{i.name} {i.version}' for i in node.interfaces.values())
    own, sub = own_counts(node), subtree_counts(node)
    counts = _fmt_counts(own) if own == sub else f'{_fmt_counts(own)} | subtree {_fmt_counts(sub)}'
    return f'{node.name}  [{node.kind} {node.version}]  ({counts})' + (f'  ⟨{ifs}⟩' if ifs else '')


# ------------------------------------------------------------------ connections

def port_maps(model: Model, members: bool = False):
    """Providers/consumers by element identity. A signal-group is one port (keyed by the group); with members=True the member
    signals are listed as well (used by traceability, where members are the elements that carry requirements)."""
    providers, consumers = defaultdict(list), defaultdict(list)
    ext = defaultdict(list)
    for comp in model.components():
        iface = model.interface_of(comp)
        for it in model.effective_items(iface):
            if it.kind not in ('signal', 'signal-group'):
                continue
            if it.external:
                ext[it.name].append(comp)
                continue
            target = providers if it.direction == 'provided' else consumers
            target[it.element.fqn].append(comp)
            if members and it.kind == 'signal-group':
                for s in model.group_members(it.element):
                    target[s.fqn].append(comp)
    return providers, consumers, ext


def connections(model: Model):
    """Signal flows resolved by element identity: (provider, signal element, consumer)."""
    providers, consumers, _ = port_maps(model)
    out = []
    for fqn, cons in consumers.items():
        for c in cons:
            for p in providers.get(fqn, []):
                out.append((p, fqn, c))
    return out


def _in_scope(comp: Component, scope: Node) -> bool:
    return comp.path[:len(scope.path)] == scope.path


def rollup(model: Model, ns: str) -> str:
    scope = model.node_at(ns)
    if scope is None:
        return f'unknown node {ns}'
    out = [f'# Roll-up of {scope.ns}  ({scope.kind} {scope.version})', '']
    nodes = list(scope.walk())
    comps = [c for c in model.components() if _in_scope(c, scope)]
    out.append(f'{len(nodes)} architecture nodes, {len(comps)} components: ' + ', '.join(c.ns for c in comps))
    kinds = [k for k in ELEMENT_KINDS if k != 'signal-group' or any(n.elements['signal-group'] for n in nodes)]
    out += ['', '## Interfaces', '', '| Interface | Version | Provides | Requires | Extends |', '|---|---|---|---|---|']
    for n in nodes:
        for i in n.interfaces.values():
            items = model.effective_items(i)
            prov = ' '.join(f'{SHORT[k]}{sum(1 for x in items if x.direction == "provided" and x.kind == k)}' for k in kinds)
            req = ' '.join(f'{SHORT[k]}{sum(1 for x in items if x.direction == "required" and x.kind == k)}' for k in kinds)
            out.append(f'| {i.fqn} | {i.version} | {prov} | {req} | {i.props.get("extends", "")} |')
    out += ['', '## Elements', '', f'Totals: {_fmt_counts(subtree_counts(scope))}', '']
    for kind in kinds:
        out += [f'### {kind}s', '', '| Element | Id | Since | Type / unit | Owner node |', '|---|---|---|---|---|']
        for n in nodes:
            for el in n.elements[kind].values():
                tu = ' / '.join(str(el.attrs[a]) for a in ('type', 'unit') if a in el.attrs) or '-'
                dep = f' (deprecated {el.props["deprecated"]})' if el.deprecated else ''
                out.append(f'| {el.name}{dep} | {el.id} | {el.props["since"]} | {tu} | {n.ns} |')
        out.append('')
    providers, consumers, ext = port_maps(model)
    internal, incoming, unresolved, outgoing = [], [], [], []
    for p, fqn, c in connections(model):
        pin, cin = _in_scope(p, scope), _in_scope(c, scope)
        row = f'| {fqn.split("::")[-1]} | {p.name} | {c.name} |'
        (internal if pin and cin else incoming if cin else outgoing if pin else []).append(row)
    for fqn, cons in consumers.items():
        for c in cons:
            if _in_scope(c, scope) and not providers.get(fqn):
                unresolved.append(f'| {fqn.split("::")[-1]} | (no provider) | {c.name} |')
    for name, cons in ext.items():
        for c in cons:
            if _in_scope(c, scope):
                unresolved.append(f'| {name} | (external, outside the model) | {c.name} |')
    for title, rows in (('Internal connections', internal), ('Incoming (provider outside scope)', incoming),
                        ('Outgoing (consumer outside scope)', outgoing), ('Unresolved inputs', unresolved)):
        out += [f'## {title}', '', '| Signal | Provider | Consumer |', '|---|---|---|'] + (sorted(rows) or ['| - | - | - |']) + ['']
    return '\n'.join(out)


# ---------------------------------------------------------------------- README

def readmes(model: Model) -> dict[str, str]:
    out = {}
    for node in model.all_nodes():
        out[str((node.dir / 'README.md').relative_to(model.root))] = _readme(model, node)
    return out


def _readme(model: Model, node: Node) -> str:
    L = [f'# {node.ns}', '',
         f'> Generated by `icd gen` from the KDL files in this folder. Edit the model, not this file.', '',
         node.description, '', '| | |', '|---|---|', f'| Kind | {node.kind} |', f'| Version | {node.version} |',
         f'| C++ namespace | `{node.ns}` |', f'| Folder | `{node.dir.relative_to(model.root)}/` |']
    for c in node.components:
        where = f', folder `{c["folder"]}/`' if c.get('folder') else ''
        L.append(f'| Component | `{c["name"]}` (namespace `{node.ns}::{c["name"]}`, implements `{c.get("implements", "")}`{where}) |')
    L += ['', f'Counts (S signals, P parameters, C commands, A alarms): own {_fmt_counts(own_counts(node))}, '
          f'whole subtree {_fmt_counts(subtree_counts(node))}.', '']
    if node.children:
        L += ['## Children', '', '| Node | Kind | Version | Subtree |', '|---|---|---|---|']
        L += [f'| [{c.name}]({c.name}/README.md) | {c.kind} | {c.version} | {_fmt_counts(subtree_counts(c))} |' for c in node.children]
        L += ['', f'Aggregated view of everything below: `python tools/icd.py rollup {node.ns}`', '']
    for i in node.interfaces.values():
        L += [f'## Interface {i.name} {i.version}', '', i.description, '']
        if i.props.get('extends'):
            L += [f'Extends `{i.props["extends"]}`.', '']
        for rq in i.requires:
            L += [f'Requires `{rq["interface"]}` >= {rq["version"]}.', '']
        L += ['| Direction | Kind | Element | Origin |', '|---|---|---|---|']
        for it in model.effective_items(i):
            origin = f'inherited from {it.inherited_from.split("::")[-1]}' if it.inherited_from else (
                'external' if it.external else (it.element.node.ns.replace(node.ns + '::', '') if it.element else '?'))
            opt = ' (optional)' if it.optional else ''
            L.append(f'| {it.direction} | {it.kind} | {it.name}{opt} | {origin} |')
        L.append('')
    for kind, fname in (('signal', 'Signals.kdl'), ('signal-group', 'Groups.kdl'), ('parameter', 'Parameters.kdl'),
                        ('command', 'Commands.kdl'), ('alarm', 'Alarms.kdl')):
        if node.elements[kind]:
            L += [f'## {kind.capitalize()}s (`{fname}`)', '', '| Name | Id | Since | Description |', '|---|---|---|---|']
            L += [f'| {e.name} | {e.id} | {e.props["since"]} | {e.attrs.get("description", "")}'
                  + (f' Members: {", ".join(m.name for m in model.group_members(e))}.' if kind == 'signal-group' else '') + ' |'
                  for e in node.elements[kind].values()]
            L.append('')
    for name, sm in node.statemachines.items():
        L += [f'## Behavior {name}', '', sm['description'], '', 'States: ' + ', '.join(sm['states']), '']
    if node.components:
        L += ['## Generated code', ''] + [f'- `{c.get("folder", "") + "/" if c.get("folder") else ""}{c["name"]}.h`, '
                                          f'`{c.get("folder", "") + "/" if c.get("folder") else ""}{c["name"]}.cpp`'
                                          for c in node.components] + ['']
    return '\n'.join(L).rstrip() + '\n'


# ----------------------------------------------------------------- traceability

def _tokens(text: str) -> set:
    return set(TOKEN.findall(text or ''))


def trace_rows(model: Model) -> list[dict]:
    comps = model.components()
    providers, consumers, ext = port_maps(model, members=True)
    refs = defaultdict(set)  # element name -> behaviour artefacts that reference it
    for n in model.all_nodes():
        for sname, sm in n.statemachines.items():
            toks = set()
            for t in sm['transitions']:
                toks |= _tokens(t.get('guard', '')) | {t.get('on', '')}
            for outs in sm['states'].values():
                toks |= set(outs) | {tok for o in outs.values() for tok in _tokens(o.get('expr', ''))}
            toks |= set(sm['defaults'])
            for t in toks:
                refs[t].add(f'{sname}')
        for aname, sup in n.supervisions.items():
            refs[aname].add(f'supervision {aname}')
            for t in _tokens(sup.get('when', '')) | ({sup['hold']} if isinstance(sup.get('hold'), str) else set()):
                refs[t].add(f'supervision {aname}')
    alarm_links = defaultdict(set)
    for n in model.all_nodes():
        for al in n.elements['alarm'].values():
            for a in ('signals', 'parameters'):
                v = al.attrs.get(a) or []
                for x in (v if isinstance(v, list) else [v]):
                    alarm_links[x].add(al.name)
    gen = codegen.generate(model)
    rows = []
    for node in model.all_nodes():
        for kind in ELEMENT_KINDS:
            for el in node.elements[kind].values():
                owners = providers.get(el.fqn, []) if kind in ('signal', 'signal-group') else [
                    c for c in comps if any(i.element is el and i.direction == 'provided'
                                            for i in model.effective_items(model.interface_of(c)))]
                symbols = []
                for c in owners + (consumers.get(el.fqn, []) if kind in ('signal', 'signal-group') else []):
                    sym = {'signal': f'm_{el.name}', 'signal-group': f'm_{el.name}', 'parameter': f'm_{el.name}', 'command': el.name,
                           'alarm': f'm_alarm_{el.name}'}[kind]
                    text = gen.get(codegen.header_path(c), '')
                    ok = re.search(rf'\b{re.escape(sym)}\b', text) is not None
                    symbols.append(f'{c.name}::{sym}' + ('' if ok else ' (MISSING)'))
                ifaces = sorted({f'{i.name} {i.version}' for n2 in model.all_nodes() for i in n2.interfaces.values()
                                 if any((it.element is el or (it.kind == 'signal-group' and kind == 'signal' and it.element
                                                              and el in model.group_members(it.element)))
                                        and not it.inherited_from for it in model.effective_items(i))})
                rows.append({'requirement': el.trace.get('requirement', ''), 'hazard': el.trace.get('hazard', ''),
                             'node': node.ns, 'interface': ', '.join(ifaces), 'kind': kind, 'id': el.id, 'element': el.name,
                             'since': el.props['since'] + (f' (deprecated {el.props["deprecated"]})' if el.deprecated else ''),
                             'behavior': ', '.join(sorted(refs.get(el.name, []))),
                             'alarms': ', '.join(sorted(alarm_links.get(el.name, []))),
                             'code': ', '.join(symbols), 'test': el.trace.get('test', '')})
    return rows


def trace_table(model: Model, fmt: str = 'md') -> str:
    rows = trace_rows(model)
    cols = ['requirement', 'hazard', 'node', 'interface', 'kind', 'id', 'element', 'since', 'behavior', 'alarms', 'code', 'test']
    if fmt == 'csv':
        buf = io.StringIO()
        w = csv.DictWriter(buf, cols)
        w.writeheader()
        w.writerows(rows)
        return buf.getvalue()
    head = ['Requirement', 'Hazard', 'Architecture node', 'Interface', 'Kind', 'ICD id', 'Element', 'Since', 'Behavior', 'Alarms', 'Code symbol', 'Test']
    lines = ['| ' + ' | '.join(head) + ' |', '|' + '---|' * len(head)]
    for r in sorted(rows, key=lambda r: (r['requirement'], r['id'])):
        lines.append('| ' + ' | '.join((r[c] or '-').replace('|', '\\|') for c in cols) + ' |')
    return '\n'.join(lines)


# ------------------------------------------------------------------------ exports

def _loc_of(text: str, pattern: str) -> tuple[int, int]:
    for n, line in enumerate(text.splitlines(), 1):
        m = re.search(pattern, line)
        if m:
            return n, m.start() + 1
    return 1, 1


def _canonical(model: Model, node: Node, tname: str) -> str:
    dt = model.find_datatype(node, tname)
    if dt and dt[1].get('kind') == 'quantity':
        return model.type_cpp(node, dt[1]['base'])
    return model.type_cpp(node, tname)


def attach_jsonl(model: Model) -> str:
    """Synthetic compiler-observed records for the generated components, in the schema written by the
    attach parser, so SWIM and the interface visualizer can load the model like real code."""
    gen = codegen.generate(model)
    rt = (model.root / 'runtime' / 'dao' / 'component_base.h').read_text()
    callee_loc = {}
    for kind, sig in (('input', 'input_base'), ('output', 'output_base'), ('parameter', 'parameter_base')):
        ln, col = _loc_of(rt, rf'void attach\({sig}&')
        callee_loc[kind] = f'runtime/dao/component_base.h:{ln}:{col + 5}'
    meta = {'build_path': str(model.root), 'clang_version': f'icd-codegen {codegen.TOOL_VERSION} (synthetic attach records)',
            'hostname': 'icd', 'includes': [], 'os_family': 'posix', 'success': True, 'workspace': {}}
    rows = [json.dumps(meta)]
    for comp in model.components():
        iface = model.interface_of(comp)
        hdr, src = codegen.header_path(comp), codegen.source_path(comp)
        htext, stext = gen[hdr], gen[src]
        rel_h, rel_c = str(hdr.relative_to(model.root)), str(src.relative_to(model.root))
        hl, hc = _loc_of(htext, rf'^class {comp.name}\b')
        this_loc = f'{rel_h}:{hl}:{hc + 6}'
        caller = f'{comp.ns}::{comp.name}::{comp.name}(const halo::string &)'
        calls = []
        for it in model.effective_items(iface):
            if it.kind in ('signal', 'signal-group'):
                kind, cls, tname = ('input' if it.direction == 'required' else 'output'), None, None
            elif it.kind == 'parameter':
                kind = 'parameter'
            else:
                continue
            ctx_port = codegen._port(model, it)
            cls = {'input': 'dao::input', 'output': 'dao::output', 'parameter': 'dao::parameter'}[kind]
            base = {'input': 'dao::input_base', 'output': 'dao::output_base', 'parameter': 'dao::parameter_base'}[kind]
            owner = it.element.node if it.element else model.top
            pretty = ctx_port['cpp_type']
            canonical = pretty if it.kind == 'signal-group' else _canonical(model, owner, ctx_port['type'])
            al, ac = _loc_of(stext, rf'attach\(m_{it.name}, ')
            dl, dc = _loc_of(htext, rf'> m_{it.name}\b')
            arg = {'type': f'{cls}<{canonical}>', 'identifier': f'{comp.ns}::{comp.name}::m_{it.name}',
                   'def_loc': f'{rel_h}:{dl}:{dc + 3}'}
            if pretty != canonical:
                arg['pretty_type'] = f'{cls}<{pretty}>'
            calls.append({'caller': caller, 'callsite': f'{rel_c}:{al}:{ac}',
                          'callee': f'dao::component_base::attach({base} &, const char *)',
                          'callee_loc': callee_loc[kind], 'this_ns': comp.ns, 'this_type': comp.name,
                          'this_loc': this_loc,
                          'args': [arg, {'type': 'const char *', 'name': 'tag', 'value': ctx_port['tag']}]})
        rows.append(json.dumps({'tu': rel_c, 'calls': calls, 'hashes': [], 'includes': []}))
    return '\n'.join(rows) + '\n'


def model_json(model: Model) -> str:
    def node_dict(n: Node) -> dict:
        d = {'name': n.name, 'namespace': n.ns, 'kind': n.kind, 'version': n.version, 'description': n.description,
             'folder': str(n.dir.relative_to(model.root)), 'counts': own_counts(n), 'subtreeCounts': subtree_counts(n),
             'interfaces': {}, 'elements': {k: {} for k in ELEMENT_KINDS}, 'children': [node_dict(c) for c in n.children]}
        for i in n.interfaces.values():
            d['interfaces'][i.name] = {'version': i.version, 'id': i.props['id'], 'extends': i.props.get('extends'),
                                       'items': [{'direction': it.direction, 'kind': it.kind, 'name': it.name,
                                                  'optional': it.optional, 'external': bool(it.external),
                                                  'inheritedFrom': it.inherited_from,
                                                  'element': it.element.fqn if it.element else None}
                                                 for it in model.effective_items(i)]}
        for k in ELEMENT_KINDS:
            for e in n.elements[k].values():
                d['elements'][k][e.name] = {'id': e.id, 'since': e.props['since'], 'attributes': e.attrs, 'trace': e.trace}
        comps = [{'name': c['name'], 'namespace': f'{n.ns}::{c["name"]}', 'implements': c['implements'],
                  **({'folder': c['folder']} if c.get('folder') else {})} for c in n.components]
        if comps:
            d['components'] = comps
        if len(comps) == 1:
            d['component'] = comps[0]  # kept for readers that expect one component per node
        return d

    flows = [{'signal': fqn, 'provider': p.ns, 'consumer': c.ns} for p, fqn, c in connections(model)]
    return json.dumps({'tree': node_dict(model.top), 'connections': flows}, indent=2) + '\n'


def mermaid(model: Model) -> str:
    L = ['flowchart LR']

    def ident(s: str) -> str:
        return re.sub(r'\W', '_', s)

    def rec(n: Node, depth: int):
        pad = '  ' * depth
        L.append(f'{pad}subgraph {ident(n.ns)}["{n.name}"]')
        for c in n.components:
            L.append(f'{pad}  {ident(n.ns + "::" + c["name"])}["{c["name"]}"]')
        for c in n.children:
            rec(c, depth + 1)
        L.append(f'{pad}end')

    rec(model.top, 0)
    grouped = defaultdict(list)
    for p, fqn, c in connections(model):
        grouped[(p.ns, c.ns)].append(fqn.split('::')[-1])
    for (p, c), sigs in sorted(grouped.items()):
        L.append(f'  {ident(p)} -->|"{", ".join(sorted(sigs))}"| {ident(c)}')
    return '\n'.join(L) + '\n'


def exports(model: Model) -> dict[str, str]:
    return {'attach.jsonl': attach_jsonl(model), 'model.json': model_json(model), 'architecture.mmd': mermaid(model)}
