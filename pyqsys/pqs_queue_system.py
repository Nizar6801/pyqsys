from pyqsys.pqs_scheduler import scheduler
from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_sub_queue_network import sub_network

from pyqsys.lang.parse_pqs_2 import builder, Parser
from pyqsys.pqs_queue_network import queue_network

import numbers

from numpy import random

class queue_system():
    def __init__(self, seed=None):
        """
        Args:
            seed (int, optional): seed of the random choices the system itself
                makes: where run_CQN places the initial customers (R3). The
                nodes have their own seeds. None means unseeded.
        """
        self.rng = random.default_rng(seed)
        self.scheduler = scheduler()
        self.queue_network= queue_network(self.scheduler.schedule)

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
        
        self.queue_network.add_generator(node, destination)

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

        self.queue_network.add_sub_network(node,destination,rejection_destination)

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

        self.queue_network.add_queue(node,destination,rejection_destination)

    def add_ps_queue(self, node: queue, destination:qn_abstract_object = None, rejection_destination:qn_abstract_object = None):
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

        self.queue_network.add_ps_queue(node,destination,rejection_destination)

    def add_flow_splitter(self, node : flow_splitter, destination_list: list):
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
        self.queue_network.add_flow_splitter(node, destination_list)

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

        self.queue_network.add_section_edge(node,destination)
    
    def load_string(self, content_string):
        my_parser = Parser( content= content_string)
        my_builder = builder(my_parser, self.queue_network)
        my_builder.build()       

    def load_file(self, file_name):
        """Load a model from a .pqs file.

        Raises:
            OSError (e.g. FileNotFoundError): if the file cannot be read. It used to
                be ignored silently, leaving an empty model (E2).
        """
        with open(file_name, encoding="utf-8") as fhand:
            content_string = fhand.read()
        self.load_string(content_string)

    def run_CQN(self, initial_customer_number: int, execution_time : float):

        if isinstance(initial_customer_number, bool) or not isinstance(initial_customer_number, int):
            raise TypeError("initial_customer_number must be an int, got %s" % type(initial_customer_number).__name__)
        
        if initial_customer_number < 1 :
            raise ValueError("initial_customer_number must be >= 1, got %r" % (initial_customer_number,))
        
        if isinstance(execution_time, bool) or not isinstance(execution_time, (int, float)):
            raise TypeError("execution_time must be a number, got %s" % type(execution_time).__name__)
        
        if execution_time <= 0 :
            raise ValueError("execution_time must be > 0, got %r" % (execution_time,))
        
        # set the first event
        queue_list=[]
        for x in self.queue_network.queue_network :
            if x[0] == "QUEUE":
                queue_list.append(x[1])
            elif x[0] == "SUBNET":
                pass

        for i in range ( 0, initial_customer_number) :
            # create a customer
            ref_queue = queue_list[int(self.rng.integers(len(queue_list)))]

            consummmer_obj = customer(i)
            
            # log the customer event processing  
            consummmer_obj.add_event(ref_queue, "EVENT_GENERATE", 0)
            
            self.scheduler.schedule("EVENT_ENTER_QUEUE", ref_queue, consummmer_obj, 0)  # to be changed

        # start dispatching the events
        while self.scheduler.get_event_count() != 0 :

            # get the first event
            ev = self.scheduler.get_next_event()
            if ev.time > execution_time :
                return

            # for testing debuggibg
            # try :
            #     if ev.customer.UUID == 23:
            #         pass
            # except:
            #     pass

            if ev.type == "EVENT_GENERATE" :
                ev.queue.event_generate(ev.time)
                i = i+1
            elif ev.type == "EVENT_ENTER_QUEUE":
                ev.queue.event_enter(ev.customer, ev.time)
            elif ev.type == "EVENT_START_PROC":
                ev.queue.event_start(ev.customer, ev.time)
            elif ev.type == "EVENT_QUANTUM_END":
                ev.queue.event_quantum_t(ev.customer, ev.time)
            elif ev.type == "EVENT_END_PROC":
                ev.queue.event_end(ev.customer, ev.time) 
            elif ev.type == "EVENT_REJECT_ENTER":
                ev.queue.event_reject(ev.customer, ev.time)   
            elif ev.type == "EVENT_DISPATCH_SUB_NT":
                ev.queue.event_dispatch(ev.customer, ev.time, ev.additional_data)
            else:
                raise ValueError("Unknown event type %r for node '%s'"
                                 % (ev.type, ev.queue.get_queue_name()))




    def run(self, customer_number = 10):
        """Run the simulation of the of the queue network

        Args:
            customer_number (int, optional): The number of customer that will be generated before the simulation stops. Defaults to 10.

        Raises:
            TypeError: If the customer_number is not of type int
            ValueError: If the customer_number is not positif or egal to 0.
        """

        if isinstance(customer_number, bool) or not isinstance(customer_number, int):
            raise TypeError("customer_number must be an int, got %s" % type(customer_number).__name__)
        
        if customer_number < 1 :
            raise ValueError("customer_number must be >= 1, got %r" % (customer_number,))

        i = 1

        # set the first event
        for x in self.queue_network.queue_network :
            if x[0] == "GENERATOR":
               self.scheduler.schedule("EVENT_GENERATE", x[1], None, 0) 

        # start dispatching the events
        while self.scheduler.get_event_count() != 0  and i <= customer_number :

            # get the first event
            ev = self.scheduler.get_next_event()

            # for testing debuggibg
            # try :
            #     if ev.customer.UUID == 23:
            #         pass
            # except:
            #     pass

            if ev.type == "EVENT_GENERATE" :
                ev.queue.event_generate(ev.time)
                i = i+1
            elif ev.type == "EVENT_ENTER_QUEUE":
                ev.queue.event_enter(ev.customer, ev.time)
            elif ev.type == "EVENT_START_PROC":
                ev.queue.event_start(ev.customer, ev.time)
            elif ev.type == "EVENT_QUANTUM_END":
                ev.queue.event_quantum_t(ev.customer, ev.time)
            elif ev.type == "EVENT_END_PROC":
                ev.queue.event_end(ev.customer, ev.time) 
            elif ev.type == "EVENT_REJECT_ENTER":
                ev.queue.event_reject(ev.customer, ev.time)   
            elif ev.type == "EVENT_DISPATCH_SUB_NT":
                ev.queue.event_dispatch(ev.customer, ev.time, ev.additional_data)
            else:
                raise ValueError("Unknown event type %r for node '%s'"
                                 % (ev.type, ev.queue.get_queue_name()))

    def get_queue_by_name(self, queue_name):
        return self.queue_network.get_queue_by_name(queue_name)

    def show (self, event):
        print("........time     :", event.time)
        print("........type     :", event.type)
        print("........queue    :", event.queue)
        print("........customer:", event.customer)
        print("\n")


if __name__ == '__main__':
    qs= queue_system()

    section = section_edge("SECTION_1")

    arrival_param = {"scale": 1/2, "seed": 12347}
    source = generator("GEN1","M",distribution_param=arrival_param)
    qs.add_generator(source, section)

    service_param = {"scale": 1/4, "seed": 23456}
    q1 = queue("QUEUE1",server_capacity = 1,service_process="M",distribution_param=service_param,stat_indicator= True)
    qs.add_queue(q1,section )

    qs.add_section_edge(section, [q1, None])

    qs.run(100)

    Shape1, shape2 = q1.get_stat()
    print(qs.scheduler.event_list)
    pass

 