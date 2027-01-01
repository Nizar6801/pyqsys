"""Reader for .pqs model files.

The format is specified in Documentation/6_pqs_format.md; the section numbers in
the comments below refer to it. Reading happens in two stages:

    rules = parse(text)          # text -> Rule objects (sections 2-4)
    build(rules, network)        # Rule objects -> nodes added to a QueueNetwork (section 3),
                                 # and the class networks (section 3.5), which it returns

QueueSystem.load_string() and load_file() do both.
"""
import ast
import copy
import inspect
import logging
import operator
import re
from collections.abc import Hashable
from dataclasses import dataclass, field

from pyqsys.node.pqs_class_switch import ClassSwitch
from pyqsys.node.pqs_flow_splitter import FlowSplitter
from pyqsys.node.pqs_generator import Generator
from pyqsys.node.pqs_nt_section_edge import SectionEdge
from pyqsys.node.pqs_queue import Queue
from pyqsys.node.pqs_router import Router
from pyqsys.node.pqs_multi_queue import MultiQueue
from pyqsys.node.pqs_sub_queue_network import SubNetwork
from pyqsys.node.pqs_timeshare_queue import PSQueue
from pyqsys.pqs_discipline import Discipline
from pyqsys.pqs_distribution import Distribution

__all__ = ["ParserException", "Rule", "Entry", "Property", "parse", "build", "safe_eval"]

logger = logging.getLogger("pyqsys")


class ParserException(ValueError):
    """A problem in a .pqs model, with the line where it was found."""

    def __init__(self, message, line=None, source=None):
        self.message, self.line, self.source = message, line, source
        text = message if line is None else "line %d: %s" % (line, message)
        if source is not None:
            text += "\n    " + source.strip()
        super().__init__(text)


# --- section 4: values --------------------------------------------------------

_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub,
            ast.Mult: operator.mul, ast.Div: operator.truediv}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def safe_eval(text):
    """Evaluate a value written in a .pqs file WITHOUT executing code.

    Accepted: numbers, strings, True/False/None, tuples ("0.6, 0.4"), lists, dicts,
    and + - * / arithmetic on numbers (e.g. "1/2", "-3"). Anything else (names,
    calls, attribute access, comprehensions, ...) raises ValueError.
    """
    try:
        tree = ast.parse(text.strip(), mode='eval')
    except SyntaxError as e:
        raise ValueError('Invalid value %r: %s' % (text, e.msg)) from None
    return _safe_eval_node(tree.body, text)


def _safe_eval_node(node, text):
    if isinstance(node, ast.Constant):
        if node.value is None or isinstance(node.value, (bool, int, float, str)):
            return node.value
    elif isinstance(node, ast.Tuple):
        return tuple(_safe_eval_node(e, text) for e in node.elts)
    elif isinstance(node, ast.List):
        return [_safe_eval_node(e, text) for e in node.elts]
    elif isinstance(node, ast.Dict):
        if None not in node.keys:  # a None key means "**mapping" unpacking
            return {_safe_eval_node(k, text): _safe_eval_node(v, text)
                    for k, v in zip(node.keys, node.values)}
    elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        operand = _safe_eval_node(node.operand, text)
        if _is_number(operand):
            return _UNARY_OPS[type(node.op)](operand)
    elif isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left, right = _safe_eval_node(node.left, text), _safe_eval_node(node.right, text)
        if _is_number(left) and _is_number(right):
            return _BIN_OPS[type(node.op)](left, right)
    raise ValueError('Unsupported value %r: only literals and + - * / arithmetic '
                     'are allowed in .pqs files' % text)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# --- the parsed model ---------------------------------------------------------

@dataclass
class Property:
    key: str
    value: object        # already evaluated (section 4)
    line: int


@dataclass
class Entry:
    """A level-1 line of a links rule or a class: a node name and its destinations."""
    name: str
    line: int
    properties: dict = field(default_factory=dict)


@dataclass
class Rule:
    """kind: "node" (<Name@Type>), "class" (<Name@@Base>), "links" (<Network>) or
    "class links" (<Network%"card">: the network of one customer class)."""
    kind: str
    name: str
    type: str            # the node type, the base class, or None for links
    line: int
    customer_class: object = None                    # class links rules
    properties: dict = field(default_factory=dict)   # node rules
    entries: list = field(default_factory=list)      # class and links rules


# --- section 2: lines ---------------------------------------------------------

_IDENTIFIER = r"[A-Za-z_][A-Za-z0-9_]*"
_HEADER = re.compile(r"<\s*(?P<body>[^<>]*?)\s*>\s*:?\s*(#.*)?$")
_ENTRY = re.compile(r"(?P<name>%s)\s*:\s*(#.*)?$" % _IDENTIFIER)
_KEY = re.compile(r"(?P<key>%s)\s*:(?P<value>.*)$" % _IDENTIFIER)


class _Source:
    """The text split into significant lines: (line number, level, text, indent).

    level = indent // unit. Structural lines must be indented by an exact multiple
    of the unit (checked by aligned()); continuation lines only need to be deeper.
    """

    def __init__(self, text):
        self.raw = text.splitlines()
        self.lines = []
        self.unit = None
        for number, raw in enumerate(self.raw, start=1):
            stripped = raw.strip()
            if not stripped or stripped.startswith("#"):
                continue
            prefix = raw[:len(raw) - len(raw.lstrip(" \t"))].replace("\t", "    ")
            indent = len(prefix)
            if indent and self.unit is None:
                self.unit = indent     # the first indented line sets the unit
            level = indent // self.unit if indent else 0
            self.lines.append((number, level, stripped, indent))

    def aligned(self, line):
        number, level, text, indent = line
        if self.unit and indent % self.unit:
            self.error("bad indentation: use multiples of %d spaces" % self.unit, number)

    def error(self, message, line):
        source = self.raw[line - 1] if line is not None and 0 < line <= len(self.raw) else None
        raise ParserException(message, line, source)


def _strip_comment(text):
    """Remove a trailing # comment (a # inside quotes is kept)."""
    quote = None
    for i, char in enumerate(text):
        if quote:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char == "#":
            return text[:i].rstrip()
    return text.strip()


def _unfinished(text):
    """True if the value (comment removed) is empty or has an unclosed bracket:
    it continues on the next, deeper lines."""
    depth, quote = 0, None
    for char in text:
        if quote:
            if char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
    return depth > 0 or not text


def _value(source, text, line):
    try:
        return safe_eval(text)
    except ValueError as e:
        source.error(str(e), line)


def parse(text):
    """Read a .pqs text into a list of Rule objects (sections 2-4)."""
    source = _Source(text)
    lines = source.lines
    rules, i = [], 0
    while i < len(lines):
        number, level, line, indent = lines[i]
        if indent != 0:
            source.error("unexpected indentation: a rule header <...> was expected", number)
        rule = _parse_header(source, line, number)
        i += 1
        # the rule's body: every following line with level >= 1
        body = []
        while i < len(lines) and lines[i][1] >= 1:
            body.append(lines[i])
            i += 1
        if rule.kind == "node":
            rule.properties = _parse_properties(source, body, level=1)
        else:
            rule.entries = _parse_entries(source, body)
        rules.append(rule)
    return rules


def _parse_header(source, line, number):
    m = _HEADER.match(line)
    if not m:
        source.error("expected a rule header written inside <>: <Name@Type>, "
                     "<Name@@SubNetwork>, <Network> or <Network%\"class\">", number)
    body = m.group("body")
    if "%" in body:
        # <Network%"card">: the links of one customer class, written as a value
        name, text = (part.strip() for part in body.split("%", 1))
        if not re.fullmatch(_IDENTIFIER, name):
            source.error("%r is not a valid name (letters, digits and _)" % name, number)
        if not text:
            source.error("the class is missing after '%%': write <%s%%\"class\">" % name, number)
        customer_class = _value(source, text, number)
        if customer_class is None or isinstance(customer_class, bool) \
                or not isinstance(customer_class, Hashable):
            source.error("the class of <%s%%...> must be a string or a number, got %s"
                         % (name, text), number)
        return Rule("class links", name, None, number, customer_class=customer_class)
    if "@@" in body:
        kind, (name, base) = "class", body.split("@@", 1)
    elif "@" in body:
        kind, (name, base) = "node", body.split("@", 1)
    else:
        kind, name, base = "links", body, None
    for part in (name, base):
        if part is not None and not re.fullmatch(_IDENTIFIER, part.strip()):
            source.error("%r is not a valid name (letters, digits and _)" % part.strip(), number)
    return Rule(kind, name.strip(), base.strip() if base else None, number)


def _parse_properties(source, body, level):
    """key: value lines at `level`; a value may continue on deeper lines."""
    properties, i = {}, 0
    while i < len(body):
        source.aligned(body[i])
        number, line_level, line, indent = body[i]
        if line_level != level:
            source.error("unexpected indentation", number)
        m = _KEY.match(line)
        if not m:
            source.error("expected 'key: value'", number)
        key, text = m.group("key"), _strip_comment(m.group("value"))
        i += 1
        # continuation: the deeper lines that follow an unfinished value
        while i < len(body) and body[i][3] > indent and _unfinished(text):
            text = (text + " " + _strip_comment(body[i][2])).strip()
            i += 1
        if not text:
            source.error("the value of '%s' is missing" % key, number)
        if key in properties:
            source.error("'%s' is given twice" % key, number)
        properties[key] = Property(key, _value(source, text, number), number)
    return properties


def _parse_entries(source, body):
    """Node entries (level 1) with their destination properties (level 2)."""
    entries, i = [], 0
    while i < len(body):
        source.aligned(body[i])
        number, level, line, indent = body[i]
        if level != 1:
            source.error("unexpected indentation", number)
        m = _ENTRY.match(line)
        if not m:
            source.error("expected a node name followed by ':'", number)
        i += 1
        start = i
        while i < len(body) and body[i][1] >= 2:
            i += 1
        entries.append(Entry(m.group("name"), number,
                             _parse_properties(source, body[start:i], level=2)))
    return entries


# --- section 3: building ------------------------------------------------------

_NODE_TYPES = {cls.__name__: cls for cls in
               (Generator, Queue, PSQueue, FlowSplitter, SectionEdge, SubNetwork, Router,
                MultiQueue, ClassSwitch)}


def _loose(name):
    """A name without case or underscores, to suggest the exact spelling."""
    return name.lower().replace("_", "")

# how each kind of node is added to the main network, and to a sub-network
_ADD_TO_NETWORK = {Generator: "add_generator", Queue: "add_queue", PSQueue: "add_ps_queue",
                   FlowSplitter: "add_flow_splitter", SectionEdge: "add_section_edge",
                   SubNetwork: "add_sub_network", Router: "add_router",
                   MultiQueue: "add_multi_queue", ClassSwitch: "add_class_switch"}
_ADD_TO_SUBNETWORK = {Queue: "add_queue", PSQueue: "add_queue",
                      FlowSplitter: "add_flow_splitter", SectionEdge: "add_section_edge",
                      Router: "add_router", MultiQueue: "add_multi_queue",
                      ClassSwitch: "add_class_switch"}
# how each kind of node is added to a class network: the same method names, except
# that a PSQueue has its own
_ADD_TO_CLASS_NETWORK = dict(_ADD_TO_NETWORK)

# nodes whose destination is a list (section 3.2)
_LIST_DESTINATIONS = (FlowSplitter, SectionEdge, Router)

# parameters that take a distribution or a discipline name
_ENUM_PARAMETERS = {"generation_process": Distribution, "service_process": Distribution,
                    "patience_process": Distribution, "breakdown_process": Distribution,
                    "repair_process": Distribution, "vacation_process": Distribution,
                    "service_discipline": Discipline}

_LINK_KEYS = ("destination", "rejection_destination")


def _positional(kwargs):
    """add_* methods take (node, destination, rejection_destination) in this
    order, but not always with these keyword names: pass them by position."""
    if "rejection_destination" in kwargs:
        return [kwargs.get("destination"), kwargs["rejection_destination"]]
    if "destination" in kwargs:
        return [kwargs["destination"]]
    return []


def _kind_of(cls):
    for base in _ADD_TO_NETWORK:
        if issubclass(cls, base):
            return base
    return None


class _Builder:
    def __init__(self, rules, source):
        self.source = source
        self.rules = {}           # name -> node or class rule
        self.ids = {}             # id -> node rule name
        self.classes = {}         # type key -> SubNetwork subclass
        self.nodes = {}           # node rule name -> top-level node object
        for rule in rules:
            if rule.kind in ("links", "class links"):
                continue
            if rule.name in self.rules:
                self.error("the name '%s' is already used (line %d)"
                           % (rule.name, self.rules[rule.name].line), rule.line)
            self.rules[rule.name] = rule
            if rule.kind == "node" and "id" in rule.properties:
                prop = rule.properties["id"]
                if isinstance(prop.value, bool) or not isinstance(prop.value, (int, str)):
                    self.error("an id must be a number or a string", prop.line)
                if prop.value in self.ids:
                    self.error("the id %r is already used by '%s'"
                               % (prop.value, self.ids[prop.value]), prop.line)
                self.ids[prop.value] = rule.name

    def error(self, message, line):
        self.source.error(message, line)

    # node types and constructor arguments

    def node_class(self, rule):
        cls = _NODE_TYPES.get(rule.type) or self.classes.get(rule.type)
        if cls is None:
            known = list(_NODE_TYPES) + list(self.classes)
            same = [k for k in known if _loose(k) == _loose(rule.type)]
            if same:
                self.error("unknown node type '%s': write it '%s' (type names are case-sensitive)"
                           % (rule.type, same[0]), rule.line)
            self.error("unknown node type '%s' (known: %s)" % (rule.type, ", ".join(known)), rule.line)
        return cls

    def arguments(self, rule, cls):
        """Constructor keyword arguments of a node rule, checked (section 3.1)."""
        args = {}
        for key, prop in rule.properties.items():
            if key == "id":
                continue
            value = copy.deepcopy(prop.value)
            enum = _ENUM_PARAMETERS.get(key)
            if enum is not None and isinstance(value, str):
                if value not in enum.__members__:
                    self.error("unknown %s '%s' for '%s' (use one of: %s)"
                               % (enum.__name__.lower(), value, key,
                                  ", ".join(enum.__members__)), prop.line)
                value = enum[value]
            args[key] = value
        if "name" not in args:
            self.error("'%s' needs a name: name: \"...\"" % rule.name, rule.line)
        if cls in self.classes.values():
            allowed = {"name"}
        else:
            allowed = set(inspect.signature(cls.__init__).parameters) - {"self"}
        for key in args:
            if key not in allowed:
                self.error("unknown parameter '%s' for %s (allowed: %s)"
                           % (key, cls.__name__, ", ".join(sorted(allowed))),
                           rule.properties[key].line)
        return args

    def new_node(self, rule):
        cls = self.node_class(rule)
        args = self.arguments(rule, cls)
        logger.debug("instantiating %s from %s", rule.name, rule.type)
        try:
            return cls(**args)
        except (TypeError, ValueError) as e:
            self.error("cannot create '%s': %s" % (rule.name, e), rule.line)

    # destinations

    def destinations(self, entry, node_cls, resolve):
        """keyword arguments of the add_* call for one entry (section 3.2)."""
        kwargs = {}
        for key, prop in entry.properties.items():
            if key not in _LINK_KEYS:
                self.error("unknown key '%s' (use: %s)" % (key, ", ".join(_LINK_KEYS)), prop.line)
            if key == "rejection_destination" and issubclass(node_cls, (Generator, FlowSplitter, SectionEdge,
                                                                      Router, ClassSwitch)):
                self.error("a %s has no rejection_destination" % node_cls.__name__, prop.line)
            value = prop.value
            if isinstance(value, (tuple, list)):
                if not issubclass(node_cls, _LIST_DESTINATIONS) or key != "destination":
                    self.error("'%s' takes a single destination" % key, prop.line)
                kwargs[key] = [resolve(v, prop.line) for v in value]
            elif issubclass(node_cls, _LIST_DESTINATIONS) and key == "destination":
                kwargs[key] = [resolve(value, prop.line)]
            else:
                kwargs[key] = resolve(value, prop.line)
        return kwargs

    def resolve_id(self, value, line):
        if value is None:
            return None
        if value not in self.ids:
            self.error("no node has the id %r" % (value,), line)
        return self.nodes[self.ids[value]]

    # section 3.3: sub-network classes

    def build_class(self, rule):
        if rule.type != "SubNetwork":
            hint = " (write it 'SubNetwork')" if _loose(rule.type) == "subnetwork" else ""
            self.error("'%s' cannot be extended with @@: only SubNetwork can%s" % (rule.type, hint),
                       rule.line)
        members = []
        for entry in rule.entries:
            member = self.rules.get(entry.name)
            if member is None or member.kind != "node":
                self.error("'%s' is not a declared node <%s@Type>" % (entry.name, entry.name), entry.line)
            cls = self.node_class(member)
            if issubclass(cls, SubNetwork):
                self.error("a sub-network class cannot contain another sub-network", entry.line)
            if issubclass(cls, Generator):
                self.error("a sub-network class cannot contain a generator: add the generator to "
                           "<Network>, with the station as its destination", entry.line)
            if cls not in _ADD_TO_SUBNETWORK:
                self.error("a %s cannot be a member of a class" % cls.__name__, entry.line)
            members.append((entry, member, cls, self.arguments(member, cls)))
        if not members:
            self.error("the class '%s' has no member" % rule.name, rule.line)
        member_names = {entry.name for entry, *_ in members}

        def resolve_member(value, line):
            if value is None:
                return None
            if value not in self.ids:
                self.error("no node has the id %r" % (value,), line)
            name = self.ids[value]
            if name not in member_names:
                self.error("'%s' (id %r) is not a member of the class '%s'"
                           % (name, value, rule.name), line)
            return name

        # destinations by member name, checked now; members are created per instance
        links = [(entry, cls, self.destinations(entry, cls, resolve_member))
                 for entry, member, cls, args in members]
        build = {entry.name: (cls, args) for entry, member, cls, args in members}

        def constructor(station, name):
            SubNetwork.__init__(station, name)
            created = {member: cls(**copy.deepcopy(args)) for member, (cls, args) in build.items()}

            def node(value):
                if isinstance(value, list):
                    return [created.get(v) if v is not None else None for v in value]
                return created[value] if value is not None else None

            for entry, cls, kwargs in links:
                add = getattr(station, _ADD_TO_SUBNETWORK[_kind_of(cls)])
                add(created[entry.name], *_positional({k: node(v) for k, v in kwargs.items()}))

        def get_metrics(station, name):
            return station.get_queue_by_name(name).get_metrics()

        logger.debug("building class %s", rule.name)
        self.classes[rule.name] = type(rule.name, (SubNetwork,), {
            "__init__": constructor, "get_metrics": get_metrics})

    # everything

    def build(self, rules, network):
        for rule in rules:
            if rule.kind == "class":
                self.build_class(rule)
        for rule in rules:
            if rule.kind == "node":
                self.nodes[rule.name] = self.new_node(rule)
        listed = {}
        for rule in rules:
            if rule.kind != "links":
                continue
            logger.debug("building the links of %s", rule.name)
            for entry in rule.entries:
                if entry.name not in self.nodes:
                    self.error("'%s' is not a declared node <%s@Type>" % (entry.name, entry.name), entry.line)
                if entry.name in listed:
                    self.error("'%s' is already listed (line %d)" % (entry.name, listed[entry.name]), entry.line)
                listed[entry.name] = entry.line
                node = self.nodes[entry.name]
                kind = _kind_of(type(node))
                kwargs = self.destinations(entry, type(node), self.resolve_id)
                logger.debug("add node %s %r", entry.name, kwargs)
                try:
                    getattr(network, _ADD_TO_NETWORK[kind])(node, *_positional(kwargs))
                except (TypeError, ValueError) as e:
                    self.error(str(e), entry.line)
        # section 3.5: the class networks, once every <Network> is built (their
        # queues must be in the network)
        class_networks = []
        for rule in rules:
            if rule.kind == "class links":
                class_networks.append(self.build_class_network(rule, network))
        return class_networks

    def build_class_network(self, rule, network):
        from pyqsys.pqs_class_network import ClassNetwork
        logger.debug("building the network of class %r", rule.customer_class)
        class_network = ClassNetwork(rule.customer_class)
        listed = {}
        for entry in rule.entries:
            if entry.name not in self.nodes:
                self.error("'%s' is not a declared node <%s@Type>" % (entry.name, entry.name), entry.line)
            if entry.name in listed:
                self.error("'%s' is already listed in this class network (line %d)"
                           % (entry.name, listed[entry.name]), entry.line)
            listed[entry.name] = entry.line
            node = self.nodes[entry.name]
            kwargs = self.destinations(entry, type(node), self.resolve_id)
            add = getattr(class_network, _ADD_TO_CLASS_NETWORK[_kind_of(type(node))])
            try:
                add(node, *_positional(kwargs))
            except (TypeError, ValueError) as e:
                self.error(str(e), entry.line)
        if not rule.entries:
            self.error("the network of class %r has no node" % (rule.customer_class,), rule.line)
        try:
            network.add_class_network(class_network)
        except (TypeError, ValueError) as e:
            self.error(str(e), self.line_named(e, rule))
        return class_network

    def line_named(self, error, rule):
        """The line of the first node of `rule` that an error message names (by the
        node's name), or the rule's header."""
        message = str(error)
        for entry in rule.entries:
            name = self.nodes[entry.name].get_queue_name()
            if re.search(r"(^|[^\w])%s([^\w]|$)" % re.escape(name), message):
                return entry.line
        return rule.line


def build(rules, network, text=""):
    """Create the nodes of parsed rules and add them to `network` (a QueueNetwork),
    then the class networks. `text` is the source, used to quote lines in error
    messages. Returns the ClassNetwork objects, in file order."""
    return _Builder(rules, _Source(text)).build(rules, network)


def load(text, network):
    """parse() and build() in one call. Returns the class networks."""
    return build(parse(text), network, text)
