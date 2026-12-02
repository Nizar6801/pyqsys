from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object
from pyqsys.pqs_customer import customer
import numbers

class SubNetwork(qn_abstract_object):
    def __init__(self, name):
        self.queue_network= []
        # routing table: node -> its entry in queue_network (first entry wins)
        self._routes = {}
        self.queue_name = name

    def _register(self, entry):
        """Add a (type, node, destinations, rejection destination) entry."""
        self.queue_network.append(entry)
        self._routes.setdefault(entry[1], entry)

    def get_queue_by_name(self, queue_name):

        queue_list=[]
        for x in self.queue_network:
            if x[1].queue_name == queue_name:
                queue_list.append(x[1])

        if len(queue_list) == 1:
            return queue_list[0]
        else:
            return None

    def sub_net_schedule ( self, event_type: str, queue :qn_abstract_object , customer_event : customer, time :float, additional_data :dict = None) :
        additional_data ={}
        additional_data["queue"]  =   queue
        additional_data["event"]  =  event_type
        self.schedule ("EVENT_DISPATCH_SUB_NT", self, customer_event, time,additional_data )

    def add_generator( self, queue :generator , destination : qn_abstract_object):
        
        if not isinstance(queue,generator ):
            raise TypeError("expected a generator node, got %s" % type(queue).__name__)
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if destination == None:
            raise ValueError("a generator needs a destination node")
        
        if destination != None and type(destination) != list :
            destination_list=[]
            destination_list.append(destination)
        elif type(destination) == list or destination == None:
            destination_list =destination
        else:
            raise ValueError("destination must be a node, a list of nodes or None, got %s" % type(destination).__name__)

        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        self._register(("GENERATOR",queue, destination_list, None))


    def add_queue(self, queue: qn_abstract_object, destination:qn_abstract_object = None, rejection_destination:qn_abstract_object = None):

        if not isinstance(queue,qn_abstract_object ):
            raise TypeError("the node must be a pyqsys node, got %s" % type(queue).__name__)
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError("destination must be a node or None, got %s" % type(destination).__name__)
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError("rejection_destination must be a node or None, got %s" % type(rejection_destination).__name__)
        
        # To check -- in which case the destination can be list 
        if destination != None and type(destination) != list :
            destination_list=[]
            destination_list.append(destination)
        elif type(destination) == list or destination == None:
            destination_list =destination
        else:
            raise ValueError("destination must be a node, a list of nodes or None, got %s" % type(destination).__name__)

        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        self._register(("QUEUE",queue, destination_list,rejection_destination))

    def add_flow_splitter(self, queue : flow_splitter, destination_list: list):

        if not isinstance(queue,flow_splitter ):
            raise TypeError("expected a flow_splitter node, got %s" % type(queue).__name__)
        
        if type(destination_list) != list:
            raise TypeError("the destinations must be given as a list of nodes, got %s" % type(destination_list).__name__)
        
        if len(destination_list) != 0 :
            for x in destination_list:
                if not isinstance(x,qn_abstract_object ):
                    raise TypeError("every destination must be a node, got %s" % type(x).__name__)
        else:
            raise ValueError("the destination list is empty")


        for x in destination_list:
            if x not in self._routes:
                raise ValueError("destination '%s' must be added to the network before the node that sends customers to it" % x.get_queue_name())
            
        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        if len(destination_list) != len(queue.probability_list):
            raise ValueError("flow_splitter '%s' has %d probabilities but %d destinations"
                             % (queue.get_queue_name(), len(queue.probability_list), len(destination_list)))
        self._register(("SPLITTER",queue, destination_list, None))

    def add_section_edge(self, queue: section_edge, destination_list:list):

        if not isinstance(queue,section_edge ):
            raise TypeError("expected a section_edge node, got %s" % type(queue).__name__)
        
        if type(destination_list) != list:
            raise TypeError("the destinations must be given as a list of nodes, got %s" % type(destination_list).__name__)
        
        if  len(destination_list) == 2 :
            if destination_list[0] == None or not isinstance(destination_list[0],qn_abstract_object ):
                raise TypeError("the first destination of a section (the first node inside it) must be a node")
            if destination_list[1] is not None and not isinstance(destination_list[1],qn_abstract_object ):
                raise TypeError("the second destination of a section (the first node after it) must be a node or None")
        else:
            raise ValueError("a section needs exactly 2 destinations: [first node inside it, first node after it or None]")
 

        for x in destination_list:
            if x != None:  
                if x not in self._routes:
                    raise ValueError("destination '%s' must be added to the network before the node that sends customers to it" % x.get_queue_name())
            
        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        self._register(("SECTION",queue, destination_list, None))
    
    def event_enter(self, customer, time):
        """Trigeres the 'Enter' event

        Args:
            customer (object): The customer that enter to the queue
            time (float): The time the customer enter to the queue
        """
        
        # log the customer event 
        customer.add_event(self, "EVENT_ENTER_SUB_NT", time) 

        #senfd the event to the first queue in the subnetwork

        if self.queue_network:
            self.queue_network[0][1].event_enter(customer, time )
        else:
            raise ValueError("sub-network '%s' is empty: add nodes to it before running"
                             % self.queue_name)     

    def event_dispatch(self, customer, time, additional_data):
        """Trigeres the 'Dispatch' event

        Args:
            customer (object): The customer that enter to the queue
            time (float): The time the customer enter to the queue
            additional_date
        """
        # log the customer event 
        customer.add_event(self, "EVENT_DISPATCH_SUB_NT", time) 

        if additional_data is not None :
            if "queue" in additional_data and "event" in additional_data :
                if additional_data["event"] == "EVENT_ENTER_QUEUE":
                    additional_data["queue"].event_enter(customer, time)
                elif additional_data["event"] == "EVENT_START_PROC":
                    additional_data["queue"].event_start(customer, time)
                elif additional_data["event"] == "EVENT_QUANTUM_END":
                    additional_data["queue"].event_quantum_t(customer, time)
                elif additional_data["event"] == "EVENT_END_PROC":
                    additional_data["queue"].event_end(customer, time) 
                elif additional_data["event"] == "EVENT_REJECT_ENTER":
                    additional_data["queue"].event_reject(customer, time)
                else:
                    raise ValueError("Unknown event type %r in sub-network '%s'"
                                     % (additional_data["event"], self.queue_name))
            else :
                raise ValueError("Sub-network '%s': dispatch data needs 'queue' and 'event'"
                                 % self.queue_name)
        else:
            raise ValueError("Sub-network '%s': dispatch without data" % self.queue_name)


    def sub_net_send_to_next ( self, 
                        time, 
                      current_queue:qn_abstract_object , 
                      customer_leaving: customer, 
                      destination_queue_index:int = 0,
                      rejection_indicator:bool = False ):
        
        if not isinstance(current_queue, qn_abstract_object) :
            raise TypeError("the current node must be a pyqsys node, got %s" % type(current_queue).__name__)
        
        if not isinstance(customer_leaving, customer):
            raise TypeError("expected a customer, got %s" % type(customer_leaving).__name__)
        
        if not isinstance(destination_queue_index, numbers.Integral) :
            raise TypeError("destination_queue_index must be an int, got %s" % type(destination_queue_index).__name__)
        
        route = self._routes.get(current_queue)
        destinations = rejection_destination = None
        if route is not None:
            destinations, rejection_destination = route[2], route[3]

        if route is not None and rejection_indicator == True:
            # A rejected customer goes to the rejection destination inside the
            # sub-network if there is one. Otherwise the sub-network as a whole
            # rejects it, and the parent network applies the sub-network's own
            # rejection destination (or drops it). It must never continue to the
            # normal destination.
            if rejection_destination is not None:
                self.schedule("EVENT_ENTER_QUEUE", rejection_destination, customer_leaving, time)
            else:
                self.send_to_next(time, self, customer_leaving, rejection_indicator = True)
            return

        if destinations is not None:
            if destination_queue_index >= len(destinations):
                raise ValueError("node '%s' has no destination number %d"
                                 % (current_queue.get_queue_name(), destination_queue_index))
            destination = destinations[destination_queue_index]
            if destination is not None:
                self.schedule("EVENT_ENTER_QUEUE", destination, customer_leaving, time)
                return

        # no destination inside the sub-network: the customer leaves it
        customer_leaving.add_event(self, "EVENT_ENTER_SUB_NT", time)
        self.send_to_next(time, self, customer_leaving)
    
    def show (self, event):
        print("........time     :", event.time)
        print("........type     :", event.type)
        print("........queue    :", event.queue)
        print("........customer:", event.customer)
        print("\n")


# Old name, kept so that existing code and .pqs files keep working
sub_network = SubNetwork
