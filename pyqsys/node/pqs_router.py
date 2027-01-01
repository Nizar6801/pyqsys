from numpy import random

from pyqsys.node.pqs_queue_network_abstract_object import Node
from pyqsys.node.routing import join_idle, join_shortest, sample_lines

POLICIES = ("shortest_queue", "round_robin", "jiq", "jsq_d")
JIQ_FALLBACKS = ("shortest_queue", "random")
# policies that look at the destinations, which must then be queues
STATE_POLICIES = ("shortest_queue", "jiq", "jsq_d")


class Router(Node):
    """Sends each incoming customer to one of several nodes, chosen by a policy
    that looks at the state of the network (unlike FlowSplitter, which draws
    at random with fixed probabilities):

    - "shortest_queue": join the shortest queue (JSQ), the destination with the
      fewest customers (waiting or being served); ties are broken at random.
    - "round_robin": the destinations in turn: 1, 2, ..., n, 1, 2, ...
    - "jiq": join the idle queue, a destination with a free server and nobody
      waiting (several: at random). When there is none, jiq_fallback decides:
      "shortest_queue" (default) or "random" (any destination, the textbook rule).
    - "jsq_d": the power of d choices, JSQ(d). Draw d different destinations at
      random and join the shortest of them (ties at random). d defaults to 2
      and must not exceed the number of destinations.

    Except for round robin, the destinations must be queues (Queue or PSQueue).
    The seed drives every random choice (ties, JSQ(d) samples, JIQ fallback).

    Add it with QueueSystem.add_router(router, [destinations]).
    """

    def __init__(self, name, policy="shortest_queue", seed=None, d=None, jiq_fallback=None):
        super(Router, self).__init__(name)
        if policy not in POLICIES:
            raise ValueError("router '%s': unknown policy %r (use %s)"
                             % (name, policy, ", ".join(POLICIES)))
        if d is not None and policy != "jsq_d":
            raise ValueError("router '%s': d is only used with the jsq_d policy" % name)
        if jiq_fallback is not None and policy != "jiq":
            raise ValueError("router '%s': jiq_fallback is only used with the jiq policy" % name)
        if policy == "jsq_d":
            d = 2 if d is None else d
            if isinstance(d, bool) or not isinstance(d, int) or d < 1:
                raise ValueError("router '%s': d must be a whole number >= 1, got %r" % (name, d))
        if policy == "jiq":
            jiq_fallback = "shortest_queue" if jiq_fallback is None else jiq_fallback
            if jiq_fallback not in JIQ_FALLBACKS:
                raise ValueError("router '%s': unknown jiq_fallback %r (use %s)"
                                 % (name, jiq_fallback, ", ".join(JIQ_FALLBACKS)))
        self.policy = policy
        self.d = d
        self.jiq_fallback = jiq_fallback
        self.rng = random.default_rng(seed)      # ties, samples, fallback
        self.destinations = []                   # set by the network (add_router)
        self._next = 0                           # round robin
        self._next_by_list = {}                  # round robin, other lists (class networks)

    def event_enter(self, customer, time):
        customer.add_event(self, "EVENT_ENTER_QUEUE", time)
        self.schedule("EVENT_END_PROC", self, customer, time)

    def event_end(self, customer, time):
        customer.add_event(self, "EVENT_ROUTE", time)
        # in a class network, the customer's class has its own list of destinations
        network = getattr(self, "_parent_network", None)
        destinations = (network.destinations_for(self, customer) if network is not None
                        else self.destinations)
        if destinations == self.destinations:        # the router's own list: as before
            index = self.choose()
        else:
            index = self.choose(destinations)
        self.send_to_next(time, self, customer, index)

    def choose(self, destinations=None):
        """Index of the destination for the next customer, among `destinations`
        (default: the router's own list)."""
        if destinations is None:
            destinations = self.destinations
        if self.policy == "round_robin":
            if destinations is self.destinations or destinations == self.destinations:
                index = self._next
                self._next = (self._next + 1) % len(destinations)
                return index
            key = tuple(id(node) for node in destinations)
            index = self._next_by_list.get(key, 0)
            self._next_by_list[key] = (index + 1) % len(destinations)
            return index
        lengths = [queue_length(node) for node in destinations]
        if self.policy == "shortest_queue":
            return join_shortest(lengths, self.rng)
        if self.policy == "jsq_d":
            sample = sample_lines(len(lengths), self.d, self.rng)
            return join_shortest(lengths, self.rng, sample)
        idle = [is_idle(node) for node in destinations]
        fallback = "jsq" if self.jiq_fallback == "shortest_queue" else "random"
        return join_idle(idle, lengths, self.rng, fallback)


def queue_length(node):
    """Customers in a queue, waiting or being served."""
    return len(node.list_waiting_customers) + len(node.list_customers_benning_served)


def is_idle(node):
    """True if a customer sent to this queue now would start at once: nobody
    waiting and a server free (not busy, broken or on vacation)."""
    if node.list_waiting_customers:
        return False
    if hasattr(node, "servers_available"):              # Queue
        return node._busy() < node.servers_available()
    return len(node.list_customers_benning_served) < node.server_capacity   # PSQueue
