"""
```mermaid
flowchart LR
    A(Generator) --> B(MM1 Queue)
    B --> C( )
```
"""
from pyqsys.node.pqs_generator import Generator, Distribution
from pyqsys.node.pqs_queue import Queue
from pyqsys.pqs_queue_system import QueueSystem

# add_graph_row(queue_network, node, index):

class mermaid_graph ():
    def __init__(self, queue_network):
        self.queue_network = queue_network
        self.graph_table=[]
        self.index = 0 
        self.nodes={}
        self.branch=[]

    
    def get_node_by_name(self, queue_name):
        for x in self.queue_network:
            if x[1].queue_name == queue_name:   
                return x
        else:
            return None     

    def add_graph_row(self, node, destination, probability = 1):

        graph_row={}
        graph_row["type"]= node[0]
        graph_row["id"]= "Node_"+str(self.index)
        graph_row["name"] = node[1].queue_name 

        if destination == None:
            pass #return
        
        # Section End detection
        if node[0] == "SECTION" and self.branch.count(node[1].queue_name) + self.branch.count(node[1].queue_name+" End") > 1:
            graph_row["name"] = graph_row["name"]+" End"

        # Assign the node Id
        if graph_row["name"] not in self.nodes:
            graph_row["id"]= "Node_"+str(self.index)
            self.nodes[graph_row["name"]]= graph_row["id"]
            #self.index += 1
        else:
            graph_row["id"]= self.nodes[node[1].queue_name]

        # assign a destination end 
        if destination == None:
            graph_row["destination"] = " "
        else:
            x = self.get_node_by_name(destination.queue_name)
            if x != None and x[0]=="SECTION" :
            # for x in self.queue_network:
            #     if x[0]=="SECTION" and x[1].queue_name == destination.queue_name :
                section_number= self.branch.count(destination.queue_name)
                if section_number >= 1:
                    graph_row["destination"] = destination.queue_name+" End"
                else:
                    graph_row["destination"] =  destination.queue_name
                # break   
            else:
                graph_row["destination"] =  destination.queue_name
        
        # Assign a probability if <> 1
        graph_row["probability"] = probability

        # avoid adding an identical segment      
        for x in self.graph_table:
            if x["name"] ==graph_row["name"] and x["destination"] == graph_row["destination"]:
                return
        #add the segment to the graph
        self.graph_table.append(graph_row)

        self.index += 1
    
    def draw_graph(self):
        graph = "```mermaid\nflowchart LR\n"
        for x in self.graph_table:
            line = "\t"+x["id"]+"("+x["name"]+")"
            
            if x["probability"] != 1:
                line = line+"--"+str(x["probability"])
            line = line+"--> "
            
            for y in self.graph_table:
                if y["name"] == x["destination"]:
                    line = line + y["id"]+"("+y["name"]+")\n"
                    break
            else:
                line = line + "End"+"("+x["destination"]+")\n"
            graph = graph +line
        graph = graph + "```\n"
        print(graph)

    def   walk_throw_network(self, level, queue_name):

        if queue_name ==  None:
            return
        if level == 0:
            for node in self.queue_network: 
                if node[0] == "GENERATOR":
                    self.branch = []                        # we clean up the branch list
                    self.branch.append(node[1].queue_name)
                    self.add_graph_row(node, node[2][0] )   # only one destionation 
                    self.walk_throw_network(level+1, node[2][0].queue_name)

        else:
            if queue_name in self.branch:
                x = self.get_node_by_name(queue_name) 
                if x!= None and x[0] == 'SECTION':
                    self.branch.append(x[1].queue_name+" End")
                else:             
                    pass
            else:
                x = self.get_node_by_name(queue_name) 
                if x !=  None :
                    i = 0
                    self.branch.append(x[1].queue_name)
                    
                    for y in x[2]:
                        if y != None:
                            if x[0] == 'SPLITTER':
                                self.add_graph_row(x , y , x[1].probability_list[i] if x[1].probability_list is not None else "by class")  
                                i+=1
                            else:
                                self.add_graph_row( x , y )

                            self.walk_throw_network(level+1, y.queue_name)
                        else:
                            self.add_graph_row( x , y ) 

def draw_network(queue_network, customer_class=None):
    """Print a Mermaid diagram of a network.

    Args:
        queue_network: a QueueSystem, or the list of its nodes
            (qs.queue_network.queue_network, as in earlier versions).
        customer_class: with class networks (ClassNetwork, QueueSystem.add_routes),
            draw only the network of this class. By default, the links of every
            class are drawn, each labelled with the classes that use it. Class
            networks are drawn only when a QueueSystem is given.
    """
    network = getattr(queue_network, "queue_network", queue_network)   # QueueSystem -> QueueNetwork
    class_networks = getattr(network, "_class_networks", None)
    if class_networks:
        print(class_network_diagram(class_networks, customer_class))
        return
    if customer_class is not None:
        raise ValueError("customer_class %r: this network has no class networks (give the "
                         "QueueSystem to draw its class networks)" % (customer_class,))
    graph = mermaid_graph(getattr(network, "queue_network", network))
    graph.walk_throw_network( 0,"")
    graph.draw_graph()


def class_network_diagram(class_networks, customer_class=None):
    """The Mermaid text of class networks ({class: entries}, as QueueNetwork keeps
    them): one arrow per link, labelled with the classes that use it (and the
    probability of a flow splitter); rejections are dotted arrows."""
    if customer_class is not None:
        if customer_class not in class_networks:
            raise ValueError("class %r has no class network (classes: %s)"
                             % (customer_class, ", ".join(repr(c) for c in class_networks)))
        class_networks = {customer_class: class_networks[customer_class]}
    ids, links = {}, {}          # node -> mermaid id; (from, to, label extra, dotted) -> classes

    def node_id(node):
        if node not in ids:
            ids[node] = "N%d" % len(ids)
        return ids[node]

    for cls, entries in class_networks.items():
        for kind, node, destinations, rejection in entries:
            node_id(node)
            for i, destination in enumerate(destinations or []):
                extra = ""
                if kind == "SPLITTER":
                    extra = _probability(node, cls, i)
                elif kind == "SECTION":
                    extra = "inside" if i == 0 else "after"
                links.setdefault((node, destination, extra, False), []).append(cls)
            if rejection is not None:
                links.setdefault((node, rejection, "rejected", True), []).append(cls)
    lines = ["```mermaid", "flowchart LR"]
    ends = 0
    for (node, destination, extra, dotted), classes in links.items():
        label = ", ".join(str(c) for c in classes) if len(class_networks) > 1 else ""
        label = ": ".join(part for part in (label, extra) if part)
        if destination is None:
            target = "End%d( )" % ends
            ends += 1
        else:
            target = "%s(%s)" % (node_id(destination), destination.get_queue_name())
        arrow = ("-.->" if dotted else "-->") + ("|%s|" % label if label else "")
        lines.append("\t%s(%s) %s %s" % (ids[node], node.get_queue_name(), arrow, target))
    lines.append("```")
    return "\n".join(lines) + "\n"


def _probability(splitter, cls, i):
    probabilities = splitter.class_probabilities.get(cls, splitter.probability_list)
    return "%g" % probabilities[i] if probabilities is not None and i < len(probabilities) else ""

def draw_network2(queue_network, level =0 ):
    graph = mermaid_graph(queue_network)
    if level == 0 :
        graph.walk_throw_network( 0,"")
    else:
        for node in queue_network: 
            graph.branch = []  
            graph.branch.append(node[1].queue_name)
            graph.walk_throw_network(1, node[2][0].queue_name)
            break        
    graph.draw_graph()
    pass

            
