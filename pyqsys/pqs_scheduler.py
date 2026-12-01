from collections import namedtuple
from operator import attrgetter
from bisect import bisect, insort
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

class scheduler():
    def __init__(self):
        self.event_tuple = namedtuple ('event_tuple', ('time','type','queue', 'customer','additional_data'))
        self.event_list =[]
        self.critairia = attrgetter('time')
        self.time = 0

    def schedule( self, event_type: str, queue :qn_abstract_object , customer_event : customer, time :float, additional_data :dict = None):
        """ Add a new event in the scheduler

        Args:
            event_type (STR): the event type 
            queue (OBJ): the queue that will receive the event
            customer (OBJ): the customer involved by the event or 'None'
            time (Float): the time when the event will be triggred
            additional_data (DICT): additional data needed to dispach the event inside a sub-Network
        """
        if not isinstance (queue, qn_abstract_object):
            raise TypeError("events must target a node, got %s" % type(queue).__name__)
        if customer_event is not None and not isinstance(customer_event , customer) :
            raise TypeError("expected a customer or None, got %s" % type(customer_event).__name__)
        if time < 0 :
            raise ValueError("cannot schedule an event at a negative time (%r)" % (time,))
         
        new_event = self.event_tuple(time, event_type, queue, customer_event,additional_data  )
        insort(self.event_list,new_event, key=self.critairia )

    def get_next_event(self):
        """Pull the next event to be triggered

        Returns:
            OBJ: the event to be triggred
        """
        if len(self.event_list)== 0:
            return None
        else:
            ev = self.event_list.pop(0)
            self.time =  ev.time
            return ev
        
    def get_event_count(self):
        """returns the number of event in the scheduler

        Returns:
            int: the number of events in the scheduler, 0 if there is no event
        """
        return len(self.event_list)
    
    def get_current_time(self):
        """returns the time of the system, T0 = 0 when it start running

        Returns:
            int: the time of the last event pulled 
        """
        return self.time
        
    def get_event_list_printable(self):
        event_list_str=""
        for ev in self.event_list : 
            ev_str= "Time: "+str( ev.time) + \
                " Type: "+str(ev.type) + \
                " Queue: "+str(ev.queue) +\
                " customer: "+str(ev.customer) + "\n"
            event_list_str = event_list_str + ev_str
        return event_list_str


if __name__ == '__main__':
    sche = scheduler()
    sche.schedule("TYPE1", "queue1", "customer1", 0)
    sche.schedule("TYPE2", "queue1", "customer1", 10)
    sche.schedule("TYPE3", "queue1", "customer1", 5)

    ev = sche.get_next_event()
    print(ev)
    print("........time     :", ev.time)
    print("........type     :", ev.type)
    print("........queue    :", ev.queue)
    print("........customer:", ev.customer)
    print(sche.get_next_event())
    print(sche.get_next_event())
    print(sche.get_next_event())


        
