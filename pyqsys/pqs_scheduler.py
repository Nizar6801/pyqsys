import heapq
import itertools
from collections import namedtuple

from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object


Event = namedtuple('event_tuple', ('time', 'type', 'queue', 'customer', 'additional_data'))

# events of the servers themselves (breakdowns, repairs, vacations): they go on
# for ever, with or without customers
SERVER_EVENTS = frozenset(("EVENT_BREAKDOWN", "EVENT_REPAIR", "EVENT_VACATION_END"))


def _kind(event):
    """'generate', 'server' or 'customer'."""
    event_type = event.type
    if event_type == "EVENT_DISPATCH_SUB_NT" and event.additional_data:
        event_type = event.additional_data["event"]
    if event_type == "EVENT_GENERATE":
        return "generate"
    return "server" if event_type in SERVER_EVENTS else "customer"


class Scheduler():
    """The future event list of a simulation.

    A binary heap: scheduling and taking the next event cost O(log n), whatever
    the number of pending events (the sorted list used before cost O(n)).
    Events with the same time come out in the order they were scheduled.
    """

    def __init__(self):
        self.event_tuple = Event
        # heap of (time, sequence number, event); the sequence number keeps
        # first-scheduled-first order between events with the same time
        self._heap = []
        self._sequence = itertools.count()
        self.time = 0
        # pending events about customers (not creations, not server events)
        self._customer_events = 0

    @property
    def event_list(self):
        """The pending events in the order they will be processed (a copy)."""
        return [entry[2] for entry in sorted(self._heap)]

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

        event = Event(time, event_type, queue, customer_event, additional_data)
        heapq.heappush(self._heap, (time, next(self._sequence), event))
        if _kind(event) == "customer":
            self._customer_events += 1

    def get_next_event(self):
        """Pull the next event to be triggered

        Returns:
            OBJ: the event to be triggred, or None if there is none
        """
        if not self._heap:
            return None
        event = heapq.heappop(self._heap)[2]
        self.time = event.time
        if _kind(event) == "customer":
            self._customer_events -= 1
        return event

    def next_event_time(self):
        """Time of the next event, without removing it (None if there is none)."""
        return self._heap[0][0] if self._heap else None

    def get_event_count(self):
        """returns the number of event in the scheduler

        Returns:
            int: the number of events in the scheduler, 0 if there is no event
        """
        return len(self._heap)

    def customer_event_count(self):
        """Pending events about customers: neither creations nor server events."""
        return self._customer_events

    def get_current_time(self):
        """returns the time of the system, T0 = 0 when it start running

        Returns:
            float: the time of the last event pulled
        """
        return self.time

    def get_event_list_printable(self):
        return "".join("Time: %s Type: %s Queue: %s customer: %s\n"
                       % (ev.time, ev.type, ev.queue, ev.customer)
                       for ev in self.event_list)


# Old name, kept so that existing code and .pqs files keep working
scheduler = Scheduler
