from pyqsys.pqs_distribution import distribution, random_generator
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

class Generator(qn_abstract_object):
    def __init__(self, 
                 name:str,
                 generation_process: distribution = distribution.M,
                 distribution_param=None):

        super(generator, self).__init__(name)

        self.customer_id = 0

        self.rnd_generator = random_generator(generation_process, **(distribution_param or {}))

    def event_generate(self, time):
        consummmer_obj = customer(self.customer_id)
        self.customer_id += 1

        # log the customer event processing  
        consummmer_obj.add_event(self, "EVENT_GENERATE", time)
                            
        # schedule another generation event
        self.schedule("EVENT_GENERATE", self, None, time + self.rnd_generator.get_random())  # to be changed
         
        self.send_to_next (time, self, consummmer_obj)


# Old name, kept so that existing code and .pqs files keep working
generator = Generator