"""ICD model: loads the Architecture.kdl include hierarchy and resolves references between nodes."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import kdlio

ELEMENT_KINDS = ('signal', 'parameter', 'command', 'alarm', 'signal-group')
META_PROPS = ('id', 'since', 'deprecated', 'removal', 'feature', 'group')

# A signal-group is not authored: it is derived from the `group` property of its member signals (see Model._derive_groups).
# Its attributes are classified here because it is not part of templates/element-templates.kdl.
GROUP_TEMPLATE = {
    'description': {'type': 'String', 'required': False, 'layer': 'doc', 'change': 'none'},
    'internalName': {'type': 'String', 'required': False, 'layer': 'binding', 'change': 'none'},
    'signals': {'type': 'RefList:signal', 'required': False, 'layer': 'contract', 'change': 'members'},
}

# File name -> top-level KDL node kinds it may contain (the folder convention of the ICD).
FILE_KINDS = {
    'Datatypes.kdl': {'datatype', 'enum'},
    'Interface.kdl': {'interface'},
    'Signals.kdl': {'signal'},
    'Parameters.kdl': {'parameter'},
    'Commands.kdl': {'command'},
    'Alarms.kdl': {'alarm'},
    'Variants.kdl': {'variant-point'},
    'Security.kdl': {'security'},
    'Versioning.kdl': {'versioning'},
}


@dataclass
class Issue:
    severity: str  # error | warning
    code: str
    where: str
    message: str

    def __str__(self) -> str:
        return f'{self.severity.upper():7} {self.code} {self.where}: {self.message}'


@dataclass
class Element:
    kind: str
    name: str
    node: 'Node'
    file: str
    props: dict
    attrs: dict
    args: list = field(default_factory=list)
    trace: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)
    dup_attrs: list = field(default_factory=list)

    @property
    def fqn(self) -> str:
        return f'{self.node.ns}::{self.name}'

    @property
    def id(self) -> str | None:
        return self.props.get('id')

    @property
    def deprecated(self) -> bool:
        return bool(self.props.get('deprecated'))


def member_names(group: Element) -> list[str]:
    v = group.attrs.get('signals')
    return [] if v is None else (list(v) if isinstance(v, list) else [v])


@dataclass
class Item:
    """One interface membership: element + data direction."""
    direction: str  # provided | required
    kind: str
    name: str
    element: Element | None
    optional: bool = False
    external: dict | None = None
    inherited_from: str | None = None


@dataclass
class Interface:
    name: str
    node: 'Node'
    file: str
    props: dict
    description: str
    requires: list
    raw_items: list  # dicts: direction, kind, ref, optional, external, extra
    trace: dict = field(default_factory=dict)

    @property
    def fqn(self) -> str:
        return f'{self.node.ns}::{self.name}'

    @property
    def version(self) -> str:
        return self.props.get('version', '')


@dataclass
class Node:
    name: str
    path: tuple
    dir: Path
    props: dict
    parent: 'Node | None' = None
    description: str = ''
    components: list = field(default_factory=list)  # one dict per `component` in Architecture.kdl
    children: list = field(default_factory=list)
    includes: list = field(default_factory=list)  # (relative text, resolved Path, kind)
    elements: dict = field(default_factory=lambda: {k: {} for k in ELEMENT_KINDS})
    interfaces: dict = field(default_factory=dict)
    enums: dict = field(default_factory=dict)
    datatypes: dict = field(default_factory=dict)
    statemachines: dict = field(default_factory=dict)
    supervisions: dict = field(default_factory=dict)
    variant_points: dict = field(default_factory=dict)
    security: dict | None = None
    versioning: dict | None = None

    @property
    def ns(self) -> str:
        return '::'.join(self.path)

    @property
    def model_dir(self) -> Path:
        """Human-authored ICD source of this node (Architecture.kdl and the files it includes)."""
        return self.dir / 'model'

    @property
    def gen_dir(self) -> Path:
        """Generated C++ and README (never hand-edited)."""
        return self.dir / 'gen'

    @property
    def src_dir(self) -> Path:
        """Hand-written domain C++."""
        return self.dir / 'src'

    @property
    def tests_dir(self) -> Path:
        return self.dir / 'tests'

    @property
    def releases_dir(self) -> Path:
        """Frozen contract snapshots of the interfaces owned by this node."""
        return self.model_dir / 'releases'

    @property
    def kind(self) -> str:
        return self.props.get('kind', '')

    @property
    def version(self) -> str:
        return self.props.get('version', '')

    def chain(self):
        n = self
        while n:
            yield n
            n = n.parent

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


@dataclass
class Component:
    """The executable component bound to a node. Its C++ namespace is the namespace of the node (the logical architecture path)."""
    name: str
    node: Node
    spec: dict

    @property
    def ns(self) -> str:
        return self.node.ns

    @property
    def path(self) -> tuple:
        return self.node.path

    @property
    def dir(self) -> Path:
        return self.node.dir


class Model:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.issues: list[Issue] = []
        self.nodes: dict[tuple, Node] = {}
        self.templates: dict[str, dict] = {}
        self.meta_spec: dict = {}
        self.top: Node | None = None
        self.requirement_catalogue: set | None = None  # ids from the requirement source (Visure / StaM); None = not checked
        self._visited: set[Path] = set()

    # ---------------------------------------------------------------- loading
    def issue(self, severity, code, where, message):
        self.issues.append(Issue(severity, code, where, message))

    @classmethod
    def load(cls, root: Path) -> 'Model':
        m = cls(root)
        m._load_templates()
        manifest = m.root / 'Turbine' / 'model' / 'Architecture.kdl'
        if not manifest.exists():
            raise FileNotFoundError(manifest)
        m.top = m._load_node(manifest, None)
        m._derive_groups()
        m._apply_defaults()
        return m

    def _derive_groups(self):
        """A signal-group is the set of signals of one node that carry the same `group` name, in declaration order.
        It is transferred as ONE port (a C++ structure) whose tag follows the architecture path: Turbine/<node path>/<Group>."""
        for node in self.nodes.values():
            members: dict[str, list[Element]] = {}
            for sig in node.elements['signal'].values():
                if g := sig.props.get('group'):
                    members.setdefault(str(g), []).append(sig)
            for g, sigs in members.items():
                since = min((str(x.props.get('since', '1.0.0')) for x in sigs), key=lambda v: tuple(int(p) for p in v.split('.') if p.isdigit()))
                node.elements['signal-group'][g] = Element(
                    kind='signal-group', name=g, node=node, file=sigs[0].file,
                    props={'id': 'GRP-' + '-'.join(node.path[1:] + (g,)), 'since': since},
                    attrs={'description': f'Signal group {g}: {len(sigs)} signals published together as one consistent snapshot.',
                           'internalName': '/'.join(node.path + (g,)), 'signals': [x.name for x in sigs]})

    def _apply_defaults(self):
        """Template defaults make optional attributes explicit (e.g. ipProtected = false)."""
        for node in self.nodes.values():
            for kind in ELEMENT_KINDS:
                for el in node.elements[kind].values():
                    for a, spec in self.templates[kind].items():
                        if 'default' in spec and a not in el.attrs:
                            el.attrs[a] = spec['default']

    def rel(self, path: Path) -> str:
        try:
            return str(path.relative_to(self.root))
        except ValueError:
            return str(path)

    def _load_templates(self):
        for n in kdlio.parse_file(self.root / 'templates' / 'element-templates.kdl'):
            specs = {c.args[0]: dict(c.properties) for c in n.children if c.name == 'attr'}
            if n.name == 'meta':
                self.meta_spec = specs
            elif n.name == 'template':
                self.templates[n.args[0]] = specs
        self.templates['signal-group'] = {a: dict(v) for a, v in GROUP_TEMPLATE.items()}

    def _load_node(self, manifest: Path, parent: Node | None) -> Node | None:
        """`manifest` is <node>/model/Architecture.kdl. `include` names a file in the same model/ folder, `child` names a
        sub-folder that holds the child node (<node>/<child>/model/Architecture.kdl)."""
        where = self.rel(manifest)
        if manifest in self._visited:
            self.issue('error', 'INC001', where, 'include cycle or file included twice')
            return None
        self._visited.add(manifest)
        top = [n for n in kdlio.parse_file(manifest) if n.name == 'node']
        if len(top) != 1:
            self.issue('error', 'ARC001', where, 'Architecture.kdl must contain exactly one `node`')
            return None
        n = top[0]
        name = n.args[0]
        node_dir = manifest.parent.parent
        if manifest.parent.name != 'model':
            self.issue('error', 'ARC011', where, 'Architecture.kdl must be in the `model/` folder of its node')
        if name != node_dir.name:
            self.issue('error', 'ARC002', where, f'node "{name}" does not match folder "{node_dir.name}" '
                       '(the folder structure defines the namespace)')
        node = Node(name=name, path=(parent.path if parent else ()) + (name,), dir=node_dir,
                    props=dict(n.properties), parent=parent)
        self.nodes[node.path] = node
        if parent:
            parent.children.append(node)
        for c in n.children or []:
            if c.name == 'description':
                node.description = c.args[0]
            elif c.name == 'component':
                comp = {'name': c.args[0], **kdlio.children_dict(c)}
                if any(x['name'] == comp['name'] for x in node.components):
                    self.issue('error', 'ARC005', where, f'component "{comp["name"]}" is declared twice in node "{name}"')
                else:
                    node.components.append(comp)
            elif c.name == 'include':
                self._include(node, manifest, c.args[0])
            elif c.name == 'child':
                self._child(node, manifest, c.args[0])
            else:
                self.issue('error', 'ARC003', where, f'unknown node attribute `{c.name}`')
        listed = {p for _, p, _ in node.includes}
        for f in sorted(node.model_dir.glob('*.kdl')):
            if f.name != 'Architecture.kdl' and f.resolve() not in listed:
                self.issue('warning', 'INC002', self.rel(f), 'file is not included by Architecture.kdl (orphan)')
        return node

    def _include(self, node: Node, manifest: Path, rel: str):
        where = self.rel(manifest)
        if '/' in rel or '\\' in rel or rel in ('', '.', '..'):
            self.issue('error', 'INC004', where, f'include "{rel}" must be a file of the node\'s own model/ folder '
                       '(use `child` for a child node)')
            return
        target = (manifest.parent / rel).resolve()
        if not target.exists():
            self.issue('error', 'INC003', where, f'include "{rel}" does not exist')
            return
        if target.name == 'Architecture.kdl':
            self.issue('error', 'INC004', where, 'a manifest cannot be included; use `child "<Name>"`')
            return
        node.includes.append((rel, target, 'defs'))
        self._load_defs(node, target)

    def _child(self, node: Node, manifest: Path, name: str):
        where = self.rel(manifest)
        if '/' in name or '\\' in name or name in ('', '.', '..'):
            self.issue('error', 'INC004', where, f'child "{name}" must be the name of a direct sub-folder')
            return
        target = (node.dir / name / 'model' / 'Architecture.kdl').resolve()
        if not target.exists():
            self.issue('error', 'INC003', where, f'child "{name}": {self.rel(target)} does not exist')
            return
        node.includes.append((name, target, 'child'))
        self._load_node(target, node)

    def _load_defs(self, node: Node, path: Path):
        where = self.rel(path)
        allowed = FILE_KINDS.get(path.name)
        if allowed is None:
            self.issue('warning', 'INC005', where, 'file name is not part of the ICD folder convention')
        for n in kdlio.parse_file(path):
            kind = n.name
            if allowed is not None and kind not in allowed:
                self.issue('error', 'INC006', where, f'`{kind}` is not allowed in {path.name} (allowed: {sorted(allowed)})')
            if kind in ELEMENT_KINDS:
                self._add_element(node, n, where)
            elif kind == 'enum':
                node.enums[n.args[0]] = {'since': n.properties.get('since'),
                                         'values': {c.args[0]: c.args[1] for c in n.children if c.name == 'value'}}
            elif kind == 'datatype':
                node.datatypes[n.args[0]] = dict(n.properties)
            elif kind == 'interface':
                self._add_interface(node, n, where)
            elif kind in ('statemachine', 'supervision'):
                self.issue('error', 'BEH000', where, f'`{kind}`: behaviour is not modelled; state machines, guards and alarm supervision '
                           'are native C++ in the component src/ folder')
            elif kind == 'variant-point':
                node.variant_points[n.args[0]] = self._variant_point(n)
            elif kind == 'security':
                if node.security is not None:
                    self.issue('error', 'DUP003', where, f'`security` is defined twice in {node.ns}')
                node.security = self._security(n)
            elif kind == 'versioning':
                if node.versioning is not None:
                    self.issue('error', 'DUP003', where, f'`versioning` is defined twice in {node.ns}')
                node.versioning = self._versioning(n)
            else:
                self.issue('error', 'INC007', where, f'unknown top-level definition `{kind}`')

    @staticmethod
    def _trace(n) -> dict:
        for c in n.children or []:
            if c.name == 'trace':
                return dict(c.properties)
        return {}

    def _add_element(self, node: Node, n, where: str):
        name = n.args[0]
        el = Element(kind=n.name, name=name, node=node, file=where, props=dict(n.properties), attrs={})
        for c in n.children or []:
            if c.name == 'trace':
                el.trace = dict(c.properties)
            elif c.name == 'provenance':
                el.provenance = dict(c.properties)
            elif c.name == 'args':
                el.args = [{'name': a.args[0], **a.properties} for a in c.children or []]
            elif c.name in META_PROPS:
                el.props[c.name] = c.args[0]
            else:
                if c.name in el.attrs:
                    el.dup_attrs.append(c.name)
                el.attrs[c.name] = kdlio.value(c)
        if name in node.elements[n.name]:
            self.issue('error', 'DUP001', where, f'{n.name} "{name}" defined twice in {node.ns}')
        node.elements[n.name][name] = el

    def _add_interface(self, node: Node, n, where: str):
        items, requires, desc = [], [], ''
        for c in n.children or []:
            if c.name == 'description':
                desc = c.args[0]
            elif c.name == 'requires':
                requires.append(dict(c.properties))
            elif c.name in ('provided', 'required'):
                for i in c.children or []:
                    extra = dict(i.properties)
                    items.append({'direction': c.name, 'kind': i.name, 'ref': i.args[0],
                                  'optional': extra.pop('optional', False),
                                  'external': extra if extra.pop('external', False) else None, 'extra': extra})
            else:
                self.issue('error', 'IFC001', where, f'unknown interface attribute `{c.name}`')
        if n.args[0] in node.interfaces:
            self.issue('error', 'DUP001', where, f'interface "{n.args[0]}" defined twice in {node.ns}')
        node.interfaces[n.args[0]] = Interface(n.args[0], node, where, dict(n.properties), desc, requires, items,
                                               self._trace(n))

    @staticmethod
    def _statemachine(n) -> dict:
        sm = {'props': dict(n.properties), 'description': '', 'states': {}, 'transitions': [], 'defaults': {},
              'trace': {}}
        for c in n.children or []:
            if c.name == 'description':
                sm['description'] = c.args[0]
            elif c.name == 'state':
                outs = {}
                for o in c.children or []:
                    outs[o.args[0]] = {'expr': o.properties['expr']} if 'expr' in o.properties else {'value': o.args[1]}
                sm['states'][c.args[0]] = outs
            elif c.name == 'transition':
                sm['transitions'].append(dict(c.properties))
            elif c.name == 'default-output':
                sm['defaults'][c.args[0]] = c.args[1]
            elif c.name == 'trace':
                sm['trace'] = dict(c.properties)
        return sm

    @staticmethod
    def _variant_point(n) -> dict:
        vp = {'features': [], 'variants': {}}
        for c in n.children or []:
            if c.name == 'feature':
                vp['features'].append(c.args[0])
            elif c.name == 'variant':
                has = [a for h in c.children or [] if h.name == 'has' for a in h.args]
                vp['variants'][c.args[0]] = {**c.properties, 'has': has}
        return vp

    @staticmethod
    def _security(n) -> dict:
        sec = {'profile': None, 'roles': [], 'authorize': []}
        for c in n.children or []:
            if c.name == 'profile':
                sec['profile'] = c.args[0]
            elif c.name == 'role':
                sec['roles'].append(c.args[0])
            elif c.name == 'authorize':
                sec['authorize'].append(dict(c.properties))
        return sec

    @staticmethod
    def _versioning(n) -> dict:
        v = {'scheme': n.properties.get('scheme'), 'interfaces': {}}
        for c in n.children or []:
            if c.name == 'interface':
                rels = []
                for r in c.children or []:
                    if r.name == 'release':
                        rels.append({'version': r.args[0], **r.properties,
                                     'changes': [{'type': ch.args[0], **ch.properties}
                                                 for ch in r.children or [] if ch.name == 'change'],
                                     'notes': [ch.args[0] for ch in r.children or [] if ch.name == 'note']})
                v['interfaces'][c.args[0]] = rels
        return v

    # ---------------------------------------------------------------- queries
    def all_nodes(self):
        return self.top.walk()

    def node_at(self, ns: str) -> Node | None:
        return self.nodes.get(tuple(ns.split('::')))

    def components(self) -> list[Component]:
        return [Component(c['name'], n, c) for n in self.all_nodes() for c in n.components]

    def group_members(self, group: Element) -> list[Element]:
        """Signals of a signal-group, in declaration order (members must be owned by the group's node)."""
        return [s for n in member_names(group) if (s := group.node.elements['signal'].get(n))]

    def group_of(self, signal: Element) -> Element | None:
        """The signal-group a signal belongs to (its `group` property), if any."""
        g = signal.props.get('group')
        return signal.node.elements['signal-group'].get(str(g)) if g else None

    def supervisions_of(self, comp: Component) -> dict:
        """Supervisions of the node that raise an alarm provided by the component's interface.
        A node may hold several components; each supervision belongs to the component that provides its alarm."""
        iface = self.interface_of(comp)
        if iface is None:
            return {}
        provided = {i.name for i in self.effective_items(iface) if i.kind == 'alarm' and i.direction == 'provided'}
        return {a: s for a, s in comp.node.supervisions.items() if a in provided}

    def lookup_local(self, node: Node, kind: str, name: str):
        if kind == 'interface':
            return node.interfaces.get(name)
        return node.elements.get(kind, {}).get(name)

    def resolve(self, node: Node, ref: str, kind: str):
        """Resolve `[Path::]name` from `node`: the path is tried relative to the node, then to each
        ancestor, then from the model root. A plain name searches the node and its ancestors."""
        *prefix, name = ref.split('::')
        prefix = tuple(prefix)
        if prefix and prefix[0] == self.top.name:
            found = self.nodes.get(prefix)
            if found and (hit := self.lookup_local(found, kind, name)):
                return hit
        for anc in node.chain():
            target = self.nodes.get(anc.path + prefix)
            if target and (hit := self.lookup_local(target, kind, name)):
                return hit
        return None

    def find_in_subtree(self, node: Node, kind: str, name: str):
        for n in node.walk():
            if hit := self.lookup_local(n, kind, name):
                return hit
        return None

    def find_symbol(self, node: Node, name: str):
        """Resolve a bare identifier used in a guard: ancestors first, then the subtree."""
        for kind in ('signal', 'parameter', 'alarm'):
            hit = self.resolve(node, name, kind) or self.find_in_subtree(node, kind, name)
            if hit:
                return hit
        return None

    def find_enum(self, node: Node, name: str):
        for anc in node.chain():
            if name in anc.enums:
                return anc, anc.enums[name]
        return None

    def find_datatype(self, node: Node, name: str):
        for anc in node.chain():
            if name in anc.datatypes:
                return anc, anc.datatypes[name]
        return None

    def effective_items(self, iface: Interface, collapse: bool = True) -> list[Item]:
        """Items of an interface including the inherited ones. With `collapse` (default) the signals of one group are folded into
        ONE `signal-group` item at the position of the first member, because the group is the port; with collapse=False every
        signal stays a separate item (used to validate what the interface lists)."""
        items = self._raw_items(iface, ())
        return self._collapse_groups(items) if collapse else items

    def _collapse_groups(self, items: list[Item]) -> list[Item]:
        out, seen = [], set()
        for it in items:
            grp = self.group_of(it.element) if it.kind == 'signal' and it.element is not None else None
            if grp is None:
                out.append(it)
                continue
            key = (it.direction, grp.fqn)
            if key not in seen:
                seen.add(key)
                out.append(Item(it.direction, 'signal-group', grp.name, grp, it.optional, None, it.inherited_from))
        return out

    def _raw_items(self, iface: Interface, _stack) -> list[Item]:
        items: list[Item] = []
        if iface.fqn in _stack:
            return items
        base_ref = iface.props.get('extends')
        if base_ref:
            base = self.resolve(iface.node, base_ref, 'interface')
            if base:
                for it in self._raw_items(base, _stack + (iface.fqn,)):
                    items.append(Item(it.direction, it.kind, it.name, it.element, it.optional, it.external,
                                      it.inherited_from or base.fqn))
        for raw in iface.raw_items:
            name = raw['ref'].split('::')[-1]
            el = None if raw['external'] else self.resolve(iface.node, raw['ref'], raw['kind'])
            items.append(Item(raw['direction'], raw['kind'], name, el, raw['optional'], raw['external']))
        return items

    def interface_of(self, comp: Component) -> Interface | None:
        impl = comp.spec.get('implements')
        return self.resolve(comp.node, impl, 'interface') if impl else None

    def type_cpp(self, node: Node, tname: str) -> str:
        """C++ spelling of a model datatype as seen from anywhere (fully qualified for enums)."""
        if (dt := self.find_datatype(node, tname)):
            return dt[1]['cpp']
        if (en := self.find_enum(node, tname)):
            return f'{en[0].ns}::{tname}'
        raise KeyError(tname)
