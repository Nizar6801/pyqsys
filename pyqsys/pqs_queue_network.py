from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object
from pyqsys.node.pqs_timeshare_queue import ps_queue
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_sub_queue_network import sub_network

import numbers

class queue_network():
 
    def __init__(self,cbk_scheduler):
        self.queue_network= []
        self.schedule =cbk_scheduler
        #self.send_to_next = cbk_move_customer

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
            raise TypeError
        
        if destination == None:
            raise ValueError
        
        if  not isinstance(destination,qn_abstract_object ):
            raise TypeError
               
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self.queue_network.append(("GENERATOR",node, destination_list, None))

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
            raise TypeError
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self.queue_network.append(("SUBNET",node, destination_list,rejection_destination))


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
            raise TypeError
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self.queue_network.append(("QUEUE",node, destination_list,rejection_destination))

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
            raise TypeError
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError
        
        destination_list=[]
        destination_list.append(destination)

        node.set_environment ( self.schedule, self.send_to_next)
        self.queue_network.append(("QUEUE",node, destination_list,rejection_destination))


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
            raise TypeError
        
        if type(destination) != list:
            raise TypeError
        
        if len(destination) != 0 :
            for x in destination:
                if not isinstance(x,qn_abstract_object ):
                    raise TypeError
        else:
            raise ValueError


        for x in destination:
            for y in self.queue_network:
                if y[1] == x :
                    break
            else:
                raise ValueError
            
        node.set_environment ( self.schedule, self.send_to_next)
        self.queue_network.append(("SPLITTER",node, destination, None))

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
            raise TypeError
        
        if type(destination) != list:
            raise TypeError
        
        if  len(destination) == 2 :
            if destination[0] == None or not isinstance(destination[0],qn_abstract_object ):
                raise TypeError
            if destination[1] is not None and not isinstance(destination[1],qn_abstract_object ):
                raise TypeError
        else:
            raise ValueError
 

        for x in destination:
            if x != None:  
                for y in self.queue_network:
                    if y[1] == x :
                        break
                else:
                    raise ValueError
            
        node.set_environment ( self.schedule, self.send_to_next)
        self.queue_network.append(("SECTION",node, destination, None))
    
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
            raise TypeError
        
        if not isinstance(customer_leaving, customer):
            raise TypeError
        
        if not isinstance(destination_queue_index, numbers.Integral) :
            raise TypeError
        
        for x in self.queue_network :
            if x[1] == current_queue :
                
                if rejection_indicator == True:
                    # A rejected customer goes to the rejection destination if
                    # there is one, otherwise it leaves the system. It must never
                    # continue to the normal destination.
                    if x[3] != None :
                        self.schedule ("EVENT_ENTER_QUEUE", \
                                x[3], \
                                customer_leaving, \
                                time )
                    return

                if x[2]  != None and destination_queue_index < len(x[2]) \
                    and x[2][destination_queue_index] is not None :

                    # the current queue has one or multiple successor and the destination queue exist
                    try :
                        self.schedule ("EVENT_ENTER_QUEUE", \
                                x[2][destination_queue_index], \
                                customer_leaving, \
                                time)
                                #self.scheduler.get_current_time())
                    except:
                        pass

                    break
                elif x[2]  != None and destination_queue_index >= len(x[2]) :
                    raise ValueError
        else:
            # the customer is leaving the system
            pass
 