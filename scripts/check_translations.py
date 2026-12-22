#!/usr/bin/env python3
# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Checks i18n/vi.po of the three addons against the source; run by CI.

    python3 scripts/check_translations.py            # report, exit 1 on errors
    python3 scripts/check_translations.py --update   # first rewrite the files

Needs nothing but Python: no Odoo, no database, no Babel, no polib. It
collects the terms the way Odoo's own export does (odoo/tools/translate.py)
and fails on

* a term without translation (missing entry or empty msgstr);
* a reference that is not in the entry: Odoo loads a term per record, so a
  translated entry without the reference leaves that record in English;
* a translation whose placeholders or HTML tags differ from the source;
* a user-visible text that can never be translated (an f-string in ``_()``).

Entries that no longer exist in the source are reported as obsolete, which is
not an error. ``--update`` brings entries and references up to date, keeps
every existing translation, and leaves new terms empty for the translator.
"""
import argparse
import ast
import re
import sys
import textwrap
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# In load order: a later addon extends the models of an earlier one.
ADDONS = ('printing_core', 'printing_estimation', 'printing_production')
LANG = 'vi'

# ---------------------------------------------------------------------------
# What the export takes from Odoo itself (19.0), for models built on it
# ---------------------------------------------------------------------------

# Label of the standard models that the addons extend.
EXTERNAL_MODELS = {
    'crm.lead': 'Lead',
    'mrp.bom': 'Bill of Material',
    'mrp.bom.byproduct': 'Byproduct',
    'mrp.bom.line': 'Bill of Material Line',
    'mrp.production': 'Manufacturing Order',
    'mrp.routing.workcenter': 'Work Center Usage',
    'mrp.workcenter': 'Work Center',
    'mrp.workcenter.productivity': 'Workcenter Productivity Log',
    'mrp.workorder': 'Work Order',
    'payment.transaction': 'Payment Transaction',
    'product.template': 'Product',
    'purchase.order': 'Purchase Order',
    'purchase.order.line': 'Purchase Order Line',
    'res.company': 'Companies',
    'res.config.settings': 'Config Settings',
    'sale.order': 'Sales Order',
    'sale.order.line': 'Sales Order Line',
    'stock.move': 'Stock Move',
}

# Fields that a new model inherits: {field: (label, help)}.
BASE_FIELDS = {'id': ('ID', None), 'display_name': ('Display Name', None)}
LOG_FIELDS = {
    'create_uid': ('Created by', None),
    'create_date': ('Created on', None),
    'write_uid': ('Last Updated by', None),
    'write_date': ('Last Updated on', None),
}
EXTERNAL_MIXINS = {
    'mail.thread': {
        'has_message': ('Has Message', None),
        'message_attachment_count': ('Attachment Count', None),
        'message_follower_ids': ('Followers', None),
        'message_has_error': (
            'Message Delivery error',
            'If checked, some messages have a delivery error.'),
        'message_has_error_counter': (
            'Number of errors', 'Number of messages with delivery error'),
        'message_has_sms_error': (
            'SMS Delivery error',
            'If checked, some messages have a delivery error.'),
        'message_ids': ('Messages', None),
        'message_is_follower': ('Is Follower', None),
        'message_needaction': (
            'Action Needed',
            'If checked, new messages require your attention.'),
        'message_needaction_counter': (
            'Number of Actions', 'Number of messages requiring action'),
        'message_partner_ids': ('Followers (Partners)', None),
        'website_message_ids': (
            'Website Messages', 'Website communication history'),
    },
    'mail.activity.mixin': {
        'activity_calendar_event_id': ('Next Activity Calendar Event', None),
        'activity_date_deadline': ('Next Activity Deadline', None),
        'activity_exception_decoration': (
            'Activity Exception Decoration',
            'Type of the exception activity on record.'),
        'activity_exception_icon': (
            'Icon', 'Icon to indicate an exception activity.'),
        'activity_ids': ('Activities', None),
        'activity_state': (
            'Activity State',
            'Status based on activities\n'
            'Overdue: Due date is already passed\n'
            'Today: Activity date is today\n'
            'Planned: Future activities.'),
        'activity_summary': ('Next Activity Summary', None),
        'activity_type_icon': (
            'Activity Type Icon', 'Font awesome icon e.g. fa-tasks'),
        'activity_type_id': ('Next Activity Type', None),
        'activity_user_id': ('Responsible User', None),
        'my_activity_date_deadline': ('My Activity Deadline', None),
    },
}
# Standard fields that a related field of the addons ends in.
EXTERNAL_FIELDS = {
    ('mrp.production', 'date_deadline'): (
        'Deadline',
        'Informative date allowing to define when the manufacturing order '
        'should be processed at the latest to fulfill delivery on time.'),
    ('sale.order', 'name'): ('Order Reference', None),
}

# Standard relations that a related field of the addons goes through.
EXTERNAL_RELATIONS = {
    ('mrp.production', 'sale_line_id'): 'sale.order.line',
    ('sale.order.line', 'order_id'): 'sale.order',
    ('mrp.workorder', 'production_id'): 'mrp.production',
    ('res.config.settings', 'company_id'): 'res.company',
}

# Translated fields of the records in data and demo files. "terms": the value
# is markup, translated text by text. A record of any other model stops the
# check: decide here whether it carries text.
RECORD_FIELDS = {
    'ir.actions.act_window': {'name': '', 'help': 'terms'},
    'ir.actions.client': {'name': ''},
    'ir.actions.report': {'name': '', 'print_report_name': ''},
    'ir.actions.server': {'name': ''},
    'ir.module.category': {'name': '', 'description': ''},
    'ir.rule': {},
    'ir.sequence': {},
    'ir.ui.menu': {'name': ''},
    'ir.ui.view': {'arch_db': 'terms'},
    'mrp.workcenter': {},
    'product.product': {
        'name': '', 'description_sale': '', 'description_purchase': ''},
    'report.paperformat': {},
    'res.groups': {'name': '', 'comment': ''},
    'res.groups.privilege': {'name': ''},
    'res.partner': {},
}


class SourceError(Exception):
    """The source uses something this script does not know yet."""


# ---------------------------------------------------------------------------
# PO files
# ---------------------------------------------------------------------------

ESCAPES = {'n': '\n', 't': '\t', 'r': '\r'}


def unescape(text):
    return re.sub(r'\\(.)', lambda m: ESCAPES.get(m[1], m[1]), text)


def escape(text):
    return (text.replace('\\', '\\\\').replace('\t', '\\t')
            .replace('\r', '\\r').replace('\n', '\\n').replace('"', '\\"'))


class Entry:
    def __init__(self, msgid='', msgstr=''):
        self.msgid = msgid
        self.msgstr = msgstr
        self.module = ''
        self.kinds = set()      # odoo-python, odoo-javascript
        self.notes = []         # translator comments
        self.flags = []
        self.refs = set()

    def add(self, module, ref, kind=None):
        self.module = self.module or module
        self.refs.add(ref)
        if kind:
            self.kinds.add(kind)


def read_po(path):
    """(header text, {msgid: Entry}, [problems])"""
    header, entries, problems = '', {}, []
    for block in re.split(r'\n\s*\n', path.read_text(encoding='utf-8')):
        entry, field, texts = Entry(), None, defaultdict(str)
        for line in block.splitlines():
            line = line.strip()
            if line.startswith('#~') or not line:
                continue
            if line.startswith('#:'):
                entry.refs.update(line[2:].split())
            elif line.startswith('#.'):
                note = line[2:].strip()
                if note.startswith(('module:', 'modules:')):
                    entry.module = note.partition(':')[2].strip()
                else:
                    entry.kinds.add(note)
            elif line.startswith('#,'):
                entry.flags += [f.strip() for f in line[2:].split(',')]
            elif line.startswith('#'):
                entry.notes.append(line)
            else:
                match = re.fullmatch(r'(?:(msgid|msgstr)\s+)?"(.*)"', line)
                if not match or not (match[1] or field):
                    problems.append(f"{path.name}: cannot read {line!r}")
                    continue
                field = match[1] or field
                texts[field] += unescape(match[2])
        if 'msgid' not in texts:
            continue
        entry.msgid, entry.msgstr = texts['msgid'], texts['msgstr']
        if not entry.msgid:
            header = block
        elif entry.msgid in entries:
            problems.append(f"{path.name}: {entry.msgid!r} appears twice")
        else:
            entries[entry.msgid] = entry
    return header, entries, problems


def po_field(name, text):
    """Same line breaks as Odoo's export, to keep the diffs small."""
    lines = text.splitlines(True)
    if len(lines) > 1:
        lines = ['', *lines]
    elif len(text) > 78 - len(name) - 3 + sum(map(text.count, '\\\t\r\n"')):
        lines = ['', *map(unescape, textwrap.wrap(
            escape(text), 76, drop_whitespace=False,
            break_long_words=False))]
    first, *rest = lines or ['']
    return '\n'.join([f'{name} "{escape(first)}"',
                      *(f'"{escape(line)}"' for line in rest)])


def write_po(path, header, entries):
    blocks = [header.strip()]
    for _msgid, entry in sorted(entries.items()):
        blocks.append('\n'.join([
            *entry.notes,
            f'#. module: {entry.module}',
            *(f'#. {kind}' for kind in sorted(entry.kinds)),
            *(f'#: {ref}' for ref in sorted(entry.refs)),
            *([f"#, {', '.join(entry.flags)}"] if entry.flags else []),
            po_field('msgid', entry.msgid),
            po_field('msgstr', entry.msgstr),
        ]))
    path.write_text('\n\n'.join(blocks) + '\n', encoding='utf-8')


# ---------------------------------------------------------------------------
# Terms of XML documents
# ---------------------------------------------------------------------------

def parse_xml(source):
    """Comments stay in the tree: text after one is a term of its own."""
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    if isinstance(source, Path):
        return ET.parse(source, parser).getroot()
    parser.feed(source)
    return parser.close()


INLINE_TAGS = {
    'abbr', 'b', 'bdi', 'bdo', 'br', 'cite', 'code', 'data', 'del', 'dfn',
    'em', 'font', 'i', 'ins', 'kbd', 'keygen', 'mark', 'math', 'meter',
    'output', 'progress', 'q', 'ruby', 's', 'samp', 'small', 'span', 'strong',
    'sub', 'sup', 'time', 'u', 'var', 'wbr', 'text', 'select', 'option',
}
VIEW_ATTRS = {
    'string', 'add-label', 'help', 'sum', 'avg', 'confirm', 'placeholder',
    'alt', 'title', 'aria-label', 'aria-keyshortcuts', 'aria-placeholder',
    'aria-roledescription', 'aria-valuetext', 'value_label', 'data-tooltip',
    'label', 'confirm-label', 'confirm-title', 'cancel-label',
}
VIEW_ATTRS |= {f't-attf-{name}' for name in VIEW_ATTRS}
OWL_ATTRS = {
    'alt', 'aria-label', 'aria-placeholder', 'aria-roledescription',
    'aria-valuetext', 'data-tooltip', 'label', 'placeholder', 'title',
}
VOID_TAGS = {'br', 'hr', 'img', 'input', 'wbr'}


def has_letters(text):
    return any(char.isalpha() for char in text or '')


def nonspace(text):
    return bool(re.sub(r'[\s\ufeff]', '', text or ''))


def escape_markup(text):
    return (text or '').replace('&', '&amp;').replace(
        '<', '&lt;').replace('>', '&gt;')


def serialize(node, html=False):
    """Same text as lxml's tostring(), which Odoo uses."""
    tail = escape_markup(node.tail)
    if not isinstance(node.tag, str):
        return f"<!--{node.text}-->{tail}"
    attrs = ''.join(
        ' {}="{}"'.format(key, escape_markup(value).replace('"', '&quot;'))
        for key, value in node.attrib.items())
    body = escape_markup(node.text) + ''.join(
        serialize(child, html) for child in node)
    if html and node.tag in VOID_TAGS:
        return f'<{node.tag}{attrs}>{tail}'
    if not body and not html:
        return f'<{node.tag}{attrs}/>{tail}'
    return f'<{node.tag}{attrs}>{body}</{node.tag}>{tail}'


def markup_terms(root, html=False):
    """Terms of a view or of an html value (``translate_xml_node``)."""
    terms = []

    def attr_is_term(key, node):
        return (key in VIEW_ATTRS and 't-call' not in node.attrib
                or key.endswith('.translate'))

    def value_is_term(key, node):
        classes = node.get('class', '').split()
        if key == 'value' and node.tag == 'input':
            kind = node.get('type', 'text')
            return (kind == 'text' and 'datetimepicker-input' not in classes
                    or kind == 'hidden'
                    and 'o_translatable_input_hidden' in classes)
        return (key == 'text' and node.tag == 'field'
                and node.get('widget') == 'url')

    def forced(node):
        return 'o_translate_inline' in node.get('class', '').split()

    def inline(node, force=False):
        force = force or forced(node)
        return ((force or node.tag in INLINE_TAGS)
                and not any(key.startswith('t-') or key == 'groups'
                            or key.endswith('.translate')
                            for key in node.attrib)
                and all(inline(child, force) for child in node))

    def has_text(node, pos=0, force=False):
        force = force or forced(node)
        if nonspace(node[pos - 1].tail if pos else node.text):
            return True
        if pos >= len(node) or not inline(node[pos], force):
            return False
        child = node[pos]
        return (any(value and (attr_is_term(key, node)
                               or value_is_term(key, child))
                    for key, value in child.attrib.items())
                or has_text(child, 0, force) or has_text(node, pos + 1, force))

    def process(node):
        if (not isinstance(node.tag, str)
                or node.tag in ('script', 'style', 'title')
                or node.get('t-translation', '').strip() == 'off'
                or node.tag == 'attribute'
                and node.get('name') not in ('value', 'text')
                and not attr_is_term(node.get('name') or '', node)):
            return
        pos = 0
        while True:
            if has_text(node, pos):
                text = node[pos - 1].tail if pos else node.text
                term = escape_markup(text)
                while pos < len(node) and inline(node[pos], forced(node)):
                    term += serialize(node[pos], html)
                    pos += 1
                terms.append(term.strip())
            if pos >= len(node):
                break
            process(node[pos])
            pos += 1
        for key, value in node.attrib.items():
            if nonspace(value) and (attr_is_term(key, node)
                                    or value_is_term(key, node)):
                if key.startswith('t-'):
                    count = iter(range(99))
                    value = re.sub(r'#\{.+?\}|\{\{.+?\}\}',
                                   lambda m: '{{%d}}' % next(count), value)
                terms.append(value.strip())

    process(root)
    return terms


def owl_terms(root):
    """Terms of a client-side template (``_extract_translatable_qweb_terms``)."""
    terms = []

    def walk(parent):
        for node in parent:
            if not isinstance(node.tag, str):
                continue
            if (node.tag.lower() not in ('script', 'style', 'title')
                    and 't-js' not in node.attrib
                    and not (node.tag == 'attribute'
                             and node.get('name') not in VIEW_ATTRS)
                    and node.get('t-translation', '').strip() != 'off'):
                terms.append(node.text)
                component = (node.tag[0].isupper()
                             or 't-component' in node.attrib
                             or 't-set-slot' in node.attrib)
                terms.extend(
                    value for key, value in node.attrib.items()
                    if (key.endswith('.translate') if component
                        else key in OWL_ATTRS))
                walk(node)
            terms.append(node.tail)

    walk(root)
    return [(term or '').strip() for term in terms]


# ---------------------------------------------------------------------------
# Terms of code
# ---------------------------------------------------------------------------

def python_terms(tree):
    """First argument of every ``_()`` and ``_lt()``, plain or attribute."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        name = getattr(node.func, 'attr', getattr(node.func, 'id', None))
        if name not in ('_', '_lt'):
            continue
        source = node.args[0]
        if isinstance(source, ast.Constant) and isinstance(source.value, str):
            yield source.value, None
        elif not isinstance(source, (ast.Name, ast.Attribute, ast.Subscript)):
            yield None, f"line {node.lineno}: _() needs one literal text"


JS_TOKEN = re.compile(
    r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*\''''
    r'''|`(?:\\.|[^`\\])*`|[\w$]+|[^\s\w]''', re.DOTALL)


def javascript_terms(text):
    tokens = [token for token in JS_TOKEN.findall(text)
              if not token.startswith(('//', '/*'))]
    for index, token in enumerate(tokens[:-2]):
        if token != '_t' or tokens[index + 1] != '(':
            continue
        term, rest = '', iter(tokens[index + 2:])
        for part in rest:
            if part[0] not in '"\'`' or '${' in part:
                break
            term += unescape(part[1:-1])
            if next(rest, '') != '+':
                break
        if term:
            yield term


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

# Position of the label among the positional arguments (default: first).
LABEL_POSITION = {
    'Selection': 1, 'Many2one': 1, 'One2many': 2, 'Many2many': 4,
    'Reference': 1, 'Many2oneReference': 0,
}


class FieldDef:
    def __init__(self, module, name, call):
        self.module, self.name, self.type = module, name, call.func.attr
        self.args = {}
        for keyword in call.keywords:
            try:
                self.args[keyword.arg] = ast.literal_eval(keyword.value)
            except ValueError:
                self.args[keyword.arg] = None if keyword.arg != 'translate' \
                    else True
        related = 'related' in self.args
        position = 0 if related else LABEL_POSITION.get(self.type, 0)
        for index, argument in enumerate(call.args):
            key = ('string' if index == position else
                   'selection' if self.type == 'Selection' and not index else
                   'comodel' if not index else None)
            if key:
                try:
                    self.args[key] = ast.literal_eval(argument)
                except ValueError:
                    pass


class Model:
    def __init__(self, name, module):
        self.name, self.origin = name, module
        self.description = EXTERNAL_MODELS.get(name)
        self.modules = []                   # that define or extend it
        self.fields = defaultdict(list)     # own definitions, in load order
        self.parents = []                   # (parent model, module)
        self.constraints = []               # (name, message, module)
        self.abstract = False


def read_models(trees):
    models = {}
    for module, tree in trees:
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef) or not any(
                    getattr(base, 'attr', '') in (
                        'Model', 'AbstractModel', 'TransientModel')
                    for base in node.bases):
                continue
            values = {
                stmt.targets[0].id: stmt.value for stmt in node.body
                if isinstance(stmt, ast.Assign)
                and isinstance(stmt.targets[0], ast.Name)}

            def literal(key, values=values):
                return key in values and ast.literal_eval(values[key]) or None
            inherit = literal('_inherit') or []
            if isinstance(inherit, str):
                inherit = [inherit]
            name = literal('_name') or inherit[0]
            if name not in models:
                external = name in inherit
                if external and name not in EXTERNAL_MODELS:
                    raise SourceError(
                        f"add {name} to EXTERNAL_MODELS (its _description)")
                models[name] = Model(name, None if external else module)
            model = models[name]
            model.modules.append(module)
            model.description = literal('_description') or model.description
            model.abstract |= node.bases[0].attr == 'AbstractModel'
            model.parents += [
                (parent, module) for parent in inherit if parent != name]
            for key, value in values.items():
                if not isinstance(value, ast.Call):
                    continue
                owner = getattr(getattr(value.func, 'value', None), 'id', '')
                if owner == 'fields':
                    model.fields[key].append(FieldDef(module, key, value))
                elif owner == 'models' and value.func.attr in (
                        'Constraint', 'UniqueIndex') and len(value.args) > 1:
                    table = literal('_table') or name.replace('.', '_')
                    model.constraints.append((
                        table + key, ast.literal_eval(value.args[1]), module))
    return models


def field_definitions(models, model, name):
    """Definitions of a field, those of its mixins first."""
    found = []
    for parent, _module in reversed(model.parents):
        if parent in models:
            found += field_definitions(models, models[parent], name)
    return found + model.fields.get(name, [])


def field_text(models, model, name, attribute):
    """Label ('string') or help of a field, through related fields."""
    definitions = field_definitions(models, model, name)
    args = {}
    for definition in definitions:
        args.update(definition.args)
    if args.get(attribute) or attribute in args and args[attribute] is None:
        return args.get(attribute)
    if args.get('related'):
        target = model
        *path, last = args['related'].split('.')
        for step in path:
            comodel = EXTERNAL_RELATIONS.get((target.name, step))
            for definition in field_definitions(models, target, step):
                comodel = definition.args.get('comodel', comodel)
                if 'related' in definition.args and not comodel:
                    comodel = related_comodel(models, target, definition)
            target = models.get(comodel)
            if target is None:
                raise SourceError(
                    f"add the relation {step} of {model.name}.{name} to "
                    f"EXTERNAL_RELATIONS")
        if field_definitions(models, target, last):
            return field_text(models, target, last, attribute)
        if (target.name, last) not in EXTERNAL_FIELDS:
            raise SourceError(f"add {target.name}.{last} to EXTERNAL_FIELDS")
        return EXTERNAL_FIELDS[target.name, last][attribute == 'help']
    if attribute == 'help':
        return None
    return re.sub(r'_ids?$', '', name).replace('_', ' ').title()


def related_comodel(models, model, definition):
    comodel = None
    for step in definition.args['related'].split('.'):
        for found in field_definitions(models, model, step):
            comodel = found.args.get('comodel') or (
                'related' in found.args
                and related_comodel(models, model, found)) or comodel
        model = models.get(comodel)
    return comodel


def model_terms(models):
    """Yields (module, reference, text) of what Odoo reflects from models."""
    def field_terms(model, name, label, help_text, modules):
        for module in modules:
            xmlid = f"{module}.field_{model.name.replace('.', '_')}__{name}"
            yield (module, f"model:ir.model.fields,field_description:{xmlid}",
                   label)
            if help_text:
                yield module, f"model:ir.model.fields,help:{xmlid}", help_text

    def all_names(model):
        names = dict.fromkeys(model.fields)
        for parent, _module in model.parents:
            if parent in models:
                names.update(all_names(models[parent]))
        return names

    for model in models.values():
        table = model.name.replace('.', '_')
        for module in dict.fromkeys(model.modules):
            yield (module, f"model:ir.model,name:{module}.model_{table}",
                   model.description or model.name)
        for name, message, module in model.constraints:
            yield (module, "model:ir.model.constraint,message:"
                   f"{module}.constraint_{name}", message)

        standard = dict(BASE_FIELDS)
        if model.origin:
            for parent, _module in model.parents:
                standard.update(EXTERNAL_MIXINS.get(parent, {}))
                if parent not in models and parent not in EXTERNAL_MIXINS:
                    raise SourceError(f"add {parent} to EXTERNAL_MIXINS")
            if not model.abstract:
                standard.update(LOG_FIELDS)
        own = all_names(model)
        for name, (label, help_text) in standard.items():
            if name in own:
                continue
            # Every extension re-exports what comes from the model "base".
            modules = (dict.fromkeys(model.modules) if name in BASE_FIELDS
                       else [model.origin])
            yield from field_terms(model, name, label, help_text, modules)

        for name in own:
            modules = dict.fromkeys(
                definition.module for definition in model.fields.get(name, ()))
            for parent, module in model.parents:
                if parent in models and name in all_names(models[parent]):
                    modules.setdefault(module)
            yield from field_terms(
                model, name, field_text(models, model, name, 'string'),
                field_text(models, model, name, 'help'), modules)
            labels = {}
            for definition in field_definitions(models, model, name):
                if definition.args.get('related'):
                    break
                if definition.args.get('selection'):
                    labels = {}
                for value, *label in (definition.args.get('selection') or []) \
                        + (definition.args.get('selection_add') or []):
                    if label:
                        labels[value] = (label[0], definition.module)
            for value, (label, module) in labels.items():
                xvalue = re.sub(r'[. ]', '_', value).lower()
                yield (module, "model:ir.model.fields.selection,name:"
                       f"{module}.selection__{table}__{name}__{xvalue}", label)


# ---------------------------------------------------------------------------
# Data files
# ---------------------------------------------------------------------------

def data_terms(addon, path, models, action_names):
    def xmlid(value):
        return value if '.' in value else f'{addon}.{value}'

    def view(identifier, nodes):
        nodes = [n for n in nodes if isinstance(n.tag, str)]
        root = nodes[0]
        if len(nodes) > 1:
            root = ET.Element('data')
            root.extend(nodes)
        for term in markup_terms(root):
            yield (addon, "model_terms:ir.ui.view,arch_db:"
                   f"{xmlid(identifier)}", term.replace('%%', '%'))

    for node in parse_xml(path).iter():
        if node.tag == 'template':
            yield from view(node.get('id'), [node])
        elif node.tag == 'menuitem':
            name = node.get('name') or action_names.get(
                xmlid(node.get('action', '')))
            if name:
                yield (addon, "model:ir.ui.menu,name:"
                       f"{xmlid(node.get('id'))}", name)
        elif node.tag == 'record':
            model, identifier = node.get('model'), node.get('id')
            if model in models and models[model].origin:
                translated = {
                    name: '' for name, found in models[model].fields.items()
                    if any(d.args.get('translate') for d in found)}
            elif model in RECORD_FIELDS:
                translated = RECORD_FIELDS[model]
            else:
                raise SourceError(f"{path.name}: add {model} to RECORD_FIELDS")
            for field in node.iter('field'):
                name = field.get('name')
                if model == 'ir.ui.view' and name == 'arch':
                    yield from view(identifier, list(field))
                    continue
                if name not in translated:
                    continue
                if translated[name] == 'terms':
                    root = ET.Element('div')
                    root.text = field.text
                    root.extend(field)
                    values, prefix = markup_terms(root, html=True), 'model_terms'
                elif field.get('eval'):
                    try:
                        values = [ast.literal_eval(field.get('eval'))]
                    except ValueError:
                        values = []
                    prefix = 'model'
                else:
                    values, prefix = [field.text or ''], 'model'
                target, record = model, xmlid(identifier)
                if model == 'product.product':
                    # The text lives on the template Odoo creates with it.
                    target, record = 'product.template', record + '_product_template'
                for value in values:
                    if isinstance(value, str):
                        yield addon, f"{prefix}:{target},{name}:{record}", value


# ---------------------------------------------------------------------------
# Putting it together
# ---------------------------------------------------------------------------

def collect(root):
    """({addon: {msgid: Entry}}, [problems])"""
    catalogs = {addon: {} for addon in ADDONS}
    problems = []

    def add(addon, ref, term, kind=None):
        # The export strips the term it writes for records, and for code
        # looks the literal up as it stands.
        if has_letters(term):
            catalogs[addon].setdefault(
                term.strip(), Entry(term.strip())).add(addon, ref, kind)

    trees, manifests, action_names = [], {}, {}
    for addon in ADDONS:
        base = root / 'custom_addons' / addon
        manifests[addon] = ast.literal_eval(
            (base / '__manifest__.py').read_text(encoding='utf-8'))
        for path in sorted(base.rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            shown = path.relative_to(base.parent).as_posix()
            if path.parent.name == 'models':
                trees.append((addon, tree))
            for term, problem in python_terms(tree):
                if problem:
                    problems.append(f"{shown} {problem}")
                elif term != term.strip():
                    problems.append(f"{shown}: space around {term!r}")
                else:
                    add(addon, f'code:addons/{shown}:0', term, 'odoo-python')
        for path in sorted((base / 'static' / 'src').rglob('*')):
            shown = path.relative_to(base.parent).as_posix()
            terms = []
            if path.suffix == '.js':
                terms = javascript_terms(path.read_text(encoding='utf-8'))
            elif path.suffix == '.xml':
                terms = owl_terms(parse_xml(path))
            for term in terms:
                add(addon, f'code:addons/{shown}:0', term, 'odoo-javascript')

    models = read_models(trees)
    for addon, ref, term in model_terms(models):
        add(addon, ref, term)

    files = [(addon, root / 'custom_addons' / addon / name)
             for addon in ADDONS for key in ('data', 'demo')
             for name in manifests[addon].get(key, ()) if name.endswith('.xml')]
    for addon, path in files:
        for node in parse_xml(path).iter('record'):
            if node.get('model', '').startswith('ir.actions.'):
                for field in node.iter('field'):
                    if field.get('name') == 'name':
                        action_names[f"{addon}.{node.get('id')}"] = field.text
    for addon, path in files:
        for module, ref, term in data_terms(addon, path, models, action_names):
            add(module, ref, term)
    return catalogs, problems


PLACEHOLDER = re.compile(
    r'%(?:\((\w+)\))?[-+ #0]*\d*(?:\.\d+)?[a-zA-Z%]|\{\{\d+\}\}|\{\w*\}')


def shape(text, formatted):
    """What a translation has to keep: placeholders, and tags with their
    attributes except the ones that are read (title, aria-label...)."""
    words = '|'.join(sorted(VIEW_ATTRS))
    found = Counter(
        re.sub(rf' ({words})="[^"]*"', r' \1', tag)
        for tag in re.findall(r'</?[a-zA-Z][^<>]*>', text))
    if formatted:
        found.update(m[0] for m in PLACEHOLDER.finditer(text))
    return found


def is_markup(text):
    try:
        parse_xml(f'<div>{text}</div>')
    except ET.ParseError:
        return False
    return True


def mismatch(entry):
    """How the translation of an entry differs from its source, or ''."""
    source, target = entry.msgid, entry.msgstr
    # Python formats a code term as soon as it has arguments; a lone "%" in
    # any other text ("Margin (%)") is only a percent sign.
    formatted = bool(re.search(r'%(\(\w+\))?[.\d]*[sdf]|%%|\{\w*\}', source))
    if not formatted and entry.kinds and re.search(r'%[(sdf]', target):
        formatted = True
    expected, actual = shape(source, formatted), shape(target, formatted)
    if expected != actual:
        return (f"missing {sorted((expected - actual).elements())}, "
                f"unexpected {sorted((actual - expected).elements())}")
    if any(ref.startswith('model_terms:') for ref in entry.refs) \
            and is_markup(source) and not is_markup(target):
        return "not valid markup (write & as &amp; here)"
    if any('print_report_name' in ref for ref in entry.refs):
        try:        # a Python expression, evaluated for the file name
            compile(target, 'print_report_name', 'eval')
        except SyntaxError as error:
            return f"not an expression: {error}"
    return ''


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--update', action='store_true',
                        help="rewrite the .po files from the source first")
    parser.add_argument('--root', type=Path, default=ROOT)
    options = parser.parse_args()
    try:
        catalogs, problems = collect(options.root)
    except SourceError as error:
        print(f"scripts/check_translations.py needs an update: {error}")
        return 1
    failed = False
    for addon, wanted in catalogs.items():
        path = options.root / 'custom_addons' / addon / 'i18n' / f'{LANG}.po'
        header, present, errors = read_po(path)
        if options.update:
            for msgid, entry in wanted.items():
                if msgid in present:
                    entry.msgstr = present[msgid].msgstr
                    entry.notes = present[msgid].notes
                    entry.flags = present[msgid].flags
            write_po(path, header, wanted)
            header, present, errors = read_po(path)
        obsolete = sorted(set(present) - set(wanted))
        missing = sorted(set(wanted) - set(present))
        empty = sorted(term for term in wanted
                       if term in present and not present[term].msgstr)
        for term, entry in sorted(wanted.items()):
            found = present.get(term)
            if not found or not found.msgstr:
                continue
            unknown = (entry.refs - found.refs) | (entry.kinds - found.kinds)
            if unknown:
                errors.append(f"{term!r} lacks {', '.join(sorted(unknown))}")
            if 'fuzzy' in found.flags:
                errors.append(f"{term!r} is marked fuzzy")
            difference = mismatch(found)
            if difference:
                errors.append(f"{term!r}: {difference}")
        print(f"{addon}: {len(wanted)} terms, {len(missing)} missing, "
              f"{len(empty)} empty, {len(obsolete)} obsolete, "
              f"{len(errors)} errors")
        for label, terms in (('missing', missing), ('empty', empty),
                             ('obsolete', obsolete), ('error', errors)):
            for term in terms:
                print(f"  {label}: {term if label == 'error' else repr(term)}")
        failed |= bool(missing or empty or errors)
    for problem in problems:
        print(f"source: {problem}")
    return int(failed or bool(problems))


if __name__ == '__main__':
    sys.exit(main())
