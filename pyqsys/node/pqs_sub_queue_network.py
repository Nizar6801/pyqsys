from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object
from pyqsys.pqs_customer import customer
import numbers

class sub_network(qn_abstract_object):
    def __init__(self, name):
        self.queue_network= []
        self.queue_name = name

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
            raise TypeError
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError
        
        if destination == None:
            raise ValueError
        
        if destination != None and type(destination) != list :
            destination_list=[]
            destination_list.append(destination)
        elif type(destination) == list or destination == None:
            destination_list =destination
        else:
            raise ValueError

        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        self.queue_network.append(("GENERATOR",queue, destination_list, None))


    def add_queue(self, queue: qn_abstract_object, destination:qn_abstract_object = None, rejection_destination:qn_abstract_object = None):

        if not isinstance(queue,qn_abstract_object ):
            raise TypeError
        
        if destination != None and not isinstance(destination,qn_abstract_object ):
            raise TypeError
        
        if rejection_destination != None and not isinstance(rejection_destination,qn_abstract_object ):
            raise TypeError
        
        # To check -- in which case the destination can be list 
        if destination != None and type(destination) != list :
            destination_list=[]
            destination_list.append(destination)
        elif type(destination) == list or destination == None:
            destination_list =destination
        else:
            raise ValueError

        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        self.queue_network.append(("QUEUE",queue, destination_list,rejection_destination))

    def add_flow_splitter(self, queue : flow_splitter, destination_list: list):

        if not isinstance(queue,flow_splitter ):
            raise TypeError
        
        if type(destination_list) != list:
            raise TypeError
        
        if len(destination_list) != 0 :
            for x in destination_list:
                if not isinstance(x,qn_abstract_object ):
                    raise TypeError
        else:
            raise ValueError


        for x in destination_list:
            for y in self.queue_network:
                if y[1] == x :
                    break
            else:
                raise ValueError
            
        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        self.queue_network.append(("SPLITTER",queue, destination_list, None))

    def add_section_edge(self, queue: section_edge, destination_list:list):

        if not isinstance(queue,section_edge ):
            raise TypeError
        
        if type(destination_list) != list:
            raise TypeError
        
        if  len(destination_list) == 2 :
            if destination_list[0] == None or not isinstance(destination_list[0],qn_abstract_object ):
                raise TypeError
            if destination_list[1] is not None and not isinstance(destination_list[1],qn_abstract_object ):
                raise TypeError
        else:
            raise ValueError
 

        for x in destination_list:
            if x != None:  
                for y in self.queue_network:
                    if y[1] == x :
                        break
                else:
                    raise ValueError
            
        queue.set_environment ( self.sub_net_schedule, self.sub_net_send_to_next)
        self.queue_network.append(("SECTION",queue, destination_list, None))
    
    def event_enter(self, customer, time):
        """Trigeres the 'Enter' event

        Args:
            customer (object): The customer that enter to the queue
            time (float): The time the customer enter to the queue
        """
        
        # log the customer event 
        customer.add_event(self, "EVENT_ENTER_SUB_NT", time) 

        #senfd the event to the first queue in the subnetwork

        if len(self.queue_network[0]) != 0 :
            self.queue_network[0][1].event_enter(customer, time )
        else:
            raise ValueError     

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
                    pass 
            else :
                raise ValueError               
        else:
            raise ValueError


    def sub_net_send_to_next ( self, 
                        time, 
                      current_queue:qn_abstract_object , 
                      customer_leaving: customer, 
                      destination_queue_index:int = 0,
                      rejection_indicator:bool = False ):
        
        if not isinstance(current_queue, qn_abstract_object) :
            raise TypeError
        
        if not isinstance(customer_leaving, customer):
            raise TypeError
        
        if not isinstance(destination_queue_index, numbers.Integral) :
            raise TypeError
        
        for x in self.queue_network :
            if x[1] == current_queue :    
                if rejection_indicator == True:
                    # A rejected customer goes to the rejection destination inside
                    # the sub-network if there is one. Otherwise the sub-network as
                    # a whole rejects it, and the parent network applies the
                    # sub-network's own rejection destination (or drops it).
                    # It must never continue to the normal destination.
                    if x[3] != None :
                        self.schedule ("EVENT_ENTER_QUEUE", \
                                x[3], \
                                customer_leaving, \
                                time)
                    else:
                        self.send_to_next(time, self, customer_leaving, rejection_indicator = True)
                    return

                if x[2]  != None and destination_queue_index < len(x[2]) \
                    and x[2][destination_queue_index] is not None :

                    # the current queue has one or multiple successor and the destination queue exist
                    try :
                        self.schedule ("EVENT_ENTER_QUEUE", \
                                x[2][destination_queue_index], \
                                customer_leaving, \
                                time)
                                # self.scheduler.get_current_time())
                    except:
                        pass

                    break
                elif x[2]  != None and destination_queue_index >= len(x[2]) :
                    raise ValueError
        else:
            # the customer is leaving the sub system
            # log the customer event 
            customer_leaving.add_event(self, "EVENT_ENTER_SUB_NT",time) 
            self.send_to_next (time,  self, customer_leaving)
    
    def show (self, event):
        print("........time     :", event.time)
        print("........type     :", event.type)
        print("........queue    :", event.queue)
        print("........customer:", event.customer)
        print("\n")


if __name__ == '__main__':
   pass