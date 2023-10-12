import importlib
from pyqsys.pqs_discipline import discipline
from pyqsys.pqs_distribution import distribution
from pyqsys.pqs_queue_system import queue_system 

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
        #: Id given to the rule
        self.instance = None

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

        if '@' in name:
            instance, baseclasses = name.split('@', 1)

            # save the name in the dynamic classes dict.
            self.ctx.dynamic_classes[instance] = baseclasses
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

        self.co_value = eval(compile(value, '', 'eval'))

class Parser():

    CLASS_RANGE = list(range(ord('A'), ord('Z') + 1))

    def __init__(self, **kwargs):
        self.rules = []
        self.network=[]
        self.dynamic_classes = {}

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


    def parse_level(self, level, lines, spaces=0):
        
        indent = spaces * level if spaces > 0 else 0    

        objects = []

        current_object = None
        current_property = None     

        i = 0
        while i < len(lines):
            line = lines[i]
            ln, content = line
            # Get the number of space
            tmp = content.lstrip(' \t')

            # Replace any tab with 4 spaces
            tmp = content[:len(content) - len(tmp)]
            tmp = tmp.replace('\t', '    ')

            # first indent designates the indentation
            if spaces == 0:
                spaces = len(tmp)

            count = len(tmp)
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

                else:
                    print("error in line:", ln, "-->",content )
                pass

            # Next level, is it a property or an object ?
            elif count == indent + spaces:
                x = content.split(':', 1)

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
                    value = x[1].strip()
                    if name == 'id':
                        current_object.id = value
                    elif len(value):
                        current_object.properties[name] = parse_node_property(self, ln, name, value)
                    else:
                        current_property = name
                        current_propobject = None

                    print("Object :", current_object.name, "Property Name:", name, "Property value:", value  )


            # Two more levels?
            elif count == indent + 2 * spaces:
                if current_propobject is None:
                    current_propobject = parse_node_property(self, ln, current_propobject, content)
                    current_object.properties[current_property] = current_propobject
                else:
                    current_propobject.value += '\n' + content
                

            else:
                pass

            i += 1
        return objects, []




class builder():   
    def __init__ (self, parser_res, q_sys):

        self.parser_result = parser_res
        self.queue_system = q_sys

        self.modules = {
            "Generator": "pyqsys.pqs_generator",
            "Queue":"pyqsys.pqs_queue"
        }

        self.global_idmap={}
        self.global_idmap['FIFO'] = discipline.FIFO
        self.global_idmap['FILO'] = discipline.FIFO
        self.global_idmap['SIRO'] = discipline.SIRO
        self.global_idmap['SPT'] = discipline.SPT
        self.global_idmap['BIFS'] = discipline.BIFS
        self.global_idmap['PS'] = discipline.PS

        self.global_idmap['M'] = distribution.M
        self.global_idmap['Ek'] = distribution.Ek

    def get_node_by_id(self, id):
        for x in self.parser_result.rules:
            if x[1].id == id:
                return x[1]
        else:
            return None

    def instantiate(self, class_name, arguments):
        module = importlib.import_module(self.modules[class_name])
        class_ = getattr(module, class_name.lower())
        instance = class_(**arguments) 
        return instance or None       

    def build(self):
        node = False
        for x in self.parser_result.rules:
            print("----- Processing ------:", x[0])
            if x[0] in self.parser_result.dynamic_classes:
                print("\t instantiate :",x[0] , 'from:',self.parser_result.dynamic_classes[x[0]] )
                node = True
            else:
                print("\t Node interconnection:",x[0])
                node = False
            
            if node :
                dict_param = {}
                for y ,z in x[1].properties.items():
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

                x[1].instance = self.instantiate(my_parser.dynamic_classes[x[0]], dict_param)
            else:
                dict_param ={}
                for c in x[1].children:
                    print ("\t\t add node:",c.name)
                    #cmd = "self.queue_system" .add_"+self.parser_result.dynamic_classes[c.name].lower()+"(__PARAM__)"
                    for i in self.parser_result.rules:
                        if i[0] ==  c.name :
                            dict_param["node"] = i[1].instance
                            break
                    else:
                        print("Unknown node")
                        return
                        
                    for d,v in c.properties.items():
                        print ("\t\t\t ",d," id:", v.value)
                        if v.value is not None:
                            destination_node=  self.get_node_by_id(v.value)
                            print ("\t\t\t\t id= ",v.value, "-->", destination_node.instance if destination_node != None else None )
                            dict_param[d] = destination_node.instance if destination_node != None else None
                    

                    cmd2 = getattr(self.queue_system, "add_"+self.parser_result.dynamic_classes[c.name].lower())
                    cmd2(**dict_param) 

                    print ("I'm here")

if __name__ == '__main__':
    kv = '''
<My_generator@Generator>:
    id: 1
    name: "source"
    generation_process: "M"
    distribution_param: { "scale": 1/2, "seed" :12345}

<My_queue@Queue>:
    id:2
    name: "queue1"
    server_capacity:1
    service_process: "M"
    distribution_param: { "scale": 1/4, "seed":24444}
    service_dicipline: "FIFO"
    stat_indicator: True

<Network>:
    My_generator:
        destination:2
    My_queue:
        destination:null
'''  
    qs = queue_system()
    my_parser = Parser( content= kv)
    my_builder = builder(my_parser, qs)
    my_builder.build()
    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)


    print("hello") 



