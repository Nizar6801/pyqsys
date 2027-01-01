from pyqsys.node.pqs_generator import Generator
from pyqsys.node.pqs_queue import Queue
from pyqsys.node.pqs_flow_splitter import FlowSplitter
from pyqsys.node.pqs_router import STATE_POLICIES, Router
from pyqsys.node.pqs_nt_section_edge import SectionEdge
from pyqsys.node.pqs_queue_network_abstract_object import Node
from pyqsys.node.pqs_timeshare_queue import PSQueue
from pyqsys.node.pqs_multi_queue import MultiQueue
from pyqsys.pqs_customer import Customer
from pyqsys.node.pqs_sub_queue_network import SubNetwork
from pyqsys.node.pqs_class_switch import ClassSwitch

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
        # class networks (Kelly networks): (node, class) -> entry, and class -> its
        # entries; a customer of a class listed here is routed by them
        self._class_routes = {}
        self._class_networks = {}
        self.schedule =cbk_scheduler
        self._on_exit = on_exit

    def _register(self, entry):
        """Add a (type, node, destinations, rejection destination) entry."""
        self.queue_network.append(entry)
        self._routes.setdefault(entry[1], entry)
        entry[1]._parent_network = self       # the network that routes this node

    def blocking_destination(self, node, customer=None):
        """The queue that `node` would send `customer` to, if that queue blocks
        its senders (block_senders=True) and is full; otherwise None. Without a
        customer, the node's own destination."""
        route = self._entry_for(node, customer) if customer is not None else self._routes.get(node)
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

    def add_generator( self, node :Generator , destination : Node):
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
        
        if not isinstance(node,Generator ):
            raise TypeError("expected a generator node, got %s" % type(node).__name__)
        
        if destination == None:
            raise ValueError("a generator needs a destination node")
        
        if  not isinstance(destination,Node ):
            raise TypeError("a generator destination must be a node, got %s" % type(destination).__name__)
               
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("GENERATOR",node, destination_list, None))

    def add_sub_network(self, node: SubNetwork, destination:Node = None, rejection_destination:Node = None):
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

        if not isinstance(node,SubNetwork ):
            raise TypeError("expected a sub_network node, got %s" % type(node).__name__)
        
        if destination != None and not isinstance(destination,Node ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if rejection_destination != None and not isinstance(rejection_destination,Node ):
            raise TypeError("rejection_destination must be a node or None, got %s" % type(rejection_destination).__name__)
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("SUBNET",node, destination_list,rejection_destination))


    def add_queue(self, node: Queue, destination:Node = None, rejection_destination:Node = None):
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

        if not isinstance(node,Queue ):
            raise TypeError("expected a queue node, got %s" % type(node).__name__)
        
        if destination != None and not isinstance(destination,Node ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if rejection_destination != None and not isinstance(rejection_destination,Node ):
            raise TypeError("rejection_destination must be a node or None, got %s" % type(rejection_destination).__name__)
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("QUEUE",node, destination_list,rejection_destination))

    def add_ps_queue(self, node: PSQueue, destination:Node = None, rejection_destination:Node = None):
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

        if not isinstance(node,PSQueue ):
            raise TypeError("expected a ps_queue node, got %s" % type(node).__name__)
        
        if destination != None and not isinstance(destination,Node ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if rejection_destination != None and not isinstance(rejection_destination,Node ):
            raise TypeError("rejection_destination must be a node or None, got %s" % type(rejection_destination).__name__)
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("QUEUE",node, destination_list,rejection_destination))

    def add_multi_queue(self, node, destination=None, rejection_destination=None):
        """Add a MultiQueue (n lines, m servers). destination: where its customers
        go after service (None: they leave); rejection_destination: where the
        rejected ones go (None: they leave)."""
        if not isinstance(node, MultiQueue):
            raise TypeError("expected a MultiQueue node, got %s" % type(node).__name__)
        for name, value in (("destination", destination),
                            ("rejection_destination", rejection_destination)):
            if value is not None and not isinstance(value, Node):
                raise TypeError("%s must be a node or None, got %s" % (name, type(value).__name__))
        node.set_environment(self.schedule, self.send_to_next)
        self._register(("QUEUE", node, [destination], rejection_destination))

    def add_class_switch(self, node, destination=None):
        """Add a ClassSwitch: it changes the class of the customers going through
        it. destination: where they go next (None: they leave). With class networks,
        the network of the customer's new class decides instead."""
        if not isinstance(node, ClassSwitch):
            raise TypeError("expected a ClassSwitch node, got %s" % type(node).__name__)
        if destination is not None and not isinstance(destination, Node):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        node.set_environment(self.schedule, self.send_to_next)
        self._register(("SWITCH", node, [destination], None))

    def add_flow_splitter(self, node : FlowSplitter, destination: list):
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

        if not isinstance(node,FlowSplitter ):
            raise TypeError("expected a flow_splitter node, got %s" % type(node).__name__)
        
        if type(destination) != list:
            raise TypeError("the destinations must be given as a list of nodes, got %s" % type(destination).__name__)
        
        if len(destination) != 0 :
            for x in destination:
                if not isinstance(x,Node ):
                    raise TypeError("every destination must be a node, got %s" % type(x).__name__)
        else:
            raise ValueError("the destination list is empty")


        for x in destination:
            if x not in self._routes:
                raise ValueError("destination '%s' must be added to the network before the node that sends customers to it" % x.get_queue_name())
            
        node.set_environment ( self.schedule, self.send_to_next)
        if len(destination) != node.destination_count:
            raise ValueError("FlowSplitter '%s' has %d probabilities but %d destinations"
                             % (node.get_queue_name(), node.destination_count, len(destination)))
        self._register(("SPLITTER",node, destination, None))

    def add_router(self, node, destination):
        """Add a Router, with the list of nodes it chooses from (already added).
        Except with the "round_robin" policy, they must be queues (Queue, PSQueue
        or MultiQueue),
        and with "jsq_d" there must be at least d of them."""
        if not isinstance(node, Router):
            raise TypeError("expected a Router node, got %s" % type(node).__name__)
        if not isinstance(destination, list) or not destination:
            raise ValueError("a router needs a non-empty list of destinations")
        for x in destination:
            if not isinstance(x, Node):
                raise TypeError("every destination must be a node, got %s" % type(x).__name__)
            if x not in self._routes:
                raise ValueError("destination '%s' must be added to the network before the node "
                                 "that sends customers to it" % x.get_queue_name())
            if node.policy in STATE_POLICIES and not hasattr(x, "list_waiting_customers"):
                raise TypeError("router '%s': with the %s policy every destination must be a "
                                "queue, got %s" % (node.get_queue_name(), node.policy, type(x).__name__))
        if node.policy == "jsq_d" and node.d > len(destination):
            raise ValueError("router '%s': d = %d but only %d destinations"
                             % (node.get_queue_name(), node.d, len(destination)))
        node.set_environment(self.schedule, self.send_to_next)
        node.destinations = list(destination)
        self._register(("ROUTER", node, destination, None))

    def add_section_edge(self, node: SectionEdge, destination:list):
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

        if not isinstance(node,SectionEdge ):
            raise TypeError("expected a section_edge node, got %s" % type(node).__name__)
        
        if type(destination) != list:
            raise TypeError("the destinations must be given as a list of nodes, got %s" % type(destination).__name__)
        
        if  len(destination) == 2 :
            if destination[0] == None or not isinstance(destination[0],Node ):
                raise TypeError("the first destination of a section (the first node inside it) must be a node")
            if destination[1] is not None and not isinstance(destination[1],Node ):
                raise TypeError("the second destination of a section (the first node after it) must be a node or None")
        else:
            raise ValueError("a section needs exactly 2 destinations: [first node inside it, first node after it or None]")
 

        for x in destination:
            if x != None:  
                if x not in self._routes:
                    raise ValueError("destination '%s' must be added to the network before the node that sends customers to it" % x.get_queue_name())
            
        node.set_environment ( self.schedule, self.send_to_next)
        self._register(("SECTION",node, destination, None))
    
    # --- class networks ---------------------------------------------------------------

    _KINDS = {"GENERATOR": (Generator, "GENERATOR"), "QUEUE": (Queue, "QUEUE"),
              "PSQUEUE": (PSQueue, "QUEUE"), "MULTIQUEUE": (MultiQueue, "QUEUE"),
              "SUBNET": (SubNetwork, "SUBNET"), "SPLITTER": (FlowSplitter, "SPLITTER"),
              "ROUTER": (Router, "ROUTER"), "SECTION": (SectionEdge, "SECTION"),
              "SWITCH": (ClassSwitch, "SWITCH")}
    # nodes that route customers, with no resource: add_routes adds them to the
    # system when they are not in it yet (with no destination of their own)
    _ROUTING_KINDS = ("GENERATOR", "SPLITTER", "ROUTER", "SECTION", "SWITCH")

    def _resolve(self, value, customer_class):
        """A node of the system, from a node or a name."""
        if value is None or isinstance(value, Node):
            return value
        node = self.get_queue_by_name(value)
        if node is None:
            raise ValueError("class network %r: no node named %r in the system (or the name is "
                             "not unique)" % (customer_class, value))
        return node

    def add_class_network(self, class_network):
        """Check a ClassNetwork and add its links (see QueueSystem.add_routes)."""
        from pyqsys.pqs_class_network import ClassNetwork
        if not isinstance(class_network, ClassNetwork):
            raise TypeError("add_routes takes a ClassNetwork, got %s" % type(class_network).__name__)
        cls = class_network.customer_class
        if not class_network.entries:
            raise ValueError("class network %r is empty" % (cls,))

        # 1. resolve the names and check each node
        entries = []
        for kind, node, destinations, rejection in class_network.entries:
            node = self._resolve(node, cls)
            destinations = [self._resolve(d, cls) for d in destinations]
            rejection = self._resolve(rejection, cls)
            expected, system_type = self._KINDS[kind]
            if not isinstance(node, expected):
                raise TypeError("class network %r: %s is a %s, not a %s"
                                % (cls, node.get_queue_name(), type(node).__name__, expected.__name__))
            if node in (e[1] for e in entries):
                raise ValueError("class network %r: node %r is added twice" % (cls, node.get_queue_name()))
            if node not in self._routes:
                if kind not in self._ROUTING_KINDS:
                    raise ValueError("class network %r: %s '%s' is not in the system: add the queues "
                                     "to the system first" % (cls, type(node).__name__, node.get_queue_name()))
                if self.get_queue_by_name(node.get_queue_name()) is not None:
                    raise ValueError("class network %r: another node of the system is already named %r"
                                     % (cls, node.get_queue_name()))
            elif self._routes[node][0] != system_type:
                raise TypeError("class network %r: %s is not added to the system as a %s"
                                % (cls, node.get_queue_name(), expected.__name__))
            if kind == "GENERATOR" and node.customer_class != cls:
                raise ValueError("class network %r: generator %s creates customers of class %r"
                                 % (cls, node.get_queue_name(), node.customer_class))
            if kind == "SPLITTER" and len(destinations) != node.destination_count:
                raise ValueError("class network %r: FlowSplitter '%s' has %d probabilities but %d "
                                 "destinations" % (cls, node.get_queue_name(), node.destination_count,
                                                   len(destinations)))
            if kind == "ROUTER":
                for d in destinations:
                    if node.policy in STATE_POLICIES and not hasattr(d, "list_waiting_customers"):
                        raise TypeError("class network %r: router '%s': with the %s policy every "
                                        "destination must be a queue, got %s"
                                        % (cls, node.get_queue_name(), node.policy, type(d).__name__))
                if node.policy == "jsq_d" and node.d > len(destinations):
                    raise ValueError("class network %r: router '%s': d = %d but only %d destinations"
                                     % (cls, node.get_queue_name(), node.d, len(destinations)))
            entries.append((system_type, node, destinations, rejection))

        # 2. closed: every destination is a node of this class network, or None
        members = {e[1] for e in entries}
        for _, node, destinations, rejection in entries:
            for d in destinations + [rejection]:
                if d is not None and d not in members:
                    raise ValueError("class network %r: %s sends customers to %s, which is not in "
                                     "this class network" % (cls, node.get_queue_name(), d.get_queue_name()))

        # 3. add: the routing nodes not yet in the system, then the links
        for system_type, node, destinations, rejection in entries:
            if node not in self._routes:
                node.set_environment(self.schedule, self.send_to_next)
                if system_type == "GENERATOR":
                    self._register((system_type, node, list(destinations), None))
                else:
                    self._register((system_type, node, None, None))
        self.remove_class_network(cls)
        for entry in entries:
            self._class_routes[(entry[1], cls)] = entry
        self._class_networks[cls] = entries

    def remove_class_network(self, customer_class):
        """Remove the links of a class (its customers then use the nodes' own destinations)."""
        for entry in self._class_networks.pop(customer_class, []):
            self._class_routes.pop((entry[1], customer_class), None)

    def check_class_networks(self):
        """Checks at the start of a run, once every node is in the system: the
        generators of a class with a network, outside it or in a sub-network, lead
        into it."""
        if not self._class_networks:
            return
        for entry in self.queue_network:
            if entry[0] == "SWITCH":
                # the customer leaves the switch with its new class: that class's
                # network must contain the switch
                for cls in entry[1].output_classes():
                    if cls in self._class_networks and (entry[1], cls) not in self._class_routes:
                        raise ValueError("ClassSwitch %s can change customers to class %r, but is not "
                                         "in the class network of %r"
                                         % (entry[1].get_queue_name(), cls, cls))
            kind, node = entry[0], entry[1]
            if kind == "GENERATOR":
                cls = node.customer_class
                if cls in self._class_networks and (node, cls) not in self._class_routes:
                    if (entry[2][0], cls) not in self._class_routes:
                        raise ValueError("generator %s creates customers of class %r, but sends them to "
                                         "%s, which is not in the class network of %r"
                                         % (node.get_queue_name(), cls, entry[2][0].get_queue_name(), cls))
                    self._class_routes[(node, cls)] = entry
            elif kind == "SUBNET":
                for cls in _inner_generator_classes(node):
                    if cls in self._class_networks and (node, cls) not in self._class_routes:
                        raise ValueError("sub-network %s creates customers of class %r, but is not in "
                                         "the class network of %r" % (node.get_queue_name(), cls, cls))
                for cls in _inner_switch_classes(node):
                    if cls in self._class_networks and (node, cls) not in self._class_routes:
                        raise ValueError("sub-network %s can change customers to class %r (a ClassSwitch "
                                         "inside it), but is not in the class network of %r"
                                         % (node.get_queue_name(), cls, cls))

    def _entry_for(self, node, customer):
        """The routing entry of `node` for this customer: its class network's entry
        if its class has one, otherwise the node's own."""
        cls = getattr(customer, "customer_class", None)
        if self._class_networks and cls in self._class_networks:
            entry = self._class_routes.get((node, cls))
            if entry is None:
                raise RuntimeError("a customer of class %r left %s, which is not in the class network "
                                   "of %r" % (cls, node.get_queue_name(), cls))
            return entry
        return self._routes.get(node)

    def destinations_for(self, node, customer):
        """The destinations of `node` for this customer (a Router chooses among them)."""
        entry = self._entry_for(node, customer)
        return entry[2] if entry is not None and entry[2] is not None else []

    def send_to_next ( self,
                      time, 
                      current_queue:Node , 
                      customer_leaving: Customer, 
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
        
        if not isinstance(current_queue, Node) :
            raise TypeError("the current node must be a pyqsys node, got %s" % type(current_queue).__name__)
        
        if not isinstance(customer_leaving, Customer):
            raise TypeError("expected a customer, got %s" % type(customer_leaving).__name__)
        
        if not isinstance(destination_queue_index, numbers.Integral) :
            raise TypeError("destination_queue_index must be an int, got %s" % type(destination_queue_index).__name__)
        
        route = self._entry_for(current_queue, customer_leaving)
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
 


def _inner_generator_classes(sub_network):
    """The classes created by the generators inside a sub-network (and deeper)."""
    classes = set()
    for entry in sub_network.queue_network:
        if entry[0] == "GENERATOR":
            classes.add(entry[1].customer_class)
        elif entry[0] == "SUBNET":
            classes |= _inner_generator_classes(entry[1])
    return classes


def _inner_switch_classes(sub_network):
    """The classes the ClassSwitch nodes inside a sub-network (and deeper) can give."""
    classes = set()
    for entry in sub_network.queue_network:
        if entry[0] == "SWITCH":
            classes |= entry[1].output_classes()
        elif entry[0] == "SUBNET":
            classes |= _inner_switch_classes(entry[1])
    return classes
