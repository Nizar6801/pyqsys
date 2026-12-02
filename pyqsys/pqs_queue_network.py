from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_router import Router
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object
from pyqsys.node.pqs_timeshare_queue import ps_queue
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_sub_queue_network import sub_network

import numbers

class QueueNetwork():
 
    def __init__(self, cbk_scheduler, on_exit=None):
        """
        cbk_scheduler: schedule(event_type, node, customer, time) of the simulation.
        on_exit: on_exit(time, customer, rejected), called when a customer has no
            destination left. None: it leaves the system (the main network). A
            sub-network uses it to hand the customer back to its parent network.
        """
        self.queue_network= []
        # routing table: node -> its entry in queue_network (first entry wins)
        self._routes = {}
        self.schedule =cbk_scheduler
        self._on_exit = on_exit

    def _register(self, entry):
        """Add a (type, node, destinations, rejection destination) entry."""
        self.queue_network.append(entry)
        self._routes.setdefault(entry[1], entry)
        entry[1]._parent_network = self       # the network that routes this node

    def blocking_destination(self, node):
        """The queue that `node` would send its next customer to, if that queue
        blocks its senders (block_senders=True) and is full; otherwise None."""
        route = self._routes.get(node)
        if route is None or not route[2]:
            return None
        destination = route[2][0]
        if getattr(destination, "block_senders", False) and destination.is_full():
            return destination
        return None

    def get_queue_by_name(self, queue_name):

        queue_list=[]
        for x in self.queue_network:
            if x[1].queue_name == queue_name:
                queue_list.append(x[1])

        if len(queue_list) == 1:
            return queue_list[0]
        else:
            return None

    def add_generator( self, node :generator , destination : qn_abstract_object):
        """Add a new node of type 'generator' to the queue Network

        Args:
            queue (generator): the instance of generator to be added
            destination (qn_abstract_object): The destination node is the node that determines where 
            the customer will go next after it is generated. 

        Raises:
            TypeError: If the node to add is not of type generator
            ValueError: If the destination queue is None
            TypeError: If the destination queue instance is not inherited from 'qn_abstract_object'
        """
        
        if not isinstance(node,generator ):
            raise TypeError("expected a generator node, got %s" % type(node).__name__)
        
        if destination == None:
            raise ValueError("a generator needs a destination node")
        
        if  not isinstance(destination,qn_abstract_object ):
            raise TypeError("a generator destination must be a node, got %s" % type(destination).__name__)
               
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("GENERATOR",node, destination_list, None))

    def add_sub_network(self, node: sub_network, destination:qn_abstract_object = None, rejection_destination:qn_abstract_object = None):
        """Add a new node of type 'queue' to the queue Network

        Args:
            queue (sub_network): Queue to be added
            
            destination (sub_network, optional): The destination node is the node that determines where 
            the customer will go next after they finish their service at the current node. If the destination 
            node is set to None, it means that the customer has completed their journey and will leave the system.
            
            rejection_destination (qn_abstract_object, optional): The rejection_destination node is the node that 
            determines where the customer will go if no place is available in the waiting room. If the rejection_destination 
            node is set to None, it means that the customer will leave the system.

        Raises:
            TypeError: If the node to add is not of type sub_network
            TypeError: If the destination is not inherited from qn_abstract_object class
            TypeError: If the rejection_destination is not inherited from qn_abstract_object class
        """

        if not isinstance(node,sub_network ):
            raise TypeError("expected a sub_network node, got %s" % type(node).__name__)
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError("rejection_destination must be a node or None, got %s" % type(rejection_destination).__name__)
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("SUBNET",node, destination_list,rejection_destination))


    def add_queue(self, node: queue, destination:qn_abstract_object = None, rejection_destination:qn_abstract_object = None):
        """Add a new node of type 'queue' to the queue Network

        Args:
            queue (qn_abstract_object): Queue to be added
            
            destination (qn_abstract_object, optional): The destination node is the node that determines where 
            the customer will go next after they finish their service at the current node. If the destination 
            node is set to None, it means that the customer has completed their journey and will leave the system.
            
            rejection_destination (qn_abstract_object, optional): The rejection_destination node is the node that 
            determines where the customer will go if no place is available in the waiting room. If the rejection_destination 
            node is set to None, it means that the customer will leave the system.

        Raises:
            TypeError: If the node to add is not of type queue
            TypeError: If the destination is not inherited from qn_abstract_object class
            TypeError: If the rejection_destination is not inherited from qn_abstract_object class
        """

        if not isinstance(node,queue ):
            raise TypeError("expected a queue node, got %s" % type(node).__name__)
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError("rejection_destination must be a node or None, got %s" % type(rejection_destination).__name__)
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("QUEUE",node, destination_list,rejection_destination))

    def add_ps_queue(self, node: ps_queue, destination:qn_abstract_object = None, rejection_destination:qn_abstract_object = None):
        """Add a new node of type 'queue' to the queue Network

        Args:
            queue (qn_abstract_object): Queue to be added
            
            destination (qn_abstract_object, optional): The destination node is the node that determines where 
            the customer will go next after they finish their service at the current node. If the destination 
            node is set to None, it means that the customer has completed their journey and will leave the system.
            
            rejection_destination (qn_abstract_object, optional): The rejection_destination node is the node that 
            determines where the customer will go if no place is available in the waiting room. If the rejection_destination 
            node is set to None, it means that the customer will leave the system.

        Raises:
            TypeError: If the node to add is not of type queue
            TypeError: If the destination is not inherited from qn_abstract_object class
            TypeError: If the rejection_destination is not inherited from qn_abstract_object class
        """

        if not isinstance(node,ps_queue ):
            raise TypeError("expected a ps_queue node, got %s" % type(node).__name__)
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError("rejection_destination must be a node or None, got %s" % type(rejection_destination).__name__)
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("QUEUE",node, destination_list,rejection_destination))


    def add_flow_splitter(self, node : flow_splitter, destination: list):
        """Add a new node of type 'flow_splitter' to the queue Network.

        Args:
            queue (flow_splitter): The node to be added, it should be of type flow_splitter
            destination_list (list): The destination_list provides the nodes to which the client could be re-directed. 
            The  destination node is randomly selected based on the probabilities associated with each node of 
            the listan

        Raises:
            TypeError: If the Node is not an istance of flow_splitter class
            TypeError: If destination_list is not a list 
            TypeError: If all the elements of the destination_list are not inherited from n_abstract_object class
            ValueError: If the destination_list is empty
            ValueError: If all the elements of the destination_list are not aleady added in the network
        """

        if not isinstance(node,flow_splitter ):
            raise TypeError("expected a flow_splitter node, got %s" % type(node).__name__)
        
        if type(destination) != list:
            raise TypeError("the destinations must be given as a list of nodes, got %s" % type(destination).__name__)
        
        if len(destination) != 0 :
            for x in destination:
                if not isinstance(x,qn_abstract_object ):
                    raise TypeError("every destination must be a node, got %s" % type(x).__name__)
        else:
            raise ValueError("the destination list is empty")


        for x in destination:
            if x not in self._routes:
                raise ValueError("destination '%s' must be added to the network before the node that sends customers to it" % x.get_queue_name())
            
        node.set_environment ( self.schedule, self.send_to_next)
        if len(destination) != node.destination_count:
            raise ValueError("flow_splitter '%s' has %d probabilities but %d destinations"
                             % (node.get_queue_name(), node.destination_count, len(destination)))
        self._register(("SPLITTER",node, destination, None))

    def add_router(self, node, destination):
        """Add a Router, with the list of nodes it chooses from (already added).
        With the "shortest_queue" policy, they must be queues (Queue or PSQueue)."""
        if not isinstance(node, Router):
            raise TypeError("expected a Router node, got %s" % type(node).__name__)
        if not isinstance(destination, list) or not destination:
            raise ValueError("a router needs a non-empty list of destinations")
        for x in destination:
            if not isinstance(x, qn_abstract_object):
                raise TypeError("every destination must be a node, got %s" % type(x).__name__)
            if x not in self._routes:
                raise ValueError("destination '%s' must be added to the network before the node "
                                 "that sends customers to it" % x.get_queue_name())
            if node.policy == "shortest_queue" and not hasattr(x, "list_waiting_customers"):
                raise TypeError("router '%s': with the shortest_queue policy every destination "
                                "must be a queue, got %s" % (node.get_queue_name(), type(x).__name__))
        node.set_environment(self.schedule, self.send_to_next)
        node.destinations = list(destination)
        self._register(("ROUTER", node, destination, None))

    def add_section_edge(self, node: section_edge, destination:list):
        """Add a new node of type 'section_edge' to the queue Network. 
        The section_edge consists of two parts: the beginning edge and the ending edge of the section.

        Args:
            node (section_edge): the node to be added.
            destination_list (list): The first destination is the first node after the start edge. The second destination on the list, 
            is the first node outside the section (after the end adge) where the customer will go next after once he leafs the section.
            the end edge could be None, if it is also the end of the Network.

        Raises:
            TypeError: If node to be added is not of type section_edge
            TypeError: if destination_list is not of type List
            TypeError: If the first element of the list is not inhereted from qn_abstract_object or is None
            TypeError: If the second element of the list is not inhereted from qn_abstract_object ( None is accepted)
            ValueError: If the len of the destination_list is different of 2
            ValueError: If all the elements of the destination_list are not aleady added in the network
        """

        if not isinstance(node,section_edge ):
            raise TypeError("expected a section_edge node, got %s" % type(node).__name__)
        
        if type(destination) != list:
            raise TypeError("the destinations must be given as a list of nodes, got %s" % type(destination).__name__)
        
        if  len(destination) == 2 :
            if destination[0] == None or not isinstance(destination[0],qn_abstract_object ):
                raise TypeError("the first destination of a section (the first node inside it) must be a node")
            if destination[1] is not None and not isinstance(destination[1],qn_abstract_object ):
                raise TypeError("the second destination of a section (the first node after it) must be a node or None")
        else:
            raise ValueError("a section needs exactly 2 destinations: [first node inside it, first node after it or None]")
 

        for x in destination:
            if x != None:  
                if x not in self._routes:
                    raise ValueError("destination '%s' must be added to the network before the node that sends customers to it" % x.get_queue_name())
            
        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("SECTION",node, destination, None))
    
    def send_to_next ( self,
                      time, 
                      current_queue:qn_abstract_object , 
                      customer_leaving: customer, 
                      destination_queue_index:int = 0,
                      rejection_indicator:bool = False):
        """It allows to redirect the customer from one node to another according to the network configuration.

        Args:
            time (_type_): the time when the call is done.
            current_queue (qn_abstract_object): The node that the client is leaving
            customer_leaving (customer): The customer who is leaving .
            destination_queue_index (int, optional): The index of the destination queue in the destination_list. Defaults to 0.
            rejection_indicator (bool, optional): Indiquate if it is normal exit or if the customer is rejected. Defaults to False.

        Raises:
            TypeError: if the current_queue is not inherited from qn_abstract_object
            TypeError: If the customer_leaving is not an instance of the customer class
            TypeError: If the destination_queue_index is not an integer
            ValueError: If the destination_queue_index doen't exist in the destination_list
        """
        
        if not isinstance(current_queue, qn_abstract_object) :
            raise TypeError("the current node must be a pyqsys node, got %s" % type(current_queue).__name__)
        
        if not isinstance(customer_leaving, customer):
            raise TypeError("expected a customer, got %s" % type(customer_leaving).__name__)
        
        if not isinstance(destination_queue_index, numbers.Integral) :
            raise TypeError("destination_queue_index must be an int, got %s" % type(destination_queue_index).__name__)
        
        route = self._routes.get(current_queue)
        if route is None:
            # the node is not part of this network: the customer leaves it
            self._leave(time, customer_leaving, rejected=False)
            return
        destinations, rejection_destination = route[2], route[3]

        if rejection_indicator == True:
            # A rejected customer goes to the rejection destination if there is
            # one, otherwise it leaves the network. It must never continue to the
            # normal destination.
            if rejection_destination is not None:
                self.schedule("EVENT_ENTER_QUEUE", rejection_destination, customer_leaving, time)
            else:
                self._leave(time, customer_leaving, rejected=True)
            return

        if destinations is not None:
            if destination_queue_index >= len(destinations):
                raise ValueError("node '%s' has no destination number %d"
                                 % (current_queue.get_queue_name(), destination_queue_index))
            destination = destinations[destination_queue_index]
            if destination is not None:
                self.schedule("EVENT_ENTER_QUEUE", destination, customer_leaving, time)
                return
        # no destination: the customer leaves the network
        self._leave(time, customer_leaving, rejected=False)

    def _leave(self, time, customer_leaving, rejected):
        if self._on_exit is not None:
            self._on_exit(time, customer_leaving, rejected)
        # otherwise the customer leaves the system: nothing to do


# Old name, kept so that existing code and .pqs files keep working
queue_network = QueueNetwork
 