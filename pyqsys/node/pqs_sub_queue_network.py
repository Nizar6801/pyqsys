from pyqsys.node.pqs_queue import Queue
from pyqsys.pqs_scheduler import SERVER_EVENTS
from pyqsys.node.pqs_timeshare_queue import PSQueue
from pyqsys.node.pqs_multi_queue import MultiQueue
from pyqsys.node.pqs_queue_network_abstract_object import Node


class SubNetwork(Node):
    """A network of nodes that behaves as one node (a "station") of its parent.

    Its nodes and their routing are kept by an inner QueueNetwork, the same class
    as the main network. The only difference: a customer with no destination
    left does not leave the system, it leaves the station and continues in the
    parent network (and a rejection with no rejection destination inside becomes
    a rejection by the station).

    A customer entering the station goes to the first node added to it.
    """

    def __init__(self, name):
        super(SubNetwork, self).__init__(name)
        # imported here: pqs_queue_network imports this module
        from pyqsys.pqs_queue_network import QueueNetwork
        self._network = QueueNetwork(self.sub_net_schedule, on_exit=self._leave)

    # the inner network's nodes, for code that reads them directly
    @property
    def queue_network(self):
        return self._network.queue_network

    @property
    def _routes(self):
        return self._network._routes

    def get_queue_by_name(self, queue_name):
        return self._network.get_queue_by_name(queue_name)

    # --- building the station -----------------------------------------------------

    def add_generator(self, queue, destination=None):
        """Refused: a sub-network is a station, it receives customers. A generator
        belongs to the main network, which sends its customers to the station.
        (Before 0.8.0 it was accepted but never started: it created no customer.)"""
        raise ValueError("sub-network '%s' cannot contain a generator: add the generator to the "
                         "main network, with this sub-network as its destination" % self.queue_name)

    def add_queue(self, queue, destination=None, rejection_destination=None):
        """Add a Queue or a PSQueue to the station."""
        if isinstance(queue, PSQueue):
            self._network.add_ps_queue(queue, destination, rejection_destination)
        elif isinstance(queue, Queue):
            self._network.add_queue(queue, destination, rejection_destination)
        else:
            raise TypeError("a sub-network's add_queue takes a Queue or a PSQueue, got %s"
                            % type(queue).__name__)

    def add_multi_queue(self, queue, destination=None, rejection_destination=None):
        self._network.add_multi_queue(queue, destination, rejection_destination)

    def add_class_switch(self, queue, destination=None):
        self._network.add_class_switch(queue, destination)

    def add_flow_splitter(self, queue, destination_list):
        self._network.add_flow_splitter(queue, destination_list)

    def add_router(self, queue, destination_list):
        self._network.add_router(queue, destination_list)

    def add_section_edge(self, queue, destination_list):
        self._network.add_section_edge(queue, destination_list)

    # --- events ----------------------------------------------------------------------

    def sub_net_schedule(self, event_type, queue, customer_event, time, additional_data=None):
        """Events of the inner nodes go through the parent's scheduler, wrapped in
        an EVENT_DISPATCH_SUB_NT addressed to the station."""
        additional_data = {"queue": queue, "event": event_type}
        return self.schedule("EVENT_DISPATCH_SUB_NT", self, customer_event, time, additional_data)

    def sub_net_send_to_next(self, time, current_queue, customer_leaving,
                             destination_queue_index=0, rejection_indicator=False):
        """Route a customer leaving one of the inner nodes (kept for existing code)."""
        self._network.send_to_next(time, current_queue, customer_leaving,
                                   destination_queue_index, rejection_indicator)

    def _leave(self, time, customer, rejected):
        """A customer with no destination left inside: it leaves the station."""
        if rejected:
            # rejected inside with nowhere to go: the station as a whole rejects it,
            # and the parent applies the station's own rejection destination
            self.send_to_next(time, self, customer, rejection_indicator=True)
        else:
            customer.add_event(self, "EVENT_EXIT_SUB_NT", time)
            self.send_to_next(time, self, customer)

    def event_enter(self, customer, time):
        """A customer enters the station: it goes to the first inner node."""
        customer.add_event(self, "EVENT_ENTER_SUB_NT", time)
        if self.queue_network:
            self.queue_network[0][1].event_enter(customer, time)
        else:
            raise ValueError("sub-network '%s' is empty: add nodes to it before running"
                             % self.queue_name)

    def event_dispatch(self, customer, time, additional_data):
        """Deliver an event wrapped by sub_net_schedule to the inner node."""
        if additional_data is None:
            raise ValueError("Sub-network '%s': dispatch without data" % self.queue_name)
        if "queue" not in additional_data or "event" not in additional_data:
            raise ValueError("Sub-network '%s': dispatch data needs 'queue' and 'event'"
                             % self.queue_name)
        node, event = additional_data["queue"], additional_data["event"]
        if event in SERVER_EVENTS:                 # no customer: a breakdown, ...
            node.event_server(event, time)
            return
        customer.add_event(self, "EVENT_DISPATCH_SUB_NT", time)
        if event == "EVENT_ENTER_QUEUE":
            node.event_enter(customer, time)
        elif event == "EVENT_START_PROC":
            node.event_start(customer, time)
        elif event == "EVENT_QUANTUM_END":
            node.event_quantum_t(customer, time)
        elif event == "EVENT_END_PROC":
            node.event_end(customer, time)
        elif event == "EVENT_REJECT_ENTER":
            node.event_reject(customer, time)
        elif event == "EVENT_RENEGE":
            node.event_renege(customer, time)
        else:
            raise ValueError("Unknown event type %r in sub-network '%s'" % (event, self.queue_name))
