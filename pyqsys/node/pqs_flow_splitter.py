from numpy import random

from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

def _check_probabilities(name, probabilities, what="probability_list"):
    """A non-empty list of numbers >= 0 adding up to 1, as floats."""
    if isinstance(probabilities, (str, bytes)) or not hasattr(probabilities, "__len__") \
            or len(probabilities) == 0:
        raise ValueError("flow_splitter '%s': %s must be a non-empty list" % (name, what))
    for p in probabilities:
        if isinstance(p, bool) or not isinstance(p, (int, float)) or p < 0:
            raise ValueError("flow_splitter '%s': every probability must be a number >= 0, got %r"
                             % (name, p))
    total = sum(probabilities)
    if abs(total - 1) > 1e-9:
        raise ValueError("flow_splitter '%s': the probabilities %sadd up to %.10g instead of 1"
                         % (name, "" if what == "probability_list" else "of %s " % what, total))
    return [float(p) for p in probabilities]


class FlowSplitter(qn_abstract_object):
    def __init__(self,
                 name,
                 probability_list=None,
                 seed=None,
                 class_probabilities=None):
        """
        Args:
            name (str): node name
            probability_list (list): probability of each destination, in order
            seed (int, optional): seed of the routing choices. With the same seed,
                a run makes the same choices (R2). None means unseeded.
            class_probabilities (dict, optional): routing by customer class,
                {class: [probability of each destination]}. A customer whose class
                is not listed uses probability_list (which is then optional only
                if every class that comes is listed).
        """
        super(flow_splitter, self).__init__(name)

        self.rng = random.default_rng(seed)

        if probability_list is None and not class_probabilities:
            raise ValueError("flow_splitter '%s': give a probability_list or class_probabilities"
                             % name)
        self.probability_list = (_check_probabilities(name, probability_list)
                                 if probability_list is not None else None)
        self.class_probabilities = {}
        if class_probabilities:
            if not isinstance(class_probabilities, dict):
                raise ValueError("flow_splitter '%s': class_probabilities must be a dict "
                                 "{class: [probabilities]}" % name)
            for cls, probabilities in class_probabilities.items():
                self.class_probabilities[cls] = _check_probabilities(
                    name, probabilities, "class %r" % (cls,))
        lengths = {len(p) for p in [self.probability_list, *self.class_probabilities.values()]
                   if p is not None}
        if len(lengths) != 1:
            raise ValueError("flow_splitter '%s': every probability list must have one entry "
                             "per destination (got lengths %s)" % (name, sorted(lengths)))
        self.destination_count = lengths.pop()
        self.queue_indexes = list(range(self.destination_count))

    def _probabilities_for(self, customer):
        cls = getattr(customer, "customer_class", None)
        if cls in self.class_probabilities:
            return self.class_probabilities[cls]
        if self.probability_list is None:
            raise ValueError("flow_splitter '%s' has no probabilities for customer class %r"
                             % (self.queue_name, cls))
        return self.probability_list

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

        destination_queue_index = int(self.rng.choice(self.destination_count,
                                                      p=self._probabilities_for(customer)))

        # move the customer that finished the processing to the next queue
        self.send_to_next ( time, self, customer, destination_queue_index )     


# Old name, kept so that existing code and .pqs files keep working
flow_splitter = FlowSplitter
