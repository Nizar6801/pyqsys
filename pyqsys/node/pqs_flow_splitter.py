from numpy import random

from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

class FlowSplitter(qn_abstract_object):
    def __init__(self,
                 name,
                 probability_list,
                 seed=None):
        """
        Args:
            name (str): node name
            probability_list (list): probability of each destination, in order
            seed (int, optional): seed of the routing choices. With the same seed,
                a run makes the same choices (R2). None means unseeded.
        """
        super(flow_splitter, self).__init__(name)

        self.rng = random.default_rng(seed)

        # one probability per destination, each >= 0, adding up to 1
        if isinstance(probability_list, (str, bytes)) or not hasattr(probability_list, "__len__") \
                or len(probability_list) == 0:
            raise ValueError("flow_splitter '%s': probability_list must be a non-empty list" % name)
        for p in probability_list:
            if isinstance(p, bool) or not isinstance(p, (int, float)) or p < 0:
                raise ValueError("flow_splitter '%s': every probability must be a number >= 0, got %r"
                                 % (name, p))
        probability_somme = sum(probability_list)
        if abs(probability_somme - 1) > 1e-9:
            raise ValueError("flow_splitter '%s': the probabilities add up to %.10g instead of 1"
                             % (name, probability_somme))
        self.probability_list = [float(p) for p in probability_list]
        self.queue_indexes = list(range(len(self.probability_list)))

    def event_enter(self, customer, time):
        """Trigeres the 'Enter' event

        Args:
            customer (object): The customer that enter to the queue
            time (float): The time the customer enter to the queue
        """
        # log the customer event 
        customer.add_event(self, "EVENT_ENTER_QUEUE", time)

        self.schedule("EVENT_END_PROC", self, customer, time)

    def event_end(self, customer, time) :
        """Trigeres the 'End' event

        Args:
            customer (object): The customer that finished to be served
            time (float): The time the customer finished the service
        """

        # log the customer event
        customer.add_event(self, "EVENT_ROUTE", time)

        destination_queue_index = int(self.rng.choice(len(self.queue_indexes), p=self.probability_list))

        # move the customer that finished the processing to the next queue
        self.send_to_next ( time, self, customer, destination_queue_index )     


# Old name, kept so that existing code and .pqs files keep working
flow_splitter = FlowSplitter
