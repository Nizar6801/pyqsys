from numpy import random

from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

POLICIES = ("shortest_queue", "round_robin")


class Router(qn_abstract_object):
    """Sends each incoming customer to one of several nodes, chosen by a policy
    that looks at the state of the network (unlike FlowSplitter, which draws
    at random with fixed probabilities):

    - "shortest_queue": join the shortest queue, the destination with the fewest
      customers (waiting or being served); ties are broken at random. Its
      destinations must be queues (Queue or PSQueue).
    - "round_robin": the destinations in turn: 1, 2, ..., n, 1, 2, ...

    Add it with QueueSystem.add_router(router, [destinations]).
    """

    def __init__(self, name, policy="shortest_queue", seed=None):
        super(Router, self).__init__(name)
        if policy not in POLICIES:
            raise ValueError("router '%s': unknown policy %r (use %s)"
                             % (name, policy, ", ".join(POLICIES)))
        self.policy = policy
        self.rng = random.default_rng(seed)      # to break ties
        self.destinations = []                   # set by the network (add_router)
        self._next = 0                           # round robin

    def event_enter(self, customer, time):
        customer.add_event(self, "EVENT_ENTER_QUEUE", time)
        self.schedule("EVENT_END_PROC", self, customer, time)

    def event_end(self, customer, time):
        customer.add_event(self, "EVENT_ROUTE", time)
        self.send_to_next(time, self, customer, self.choose())

    def choose(self):
        """Index of the destination for the next customer."""
        if self.policy == "round_robin":
            index = self._next
            self._next = (self._next + 1) % len(self.destinations)
            return index
        lengths = [queue_length(node) for node in self.destinations]
        shortest = min(lengths)
        candidates = [i for i, n in enumerate(lengths) if n == shortest]
        if len(candidates) == 1:
            return candidates[0]
        return candidates[int(self.rng.integers(len(candidates)))]


def queue_length(node):
    """Customers in a queue, waiting or being served."""
    return len(node.list_waiting_customers) + len(node.list_customers_benning_served)


# Same naming as the other node types
router = Router
