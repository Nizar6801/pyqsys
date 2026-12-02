"""
```mermaid
flowchart LR
    A(Generator) --> B(MM1 Queue)
    B --> C( )
```
"""
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system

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

def draw_network(queue_network):
    graph = mermaid_graph(queue_network)
    graph.walk_throw_network( 0,"")
    graph.draw_graph()
    pass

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

            



