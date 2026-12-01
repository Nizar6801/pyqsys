import ast
import importlib
import operator
import traceback
from pyqsys.pqs_discipline import discipline
from pyqsys.pqs_distribution import distribution
#from pyqsys.pqs_queue_system import queue_system 
from pyqsys.pqs_queue_network import queue_network
from pyqsys.node.pqs_sub_queue_network import sub_network


import os
from os import listdir
from os.path import isfile, join
import pyqsys.node
import inspect


class ParserException(Exception):
    '''Exception raised when something wrong happened in a pqs file.
    '''

    def __init__(self, context, line, message, cause=None):
        self.filename = '<inline>'
        self.line = line
        sourcecode = context.sourcecode
        sc_start = max(0, line - 2)
        sc_stop = min(len(sourcecode), line + 3)
        sc = ['...']
        for x in range(sc_start, sc_stop):
            if x == line:
                sc += ['>> %4d:%s' % (line + 1, sourcecode[line][1])]
            else:
                sc += ['   %4d:%s' % (x + 1, sourcecode[x][1])]
        sc += ['...']
        sc = '\n'.join(sc)

        message = 'Parser: File "%s", line %d:\n%s\n%s' % (
            self.filename, self.line + 1, sc, message)
        if cause:
            message += '\n' + ''.join(traceback.format_tb(cause))

        super(ParserException, self).__init__(message)

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval(text):
    """Evaluate a value written in a .pqs file WITHOUT executing code.

    Accepted: numbers, strings, True/False/None, tuples ("0.6, 0.4"), lists, dicts,
    and + - * / arithmetic on numbers (e.g. "1/2", "-3"). Anything else (names,
    calls, attribute access, comprehensions, ...) raises ValueError.

    This replaces eval(), which let a .pqs file run arbitrary Python code (issue S1).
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


class parse_node():
    def __init__(self, ctx, line, name, level):
        self.level = level
        #: Associated parser
        self.ctx = ctx
        #: Line of the rule
        self.line = line
        #: Name of the rule
        self.name = name
        #: Properties associated to the rule
        self.properties = {}
        #: Id given to the rule
        self.id = None
        #: the node instance
        self.instance = None 
        # the instance name of the dynamic class node
        self.arguments = None
        # the dynamic class instance
        self.instance_class = None

        if level == 0:
            self._detect_selectors()
        else:
            self._forbid_selectors()     

    def _forbid_selectors(self):
        c = self.name[0]
        if c == '<' or c == '[':
            print('Selectors rules are allowed only at the first level')

    def _detect_selectors(self):
        c = self.name[0]
        if c == '<':
            self._build_rule()
        # elif c == '[':
        #     self._build_template()
        else:
            if self.ctx.root is not None:
                print('Only one root object is allowed')
            self.ctx.root = self 
    
    def _build_rule(self):
        name = self.name
        print('Builder: build rule for %s' % name)
        if name[0] != '<' or name[-1] != '>':
            print('Invalid node (must be inside <>)')

        name = name[1:-1]       
        crule = None
        # We assume that we have only one Node name : 
        # e.g:  <instance_Name@Node_Type> 
        # if the @ is not present it means that the object is for the interconexions of nodes

        if '@@' in name:
            instance,nothing,baseclasses = name.split('@',2)
            # save the name in the dynamic classes dict.
            self.ctx.dynamic_class[instance] = baseclasses
            crule = instance 
            # add some logic hier
        elif '@' in name:
            instance, baseclasses = name.split('@', 1)
            # save the name in the dynamic classes dict.
            self.ctx.dynamic_instance[instance] = baseclasses
            crule = instance 
        else:
            crule = name

        self.ctx.rules.append((crule, self)) 

    def precompile(self):
        for x in self.properties.values():
            x.precompile()


class parse_node_property():
    def __init__(self, ctx, line, name, value):
        #: Associated parser
        self.ctx = ctx
        #: Line of the rule
        self.line = line
        #: Name of the rule
        self.name = name
        #: Value of the property
        self.value = value  
        #: Compiled value
        self.co_value = None 

    def precompile(self):
        name = self.name
        value = self.value

        try:
            self.co_value = safe_eval(value)
        except ValueError as e:
            raise ParserException(self.ctx, self.line, str(e)) from None

class Parser():

    CLASS_RANGE = list(range(ord('A'), ord('Z') + 1))

    def __init__(self, **kwargs):
        self.rules = []
        self.network=[]
        self.dynamic_instance = {}
        self.dynamic_class = {}

        content=kwargs.get('content', None)
        if content is None:
            raise ValueError('No content passed')
        self.parse(content)

    def strip_comments(self, lines):
        '''Remove all comments from all lines in-place.
           Comments need to be on a single line and not at the end of a line.
           i.e. a comment line's first non-whitespace character must be a #.
        '''
        # extract directives
        for ln, line in lines[:]:
            stripped = line.strip()
            if stripped[:1] == '#':
                lines.remove((ln, line))
            if not stripped:
                lines.remove((ln, line))

    def parse(self, content):
        '''Parse the contents of a Parser file and return a list
        of root objects.
        '''
         # Read and parse the lines of the file
        lines = content.splitlines()
        if not lines:
            return
        num_lines = len(lines)
        lines = list(zip(list(range(num_lines)), lines))
        
        self.sourcecode = lines[:]

        # Strip all comments
        self.strip_comments(lines)

        # Get object from the first level
        objects, remaining_lines = self.parse_level(0, lines )

        # Precompile rules tree
        for rule in objects:
            rule.precompile()

        # After parsing, there should be no remaining lines
        # or there's an error we did not catch earlier.
        if remaining_lines:
            ln, content = remaining_lines[0]
            raise ParserException(self, ln, 'Invalid data (not parsed)')

    def parse_level(self, level, lines, spaces=0):
        
        indent = spaces * level if spaces > 0 else 0    

        objects = []

        current_object = None
        current_property = None
        current_propobject = None     

        i = 0
        while i < len(lines):
            line = lines[i]
            ln, content = line

            if line == 9:
                pass

            # Get the number of space
            tmp = content.lstrip(' \t')

            # Replace any tab with 4 spaces
            tmp = content[:len(content) - len(tmp)]
            tmp = tmp.replace('\t', '    ')

            # first indent designates the indentation
            if spaces == 0:
                spaces = len(tmp)

            count = len(tmp)

            if spaces > 0 and count % spaces != 0:
                raise ParserException(self, ln,
                                      'Invalid indentation, '
                                      'must be a multiple of '
                                      '%s spaces' % spaces)
            
            content = content.strip()
            rlevel = count // spaces if spaces > 0 else 0

            # log Nizar
            print("      count:",count,"indent:", indent, "spaces:", spaces)

            # Now we are ready to start:
            
            # Level finished
            if count < indent:
                return objects, lines[i - 1:]
            
            # Current level, create an object
            elif count == indent:
                x = content.split(':', 1)
                if x[0] :
                    name = x[0].rstrip()
                    
                    current_object = parse_node(self, ln, name, rlevel)
                    current_property = None
                    objects.append(current_object)
                    print("Object :", name)

                elif not x[0]:
                    raise ParserException(self, ln, 'Identifier missing')
                else:
                    pass

                if (len(x) == 2 and len(x[1]) and
                        not x[1].lstrip().startswith('#')):
                    raise ParserException(self, ln,
                                          'Invalid data after declaration')

            # Next level, is it a property or an object ?
            elif count == indent + spaces:
                x = content.split(':', 1)

                if not x[0]:
                    raise ParserException(self, ln, 'Identifier missing')

                current_property = None
                name = x[0].rstrip()
                
                
                if ord(name[0]) in Parser.CLASS_RANGE:
                    _objects, _lines = self.parse_level(
                        level + 1, lines[i:], spaces)
                    current_object.children = _objects
                    lines = _lines
                    i = 0
                
                # It's a property
                else:
                    if len(x) == 1:
                        raise ParserException(self, ln, 'Syntax error')    
                                
                    value = x[1].strip()
                    if name == 'id':
                        if len(value) <= 0:
                            raise ParserException(self, ln, 'Empty id')
                        
                        try:
                            current_object.id = safe_eval(value)
                        except ValueError as e:
                            raise ParserException(self, ln, str(e)) from None

                    elif len(value):
                        current_object.properties[name] = parse_node_property(self, ln, name, value)
                    else:
                        current_property = name
                        current_propobject = None

                    print("Object :", current_object.name, "Property Name:", name, "Property value:", value  )


            # Two more levels?
            elif count == indent + 2 * spaces:
                # only when 
                is_a_node_instance = False
                for key in current_object.ctx.dynamic_instance.keys():
                    if key in current_object.name:
                        is_a_node_instance = True
                        break
                if is_a_node_instance :
                    raise ParserException(self, ln, 'Indentation error')

                elif current_propobject is None:
                    current_propobject = parse_node_property(self, ln, current_propobject, content)
                    current_object.properties[current_property] = current_propobject
                else:
                    current_propobject.value += '\n' + content
                

            else:
                pass

            i += 1
        if current_property != None and current_propobject == None:
            raise ParserException(self, ln, 'Property value missing')
        return objects, []

# --- user-defined node classes: <Name@@Sub_network> ---------------------------
# A .pqs file may only extend these base classes with "@@".
_EXTENDABLE_BASES = {"sub_network": sub_network}


def _class_get_metrics(self, name):
    return self.get_queue_by_name(name).get_metrics()


def _make_node_class(class_name, base, instance_list, node_list, new_instance):
    """Build a user-defined node class from data (no generated source code, no exec).

    instance_list: [(member_name, node_type, constructor_arguments)]
    node_list:     [(node_type, member_name, destination)], destination being None,
                   a member name, or a list of member names
    new_instance:  callable(node_type, arguments) -> node instance
    """
    def constructor(self, name):
        base.__init__(self, name)
        members = {member: new_instance(node_type, dict(arguments))
                   for member, node_type, arguments in instance_list}
        for node_type, member, destination in node_list:
            add = getattr(self, "add_" + node_type)
            if destination is None:
                add(members[member])
            elif isinstance(destination, list):
                add(members[member], [members[d] for d in destination])
            else:
                add(members[member], members[destination])

    return type(class_name, (base,), {"__init__": constructor,
                                      "get_metrics": _class_get_metrics})


class builder():
    def __init__ (self, parser_res, q_sys):

        self.parser_result = parser_res
        self.queue_network = q_sys

        # classes defined in the .pqs file with "@@", by lower-case name
        self.user_classes = {}

        self.modules = self._get_all_modules()
        # {
        #     "Generator": "pyqsys.node.pqs_generator",
        #     "Queue":"pyqsys.node.pqs_queue"
        # }

        self.global_idmap={}
        self.global_idmap['FIFO'] = discipline.FIFO
        self.global_idmap['FILO'] = discipline.FILO
        self.global_idmap['SIRO'] = discipline.SIRO
        self.global_idmap['SPT'] = discipline.SPT
        self.global_idmap['BIFS'] = discipline.BIFS
        self.global_idmap['PS'] = discipline.PS

        self.global_idmap['M'] = distribution.M
        self.global_idmap['Ek'] = distribution.Ek
        self.global_idmap['G'] = distribution.G

    def _get_all_modules(self):
        mypath = os.path.dirname(pyqsys.node.__file__)
        onlyfiles = [f for f in listdir(mypath) if isfile(join(mypath, f))]

        modules = {}

        for x in onlyfiles :
            tab = x.split('.') 
            if tab[0][0] != '_' :
                monule_name = tab[0][4:]
                #print ("File name :", tab[0], "module name :", tab[0][4:])
                module = importlib.import_module("pyqsys.node."+tab[0])
                for name, obj in inspect.getmembers(module):
                    if name[0]!='_' and inspect.isclass(obj) and obj.__module__.split(".")[-1] == tab[0]:
                        modules[name] = obj.__module__
                
        return modules
        
    def get_node_by_id(self, id):
        for x in self.parser_result.rules:
            if x[1].id == id:
                return x[1]
        else:
            return None

    def instantiate(self, class_name, arguments):
        """Create a node from its type name: a built-in node class (pyqsys.node)
        or a class defined in the .pqs file with "@@". Never evaluates the name."""
        key = class_name.lower()
        if key in self.modules:
            module = importlib.import_module(self.modules[key])
            return getattr(module, key)(**arguments)
        if key in self.user_classes:
            return self.user_classes[key](arguments["name"])
        raise ValueError("Unknown node type '%s'" % class_name)

    def build_network(self,network, node, do_add=True):
        # adding links between nodes
        list_dict_param =[]
        dict_param ={}
        for c in node[1].children:
            print ("\t\t add node:",c.name)
            #cmd = "self.queue_system" .add_"+self.parser_result.dynamic_instance[c.name].lower()+"(__PARAM__)"
            for i in self.parser_result.rules:
                if i[0] ==  c.name :
                    if do_add: 
                        dict_param["node"] = i[1].instance
                    else:
                        dict_param["node"] = i[0]
                    break
            else:
                raise ParserException(c.ctx, c.line, "Undefined node :"+ c.name)
                
            for d,v in c.properties.items():
                print ("\t\t\t ",d," id:", v.value)
                # LANG_00001 --handle a list of value
                try:
                    destination_list = safe_eval(v.value)
                except ValueError as e:
                    raise ParserException(v.ctx, v.line, str(e)) from None
                if (type(destination_list)==tuple and len( destination_list ) == 1 ) or  type(destination_list) != tuple :
                    if v.value != "None":

                        destination_node=  self.get_node_by_id(destination_list)

                        if do_add:                            
                            if destination_node == None:
                                raise ParserException(v.ctx, v.line, "Undefined node id :"+ v.value)
                            
                            print ("\t\t\t\t id= ",v.value, "-->", destination_node.instance if destination_node != None else None )
                            dict_param[d] = destination_node.instance if destination_node != None else None
                        else:
                            dict_param[d]= destination_node
                    else:
                        dict_param[d] = None
                else:
                    queue_list=[]
                    for dest in destination_list:
                        if dest != None:
                            destination_node=  self.get_node_by_id(dest)

                            if do_add:                                
                                if destination_node == None:
                                    raise ParserException(v.ctx, v.line, "Undefined node id :"+ v.value)

                                queue_list.append(destination_node.instance if destination_node != None else None)
                            else:
                                queue_list.append(destination_node)
                        else:
                            queue_list.append(None)
                    dict_param[d] = queue_list
            if do_add :
                if  self.parser_result.dynamic_instance[c.name] in self.parser_result.dynamic_class:
                    sub_class =  self.parser_result.dynamic_class[self.parser_result.dynamic_instance[c.name]].lower()   
                else:
                    sub_class =  self.parser_result.dynamic_instance[c.name].lower()

                cmd2 = getattr(network, "add_"+sub_class)
                cmd2(**dict_param) 
            else:
                list_dict_param.append(dict_param)
                dict_param={}

        if not do_add : 
            return list_dict_param

    def build_node(self, node, do_instantion=True):
        # adding nodes to the queue_network
        dict_param = {}
        for y ,z in node[1].properties.items():
            value =None
            
            if type(z.co_value) != dict and type(z.co_value) != list:
                base = self.global_idmap.get(z.co_value)
                if base is None:
                    value = z.co_value
                else:
                    value = base
            else:
                    value = z.co_value                    

            print("\t\t property ",y, "=" ,value )
            
            dict_param[y] = value
        
        print("\t\t\t parameter list=", dict_param)
        if do_instantion : 
            node[1].instance = self.instantiate(self.parser_result.dynamic_instance[node[0]], dict_param)
        else:
            return dict_param

    def build_node_class(self, node):
        class_node = {}
        for x in self.parser_result.rules:
            if x[0] ==   node[0] : #new_class:
                for class_member in x[1].children:
                    dict_param = {}
                    for rule in class_member.ctx.rules:
                        if rule[0] == class_member.name:
                            rule[1].arguments = self.build_node(rule, False)
                            class_node[rule[0]]= rule[1]
                        else:
                            # not a member of the class
                            pass
            else:
                #it is not a class rule
                pass
        links= self.build_network(None, node, do_add=False)
        pass
        # need to check here if class_node and links are not empty

        ## List of instances to be created
        instance_list=[]
        for key, value in class_node.items():
            instance = key, value.ctx.dynamic_instance[key].lower(), value.arguments
            instance_list.append(instance)
            value.instance_name = key


        ## list of nodes and link to be added in the sub_network
        node_list=[]
        for x in links:
            node_destination=[]
            node_destination.append(class_node[x["node"]].ctx.dynamic_instance[x["node"]].lower())
            node_destination.append(x["node"])
            if x["destination"] == None:
                node_destination.append(None)
            elif type(x["destination"]) == list:
                destination_list=[]
                for y in x["destination"]:
                    destination_list.append(y.instance_name)
                node_destination.append(destination_list)
            else:
                node_destination.append(x["destination"].instance_name)

            node_list.append(node_destination)
        
        base_name = node[1].ctx.dynamic_class[node[0]]
        base = _EXTENDABLE_BASES.get(base_name.lower())
        if base is None:
            raise ParserException(node[1].ctx, node[1].line,
                                  "'%s' cannot be extended with @@ (allowed: %s)"
                                  % (base_name, ", ".join(_EXTENDABLE_BASES)))

        self.user_classes[node[0].lower()] = _make_node_class(
            node[0].lower(), base, instance_list, node_list, self.instantiate)

    def build(self):
        node = False
        
        # for new_class, sub_class in self.parser_result.dynamic_class.items():
        #     print("----- Processing ------:", new_class[0])
        #     
        # 
        #       for x in self.parser_result.rules:
        #         if x[0] == new_class:
        #             for class_member in x[1].children:
        #                 dict_param = {}
        #                 for rule in class_member.ctx.rules:
        #                     if rule[0] == class_member.name:
        #                         for y ,z in rule[1].properties.items():
        #                             value =None
                                    
        #                             if type(z.co_value) != dict and type(z.co_value) != list:
        #                                 base = self.global_idmap.get(z.co_value)
        #                                 if base is None:
        #                                     value = z.co_value
        #                                 else:
        #                                     value = base
        #                             else:
        #                                     value = z.co_value                    

        #                             print("\t\t property ",y, "=" ,value )
                                    
        #                             dict_param[y] = value
                                
        #                         print("\t\t\t parameter list=", dict_param)

        #                         x[1].instance = self.instantiate(self.parser_result.dynamic_instance[x[0]], dict_param)
        #                     else:
        #                         # not a member of the class
        #                         pass
        #         else:
        #             #it is not a class rule
        #             pass
        

        # build the dynamic classes
        for x in self.parser_result.rules:
            print("----- Processing ------:", x[0])
            if x[0] in self.parser_result.dynamic_class: 
                self.build_node_class(x)
            else:
                pass

        # build the node instances
        for x in self.parser_result.rules:
            print("----- Processing ------:", x[0])
            if  x[0] in self.parser_result.dynamic_instance and \
                x[0] not in self.parser_result.dynamic_class : # and \
                # self.parser_result.dynamic_instance[x[0]] not in self.parser_result.dynamic_class : # not an instance of a customer class
                print("\t instantiate :",x[0] , 'from:',self.parser_result.dynamic_instance[x[0]] )
                node = True
            else:
                print("\t Node interconnection:",x[0])
                node = False
                pass            
            if node :
                self.build_node(x)
                
                # # adding nodes to the queue_network
                # dict_param = {}
                # for y ,z in x[1].properties.items():
                #     value =None
                    
                #     if type(z.co_value) != dict and type(z.co_value) != list:
                #         base = self.global_idmap.get(z.co_value)
                #         if base is None:
                #             value = z.co_value
                #         else:
                #             value = base
                #     else:
                #             value = z.co_value                    

                #     print("\t\t property ",y, "=" ,value )
                    
                #     dict_param[y] = value
                
                # print("\t\t\t parameter list=", dict_param)

                # x[1].instance = self.instantiate(self.parser_result.dynamic_instance[x[0]], dict_param)

        # create the queue network
        for x in self.parser_result.rules:
            print("----- Processing ------:", x[0])
            if x[0] in self.parser_result.dynamic_instance: 
                pass
            else:
                self.build_network(self.queue_network, x)
                # # adding links between nodes
                # dict_param ={}
                # for c in x[1].children:
                #     print ("\t\t add node:",c.name)
                #     #cmd = "self.queue_system" .add_"+self.parser_result.dynamic_instance[c.name].lower()+"(__PARAM__)"
                #     for i in self.parser_result.rules:
                #         if i[0] ==  c.name :
                #             dict_param["node"] = i[1].instance
                #             break
                #     else:
                #         raise ParserException(c.ctx, c.line, "Undefined node :"+ c.name)
                        
                #     for d,v in c.properties.items():
                #         print ("\t\t\t ",d," id:", v.value)
                #         # LANG_00001 --handle a list of value
                #         destination_list = eval(compile(v.value, '', 'eval'))
                #         if (type(destination_list)==tuple and len( destination_list ) == 1 ) or  type(destination_list) != tuple :
                #             if v.value != "None":
                #                 destination_node=  self.get_node_by_id(destination_list)
                                
                #                 if destination_node == None:
                #                     raise ParserException(v.ctx, v.line, "Undefined node id :"+ v.value)
                                
                #                 print ("\t\t\t\t id= ",v.value, "-->", destination_node.instance if destination_node != None else None )
                #                 dict_param[d] = destination_node.instance if destination_node != None else None
                #             else:
                #                 dict_param[d] = None
                #         else:
                #             queue_list=[]
                #             for dest in destination_list:
                #                 if dest != None:
                #                     destination_node=  self.get_node_by_id(dest)
                                    
                #                     if destination_node == None:
                #                         raise ParserException(v.ctx, v.line, "Undefined node id :"+ v.value)

                #                     queue_list.append(destination_node.instance if destination_node != None else None)
                #                 else:
                #                     queue_list.append(None)
                #             dict_param[d] =   queue_list  
                #             pass                       

                    

                #     cmd2 = getattr(self.queue_network, "add_"+self.parser_result.dynamic_instance[c.name].lower())
                #     cmd2(**dict_param) 




