"""Model validation: templates, references, uniqueness, versions, behaviour, security, versioning."""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from .expr import ExprError, Scope, base_type
from .model import ELEMENT_KINDS, META_PROPS, Element, Item, Model, Node, member_names

VERSION = re.compile(r'^\d+\.\d+(\.\d+)?$')
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
PERIOD = re.compile(r'^\d+ (second|minute|hour|day)s?$')
PLACEHOLDER = 'TBD-'  # requirement id used until the requirement source (Visure or StaM SysML v2) is connected


def vtuple(v: str) -> tuple:
    """MAJOR.MINOR.PATCH as a tuple; a missing PATCH is 0 (`requires version="1.0"` names a minimum MINOR)."""
    parts = [int(x) for x in v.split('.')[:3]]
    return tuple(parts + [0] * (3 - len(parts)))


def compatible(built_for: str, provider: str) -> bool:
    """A consumer built against X.Y.* works with any provider X.Z.* where Z >= Y (PATCH never matters)."""
    b, p = vtuple(built_for), vtuple(provider)
    return b[0] == p[0] and p[1] >= b[1]


class Validator:
    def __init__(self, model: Model):
        self.m = model
        self.placeholders: dict[str, int] = defaultdict(int)  # node -> elements whose requirement is still a placeholder

    def err(self, code, where, msg):
        self.m.issue('error', code, where, msg)

    def warn(self, code, where, msg):
        self.m.issue('warning', code, where, msg)

    def run(self) -> list:
        for node in self.m.all_nodes():
            self.node_checks(node)
            for kind in ELEMENT_KINDS:
                if kind == 'signal-group':
                    continue  # derived from the `group` property of the signals, checked in groups()
                for el in node.elements[kind].values():
                    self.element(el)
            for iface in node.interfaces.values():
                self.interface(iface)
            for sm_name, sm in node.statemachines.items():
                if not any(c.get('behavior') == sm_name for c in node.components):
                    self.statemachine(node, sm_name, sm, None)
            self.node_components(node)
            self.groups(node)
            self.security(node)
            self.variants(node)
            self.versioning(node)
        for comp in self.m.components():
            self.component(comp)
        self.uniqueness()
        self.unused()
        for ns, n in sorted(self.placeholders.items()):
            self.warn('REQ001', ns, f'{n} element(s) still have a placeholder requirement ({PLACEHOLDER}*); replace them with ids from the '
                      'requirement source once it is defined')
        return self.m.issues

    # ------------------------------------------------------------------ nodes
    def node_checks(self, node: Node):
        where = self.m.rel(node.model_dir / 'Architecture.kdl')
        if not VERSION.match(node.version):
            self.err('VER001', where, f'node version "{node.version}" is not MAJOR.MINOR[.PATCH]')
        if not node.kind:
            self.err('ARC004', where, 'node has no kind')
        if len(node.components) > 1:
            self.err('ARC007', where, f'node has {len(node.components)} components; a node binds one component '
                     '(model each executable component as its own child node with its own model/ gen/ src/ tests/)')
        if node.versioning and node.versioning.get('scheme') not in (None, 'MAJOR.MINOR.PATCH'):
            self.err('VER006', where, f'versioning scheme "{node.versioning["scheme"]}" must be "MAJOR.MINOR.PATCH"')

    # --------------------------------------------------------------- elements
    def element(self, el: Element):
        m, where = self.m, f'{el.file} {el.kind} {el.name}'
        spec = m.templates[el.kind]
        for p in el.props:
            if p not in META_PROPS:
                self.err('TPL002', where, f'unknown property `{p}`')
        for a, s in {**m.meta_spec, **spec}.items():
            if s.get('required') and a not in el.props and a not in el.attrs and 'default' not in s \
                    and not (a == 'args'):
                self.err('TPL001', where, f'mandatory attribute `{a}` missing (template "{el.kind}")')
        for a in el.attrs:
            if a not in spec:
                self.err('TPL002', where, f'attribute `{a}` is not defined by template "{el.kind}"')
        for a in el.dup_attrs:
            self.err('TPL003', where, f'attribute `{a}` given twice')
        if el.args and el.kind != 'command':
            self.err('TPL002', where, '`args` only applies to commands')
        for a, v in el.attrs.items():
            if a in spec:
                self.check_type(el, where, a, spec[a]['type'], v)
        for p in ('since', 'deprecated', 'removal'):
            if p in el.props and not VERSION.match(str(el.props[p])):
                self.err('VER001', where, f'`{p}` "{el.props[p]}" is not MAJOR.MINOR[.PATCH]')
        self.element_versions(el, where)
        self.element_semantics(el, where)
        self.trace(el, where)
        for a in el.args:
            if not (m.find_datatype(el.node, a.get('type', '')) or m.find_enum(el.node, a.get('type', ''))):
                self.err('TYP001', where, f'argument `{a["name"]}` has unknown type "{a.get("type")}"')

    def trace(self, el: Element, where: str):
        """`trace` carries requirement links only. Test ids are harvested from <component>/tests/ and CI reports, never stored here."""
        for k in el.trace:
            if k == 'test':
                self.err('TRC001', where, '`trace test=` is not allowed: tests tag themselves with the requirement / element id '
                         'in <component>/tests/ and `icd trace` joins the CI report')
            elif k != 'requirement':
                self.err('TRC002', where, f'unknown trace key `{k}` (only `requirement`; provenance notes go in `provenance`)')
        req = el.trace.get('requirement')
        if req is None:
            return
        ids = [r.strip() for r in str(req).split(',') if r.strip()]
        if not ids:
            self.err('TRC003', where, '`trace requirement` is empty')
        catalogue = self.m.requirement_catalogue
        for r in ids:
            if r.startswith(PLACEHOLDER):
                self.placeholders[el.node.ns] += 1
            elif catalogue is not None and r not in catalogue:
                self.err('REQ002', where, f'requirement "{r}" is not in the requirement catalogue (Visure / StaM export)')

    def element_versions(self, el: Element, where: str):
        p = el.props
        if not all(VERSION.match(str(p.get(k, '1.0'))) for k in ('since', 'deprecated', 'removal')):
            return
        node_v = vtuple(el.node.version) if VERSION.match(el.node.version) else None
        if node_v and 'since' in p and vtuple(p['since']) > node_v:
            self.err('VER002', where, f'since {p["since"]} is newer than node version {el.node.version}')
        if 'deprecated' in p:
            if 'since' in p and vtuple(p['deprecated']) < vtuple(p['since']):
                self.err('VER002', where, 'deprecated before it was introduced')
            if 'removal' not in p:
                self.warn('VER003', where, 'deprecated without a planned `removal` version')
        if 'removal' in p:
            if 'deprecated' not in p:
                self.err('VER003', where, '`removal` requires `deprecated`')
            elif vtuple(p['removal'])[1] != 0 or vtuple(p['removal'])[0] <= vtuple(p['deprecated'])[0]:
                self.err('VER003', where, 'removal must be a MAJOR step after the deprecation version')

    def check_type(self, el: Element, where: str, attr: str, t: str, v):
        m, node = self.m, el.node
        if t.startswith('List:'):
            vals = v if isinstance(v, list) else [v]
            for x in vals:
                self.check_type(el, where, attr, t[5:], x)
            if not vals:
                self.err('TYP001', where, f'`{attr}` must not be empty')
            return
        if t.startswith('RefList:'):
            kind = t[8:]
            for x in (v if isinstance(v, list) else [v]):
                if not (m.resolve(node, x, kind) or m.find_in_subtree(node, kind, x)):
                    self.err('REF001', where, f'`{attr}` references unknown {kind} "{x}"')
            return
        if t.startswith('Enum:'):
            en = m.find_enum(node, t[5:])
            if not en or v not in en[1]['values']:
                self.err('TYP002', where, f'`{attr}` = {v!r} is not a value of enum {t[5:]}')
            return
        ok = {
            'String': lambda: isinstance(v, str),
            'Real': lambda: isinstance(v, (int, float)) and not isinstance(v, bool),
            'Natural': lambda: isinstance(v, int) and not isinstance(v, bool) and v >= 0,
            'Boolean': lambda: isinstance(v, bool),
            'Uuid': lambda: isinstance(v, str) and UUID.match(v),
            'Period': lambda: isinstance(v, str) and PERIOD.match(v),
            'Any': lambda: True,
        }
        if t in ok:
            if not ok[t]():
                self.err('TYP001', where, f'`{attr}` = {v!r} is not a valid {t}')
        elif t == 'Type':
            if not (m.find_datatype(node, v) or m.find_enum(node, v)):
                self.err('TYP003', where, f'`{attr}` = "{v}" is not a known datatype or enum')
        elif t == 'Range':
            if not (isinstance(v, dict) and set(v) == {'min', 'max'} and v['min'] <= v['max']):
                self.err('TYP001', where, f'`{attr}` must be `range min=<n> max=<n>` with min <= max')
        elif t == 'Trace':
            pass

    def element_semantics(self, el: Element, where: str):
        m, a = self.m, el.attrs
        tname = a.get('type')
        if tname and el.kind in ('signal', 'parameter'):
            en = m.find_enum(el.node, tname)
            dt = m.find_datatype(el.node, tname)
            base = base_type(m, el.node, tname)
            if dt and dt[1].get('unit') and a.get('unit') not in (None, dt[1]['unit']):
                self.warn('UNIT001', where, f'unit "{a.get("unit")}" differs from the default unit "{dt[1]["unit"]}" of {tname}')
            if 'range' in a and base not in ('Real', 'Natural'):
                self.err('TYP004', where, f'range is only valid for numeric types, not {tname}')
            if 'default' in a:
                d = a['default']
                if en and d not in en[1]['values']:
                    self.err('TYP002', where, f'default {d!r} is not a value of enum {tname}')
                elif base == 'Boolean' and not isinstance(d, bool):
                    self.err('TYP001', where, f'default {d!r} is not Boolean')
                elif base in ('Real', 'Natural') and (isinstance(d, bool) or not isinstance(d, (int, float))):
                    self.err('TYP001', where, f'default {d!r} is not numeric')
                elif 'range' in a and isinstance(a['range'], dict) and isinstance(d, (int, float)) \
                        and not a['range']['min'] <= d <= a['range']['max']:
                    self.err('RNG001', where, f'default {d} outside range {a["range"]}')
        if el.kind == 'signal' and a.get('resolution') is not None and a['resolution'] <= 0:
            self.err('TYP001', where, 'resolution must be > 0')
        if 'feature' in el.props:
            self.feature(el, where)
        if 'group' in el.props:
            self.group_prop(el, where)
        if el.kind == 'alarm' and isinstance(a.get('max-auto-count'), int) and 'max-auto-period' not in a:
            self.err('ALM001', where, 'max-auto-count requires max-auto-period')

    def group_prop(self, el: Element, where: str):
        g = el.props['group']
        if el.kind != 'signal':
            self.err('GRP008', where, '`group` only applies to signals')
        elif not isinstance(g, str) or not re.match(r'^[A-Za-z_][A-Za-z0-9_]*$', g):
            self.err('GRP009', where, f'group name {g!r} must be a C++ identifier')
        elif el.attrs.get('gate'):
            self.err('GRP007', where, f'signal feeds the consumer-owned gate "{el.attrs["gate"]}" and cannot be a group member')

    def feature(self, el: Element, where: str):
        feat = el.props['feature']
        points = [(n, vp) for n in self.m.all_nodes() for vp in n.variant_points.values()]
        if feat not in {f for _, vp in points for f in vp['features']}:
            self.err('VAR001', where, f'feature "{feat}" is not declared by any variant-point')
            return
        for n, vp in points:
            for vname, v in vp['variants'].items():
                vnode = self.m.nodes.get(n.path + (v['node'],)) if 'node' in v else None
                if vnode is el.node and feat not in v['has']:
                    self.err('VAR002', where, f'variant {vname} does not declare feature "{feat}"')

    # ------------------------------------------------------------- interfaces
    def interface(self, iface):
        m, where = self.m, f'{iface.file} interface {iface.name}'
        p = iface.props
        for req in ('id', 'since', 'version'):
            if req not in p:
                self.err('TPL001', where, f'interface property `{req}` missing')
        for k in ('since', 'version'):
            if k in p and not VERSION.match(str(p[k])):
                self.err('VER001', where, f'`{k}` "{p[k]}" is not MAJOR.MINOR[.PATCH]')
        if p.get('extends'):
            base = m.resolve(iface.node, p['extends'], 'interface')
            if not base:
                self.err('REF001', where, f'extends unknown interface "{p["extends"]}"')
            elif 'extends-version' in p and not compatible(p['extends-version'], base.version):
                self.err('VER010', where, f'built for base {p["extends-version"]} but base is {base.version}')
        provided_by_dep = {}
        for rq in iface.requires:
            dep = m.resolve(iface.node, rq.get('interface', ''), 'interface')
            if not dep:
                self.err('REF001', where, f'requires unknown interface "{rq.get("interface")}"')
                continue
            if not compatible(rq.get('version', '0.0'), dep.version):
                self.err('VER010', where, f'built against {dep.fqn} {rq["version"]} but provider is {dep.version} '
                         '(same MAJOR and provider MINOR >= required MINOR is needed)')
            for it in m.effective_items(dep, collapse=False):
                if it.direction == 'provided' and it.element:
                    provided_by_dep[(it.kind, it.name)] = dep
        seen = set()
        listed = defaultdict(set)  # (direction, group fqn) -> members this interface lists
        for it in m.effective_items(iface, collapse=False):
            key = (it.direction, it.kind, it.name)
            if it.kind == 'signal-group':
                self.err('IFC011', where, f'{it.direction} item "{it.name}": a group is declared on its signals (`group="{it.name}"`); '
                         'list the signals')
                continue
            if it.kind not in ELEMENT_KINDS:
                self.err('IFC008', where, f'{it.direction} item "{it.name}" has unknown kind "{it.kind}" (allowed: {", ".join(ELEMENT_KINDS)})')
                continue
            if key in seen:
                self.err('IFC002', where, f'{it.direction} {it.kind} "{it.name}" listed twice')
            seen.add(key)
            if it.external:
                if it.kind != 'signal':
                    self.err('IFC010', where, f'only signals can be `external`, not {it.kind} "{it.name}"')
                    continue
                if 'type' not in it.external:
                    self.err('IFC003', where, f'external {it.kind} "{it.name}" needs a `type`')
                continue
            if it.element is None:
                self.err('REF001', where, f'{it.direction} {it.kind} "{it.name}" cannot be resolved')
                continue
            if it.kind == 'signal' and (g := m.group_of(it.element)) is not None:
                listed[(it.direction, g.fqn)].add(it.name)
            if it.inherited_from:
                continue
            if it.direction == 'provided' and iface.node.path != it.element.node.path[:len(iface.node.path)]:
                self.err('IFC004', where, f'provided {it.kind} "{it.name}" is owned by {it.element.node.ns}, '
                         'outside this node; promote it from a descendant instead')
            if it.direction == 'required' and (it.kind, it.name) not in provided_by_dep:
                self.err('IFC005', where, f'required {it.kind} "{it.name}" is not provided by any interface listed in `requires`')
            if it.direction == 'required' and it.element.deprecated:
                self.warn('DEP001', where, f'required {it.kind} "{it.name}" is deprecated (removal {it.element.props.get("removal")})')
        for (direction, gfqn), names in listed.items():
            node = m.node_at('::'.join(gfqn.split('::')[:-1]))
            group = node.elements['signal-group'][gfqn.split('::')[-1]]
            missing = [x for x in member_names(group) if x not in names]
            if missing:
                self.err('GRP010', where, f'{direction} group "{group.name}" is only partly listed: add {", ".join(missing)} '
                         '(an interface lists all signals of a group or none, the group is one port)')

    # ----------------------------------------------------------------- groups
    def groups(self, node: Node):
        """Rules of the groups derived from `group=` on signals: members are signals of this node with a common rate and timeout."""
        for g in node.elements['signal-group'].values():
            where = f'{g.file} group {g.name}'
            names = member_names(g)
            if len(names) == 1:
                self.warn('GRP011', where, f'group "{g.name}" has a single member "{names[0]}"; a group is meant to bundle related signals')
            if g.name in node.elements['signal'] or g.name in node.elements['parameter']:
                self.err('GRP005', where, f'the group name collides with a signal or parameter named "{g.name}" in {node.ns}')
            members = self.m.group_members(g)
            shape = {(x.attrs.get('sampleRateHz'), x.attrs.get('timeoutMs')) for x in members}
            if len(shape) > 1:
                self.err('GRP006', where, 'members must share sampleRateHz and timeoutMs (the group is transferred as one consistent '
                         f'snapshot); found {sorted(shape, key=str)}')
            features = {x.props.get('feature') for x in members}
            if len(features) > 1:
                self.warn('GRP012', where, 'members are gated by different features '
                          f'({sorted(str(f) for f in features)}); the port exists for all of them. Split the group so that every '
                          'member of a group has the same `feature`')

    # ------------------------------------------------------------- components
    def node_components(self, node: Node):
        """The supervisions of a node belong to the alarms provided by its component."""
        if not node.components:
            return
        where = self.m.rel(node.model_dir / 'Architecture.kdl')
        provided = set()
        for c in node.components:
            iface = self.m.resolve(node, c['implements'], 'interface') if c.get('implements') else None
            if iface is not None:
                provided |= {i.name for i in self.m.effective_items(iface) if i.kind == 'alarm' and i.direction == 'provided'}
        for aname in node.supervisions:
            if aname not in provided:
                self.err('REF001', f'{where} supervision {aname}', 'alarm is not provided by the interface of the component of this node')

    def component(self, comp):
        m, where = self.m, f'{self.m.rel(comp.node.dir)} component {comp.name}'
        iface = m.interface_of(comp)
        if iface is None:
            self.err('REF001', where, f'implements unknown interface "{comp.spec.get("implements")}"')
            return
        cyc = comp.spec.get('cycleMs')
        if not isinstance(cyc, int) or cyc <= 0:
            self.err('TYP001', where, 'cycleMs must be a positive integer')
        provided_cmds = {i.name for i in m.effective_items(iface) if i.kind == 'command' and i.direction == 'provided'}
        for it in m.effective_items(iface):
            if it.kind == 'command' and it.direction == 'provided':
                sec = comp.node.security
                if not sec or not any(a.get('command') == it.name for a in sec['authorize']):
                    self.err('SEC001', where, f'command "{it.name}" has no `authorize` entry in Security.kdl')
        scope = Scope.for_component(m, comp)
        bname = comp.spec.get('behavior')
        sms = comp.node.statemachines
        if bname:
            if bname not in sms:
                self.err('REF001', where, f'behavior "{bname}" not found in Behavior.kdl')
            else:
                self.statemachine(comp.node, bname, sms[bname], comp, scope, provided_cmds, iface)
        provided_alarms = {i.name for i in m.effective_items(iface) if i.kind == 'alarm' and i.direction == 'provided'}
        supervisions = m.supervisions_of(comp)
        for aname, sup in supervisions.items():
            w = f'{where} supervision {aname}'
            self.expr(scope, sup.get('when', ''), w)
            hold = sup.get('hold')
            if isinstance(hold, str) and scope.kind_of(hold) != 'parameter':
                self.err('REF001', w, f'hold "{hold}" is not a parameter of the component')

    def expr(self, scope: Scope, text: str, where: str):
        try:
            scope.translate(text)
        except ExprError as e:
            self.err('EXP001', where, str(e))

    def statemachine(self, node, name, sm, comp, scope=None, cmds=None, iface=None):
        m = self.m
        where = f'{self.m.rel(node.dir)} statemachine {name}'
        scope = scope or Scope.for_node(m, node)
        for req in ('id', 'since', 'initial'):
            if req not in sm['props']:
                self.err('TPL001', where, f'statemachine property `{req}` missing')
        states = sm['states']
        if sm['props'].get('initial') not in states:
            self.err('BEH001', where, f'initial state "{sm["props"].get("initial")}" is not a state')
        edges = defaultdict(set)
        for i, t in enumerate(sm['transitions']):
            w = f'{where} transition #{i + 1}'
            froms = [s.strip() for s in t.get('from', '').split(',')]
            for s in froms + [t.get('to', '')]:
                if s not in states:
                    self.err('BEH001', w, f'unknown state "{s}"')
            for s in froms:
                edges[s].add(t.get('to'))
            on = t.get('on', 'step')
            if on != 'step' and cmds is not None and on not in cmds:
                self.err('BEH002', w, f'trigger "{on}" is neither `step` nor a provided command')
            if on != 'step' and cmds is None and not m.find_in_subtree(node, 'command', on):
                self.err('BEH002', w, f'trigger "{on}" is neither `step` nor a known command')
            if t.get('guard'):
                self.expr(scope, t['guard'], w)
        reach, todo = set(), [sm['props'].get('initial')]
        while todo:
            s = todo.pop()
            if s in reach:
                continue
            reach.add(s)
            todo.extend(edges.get(s, ()))
        for s in states:
            if s not in reach:
                self.warn('BEH003', where, f'state "{s}" is unreachable')
        if comp is None:
            return
        driven = set(sm['defaults'])
        for outs in states.values():
            driven |= set(outs)
        provided = {i.name: i for i in m.effective_items(iface) if i.direction == 'provided' and i.kind == 'signal'}
        for i in m.effective_items(iface):  # members of provided groups are driven by name
            if i.direction == 'provided' and i.kind == 'signal-group' and i.element:
                provided.update({s.name: Item('provided', 'signal', s.name, s) for s in m.group_members(i.element)})
        for out in sorted(driven):
            if out not in provided:
                self.err('BEH004', where, f'driven output "{out}" is not a provided signal of {iface.name}')
                continue
            if out not in sm['defaults'] and not all(out in outs for outs in states.values()):
                self.err('BEH005', where, f'output "{out}" is not set in every state and has no default-output')
            tname = provided[out].element.attrs.get('type')
            vals = [sm['defaults'].get(out)] + [s[out].get('value') for s in states.values() if out in s]
            for v in vals:
                if v is None:
                    continue
                en = m.find_enum(node, tname)
                if en and v not in en[1]['values']:
                    self.err('BEH006', where, f'value {v!r} is not a value of {tname} (output {out})')
                if not en and base_type(m, node, tname) == 'Boolean' and not isinstance(v, bool):
                    self.err('BEH006', where, f'value {v!r} is not Boolean (output {out})')
            for s in states.values():
                if out in s and 'expr' in s[out]:
                    self.expr(scope, s[out]['expr'], where)

    # --------------------------------------------------------------- security
    def security(self, node: Node):
        sec = node.security
        if not sec:
            return
        where = f'{self.m.rel(node.dir)} security'
        for a in sec['authorize']:
            for kind in ('command', 'parameter'):
                if kind in a and not self.m.resolve(node, a[kind], kind):
                    self.err('REF001', where, f'authorize references unknown {kind} "{a[kind]}"')
            for r in (a.get('roles') or a.get('write') or '').split(','):
                if r not in sec['roles']:
                    self.err('SEC002', where, f'role "{r}" is not declared')

    def variants(self, node: Node):
        for vp_name, vp in node.variant_points.items():
            for vname, v in vp['variants'].items():
                if 'node' in v and node.path + (v['node'],) not in self.m.nodes:
                    self.err('VAR003', f'{self.m.rel(node.dir)} variant {vname}', f'node "{v["node"]}" does not exist')
                for f in v['has']:
                    if f not in vp['features']:
                        self.err('VAR001', f'{self.m.rel(node.dir)} variant {vname}', f'unknown feature "{f}"')

    def versioning(self, node: Node):
        where = f'{self.m.rel(node.dir)} versioning'
        v = node.versioning
        for iname, iface in node.interfaces.items():
            if iface.props.get('version') != iface.props.get('since') and (not v or iname not in v['interfaces']):
                self.warn('VER004', where, f'interface {iname} is past its first release but has no release history')
        if not v:
            return
        for iname, rels in v['interfaces'].items():
            iface = node.interfaces.get(iname)
            if not iface:
                self.err('REF001', where, f'versioning for unknown interface {iname}')
                continue
            vers = [r['version'] for r in rels]
            if vers != sorted(vers, key=vtuple):
                self.err('VER005', where, f'{iname}: releases are not in ascending order')
            if vers and vers[-1] != iface.version:
                self.err('VER005', where, f'{iname}: latest release {vers[-1]} != interface version {iface.version}')

    # ------------------------------------------------------------- uniqueness
    def uniqueness(self):
        seen = defaultdict(list)
        for node in self.m.all_nodes():
            for kind in ELEMENT_KINDS:
                for el in node.elements[kind].values():
                    seen[('id', el.id)].append(el.fqn)
                    if kind in ('signal', 'parameter'):
                        seen[(f'{kind} internalName', el.attrs.get('internalName'))].append(el.fqn)
                    if kind == 'signal-group':  # the group tag shares the namespace of signal tags
                        seen[('signal internalName', el.attrs.get('internalName'))].append(el.fqn)
                    if kind == 'signal' and el.attrs.get('internalPath'):
                        seen[('signal internalPath', el.attrs['internalPath'])].append(el.fqn)
                    if kind == 'alarm':
                        for k in ('vmp-global-id', 'vmp-classic-id', 'uuid'):
                            if el.attrs.get(k) is not None:
                                seen[(f'alarm {k}', el.attrs[k])].append(el.fqn)
                    if kind == 'command':
                        seen[('command internalPath', el.attrs.get('internalPath'))].append(el.fqn)
            for i in node.interfaces.values():
                seen[('id', i.props.get('id'))].append(i.fqn)
            for n, sm in node.statemachines.items():
                seen[('id', sm['props'].get('id'))].append(f'{node.ns}::{n}')
        for (what, val), owners in seen.items():
            if val is not None and len(owners) > 1:
                self.err('DUP002', 'model', f'{what} {val!r} is used by {", ".join(owners)}')

    def unused(self):
        used = set()
        for node in self.m.all_nodes():
            for iface in node.interfaces.values():
                for it in self.m.effective_items(iface):
                    if it.element:
                        used.add(it.element.fqn)
                        if it.kind == 'signal-group':
                            used.update(s.fqn for s in self.m.group_members(it.element))
        for node in self.m.all_nodes():
            for kind in ELEMENT_KINDS:
                for el in node.elements[kind].values():
                    if el.fqn not in used:
                        self.warn('IFC006', el.file, f'{kind} "{el.name}" is not part of any interface')


def validate(model: Model) -> list:
    Validator(model).run()
    return model.issues
