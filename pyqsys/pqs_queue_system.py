from pyqsys.pqs_scheduler import scheduler
from pyqsys.pqs_generator import generator
from pyqsys.pqs_queue import queue
from pyqsys.pqs_flow_splitter import flow_splitter
from pyqsys.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_network_abstract_object import qn_abstract_object
from pyqsys.pqs_customer import customer
import numbers

class queue_system():
    def __init__(self):
        self.scheduler = scheduler()
        self.queue_network= []
        self.number_of_customers = 0
        self.mean_time_in_system =0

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

        queue.set_environment ( self.scheduler.schedule, self.send_to_next)
        self.queue_network.append(("GENERATOR",queue, destination_list, None))

    def add_sub_net(self, queue: qn_abstract_object, destination:qn_abstract_object = None, rejection_destination:qn_abstract_object = None):
        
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

        queue.set_environment ( self.scheduler.schedule, self.send_to_next)
        self.queue_network.append(("SUBNET",queue, destination_list,rejection_destination))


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

        queue.set_environment ( self.scheduler.schedule, self.send_to_next)
        self.queue_network.append(("QUEUE",queue, destination_list,rejection_destination))

    def add_splitter(self, queue : flow_splitter, destination_list: list):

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
            
        queue.set_environment ( self.scheduler.schedule, self.send_to_next)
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
            
        queue.set_environment ( self.scheduler.schedule, self.send_to_next)
        self.queue_network.append(("SECTION",queue, destination_list, None))
    

    def run(self, customer_number = 10):

        if type(customer_number) != int:
            raise TypeError
        
        if customer_number < 1 :
            raise ValueError

        i = 1

        # set the first event
        for x in self.queue_network :
            if x[0] == "GENERATOR":
               self.scheduler.schedule("EVENT_GENERATE", x[1], None, 0) 

        # start dispatching the events
        while self.scheduler.get_event_number() != 0  and i <= customer_number :

            # get the first event
            ev = self.scheduler.get_next_event()

            # for testing only
            try :
                if ev.customer.UUID == 23:
                    pass
            except:
                pass

            if ev.type == "EVENT_GENERATE" :
                ev.queue.event_generate(ev.time)
                i = i+1
            elif ev.type == "EVENT_ENTER_QUEUE":
                ev.queue.event_enter(ev.customer, ev.time)
            elif ev.type == "EVENT_START_PROC":
                ev.queue.event_start(ev.customer, ev.time)
            elif ev.type == "EVENT_DELTA_T_PROC":
                ev.queue.event_delta_t(ev.customer, ev.time)
            elif ev.type == "EVENT_END_PROC":
                ev.queue.event_end(ev.customer, ev.time) 
            elif ev.type == "EVENT_REJECT_ENTER":
                ev.queue.event_reject(ev.customer, ev.time)   
            elif ev.type == "EVENT_DISPATCH_SUB_NT":
                ev.queue.event_dispatch(ev.customer, ev.time, ev.additional_data)             
            else:
                pass

    def send_to_next ( self,
                      time, 
                      current_queue:qn_abstract_object , 
                      customer_leaving: customer, 
                      destination_queue_index:int = 0,
                      rejection_indicator:bool = False):
        
        if not isinstance(current_queue, qn_abstract_object) :
            raise TypeError
        
        if not isinstance(customer_leaving, customer):
            raise TypeError
        
        if not isinstance(destination_queue_index, numbers.Integral) :
            raise TypeError
        
        for x in self.queue_network :
            if x[1] == current_queue :
                
                if rejection_indicator == True:
                    if x[3] != None :
                        self.scheduler.schedule ("EVENT_ENTER_QUEUE", \
                                x[3], \
                                customer_leaving, \
                                self.scheduler.get_current_time()) 
                                               

                if x[2]  != None and destination_queue_index < len(x[2]) \
                    and x[2][destination_queue_index] is not None :

                    # the current queue has one or multiple successor and the destination queue exist
                    try :
                        self.scheduler.schedule ("EVENT_ENTER_QUEUE", \
                                x[2][destination_queue_index], \
                                customer_leaving, \
                                self.scheduler.get_current_time())
                    except:
                        pass

                    break
                elif x[2]  != None and destination_queue_index >= len(x[2]) :
                    raise ValueError
        else:
            # the customer is leaving the system
            pass
    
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
    q1 = queue("QUEUE1",serverCapacity = 1,serviceProcess="M",distribution_param=service_param,stat_indicator= True)
    qs.add_queue(q1,section )

    qs.add_section_edge(section, [q1, None])

    qs.run(100)

    Shape1, shape2 = q1.get_stat()
    print(qs.scheduler.event_list)
    pass

 