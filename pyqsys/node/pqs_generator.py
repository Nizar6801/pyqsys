from pyqsys.pqs_distribution import distribution, random_generator
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

class Generator(qn_abstract_object):
    def __init__(self, 
                 name:str,
                 generation_process: distribution = distribution.M,
                 distribution_param=None,
                 customer_class=None,
                 priority=0):
        """
        customer_class: label given to every customer created here (e.g. "A");
            summary() then reports W, Wq and throughput for each class.
        priority: priority of these customers for the PRIO / PRIO_PREEMPTIVE
            disciplines. Lower numbers are served first (0 before 1).
        """
        super(generator, self).__init__(name)

        if isinstance(priority, bool) or not isinstance(priority, (int, float)):
            raise TypeError("priority must be a number, got %s" % type(priority).__name__)
        self.customer_class = customer_class
        self.priority = priority
        self.customer_id = 0

        self.rnd_generator = random_generator(generation_process, **(distribution_param or {}))

    def event_generate(self, time):
        consummmer_obj = customer(self.customer_id, self.customer_class, self.priority)
        self.customer_id += 1

        # log the customer event processing  
        consummmer_obj.add_event(self, "EVENT_GENERATE", time)
                            
        # schedule another generation event
        self.schedule("EVENT_GENERATE", self, None, time + self.rnd_generator.get_random())  # to be changed
         
        self.send_to_next (time, self, consummmer_obj)


# Old name, kept so that existing code and .pqs files keep working
generator = Generator