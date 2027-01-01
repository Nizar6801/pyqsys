from pyqsys.pqs_scheduler import Scheduler, SERVER_EVENTS
from pyqsys.node.pqs_generator import Generator
from pyqsys.node.pqs_queue import Queue
from pyqsys.node.pqs_flow_splitter import FlowSplitter
from pyqsys.node.pqs_nt_section_edge import SectionEdge
from pyqsys.node.pqs_queue_network_abstract_object import Node
from pyqsys.pqs_customer import Customer
from pyqsys.node.pqs_sub_queue_network import SubNetwork

from pyqsys.lang import pqs
from pyqsys.pqs_queue_network import QueueNetwork

import numbers
from collections import namedtuple

from numpy import random

SimulationEvent = namedtuple("SimulationEvent", ("time", "type", "node", "customer"))
SimulationEvent.__doc__ = "An event reported to the callbacks of QueueSystem.add_listener()."


def _check_run_length(customer_number, until):
    """A run needs a stopping rule: there is no default length, because a short
    default would give results that look valid but are mostly noise."""
    if customer_number is None and until is None:
        raise ValueError("say when the run stops: customer_number=... (customers "
                         "to generate) or until=... (simulated time)")


def _check_time_limit(name, value):
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("%s must be a number, got %s" % (name, type(value).__name__))
    if value <= 0:
        raise ValueError("%s must be > 0, got %r" % (name, value))


# network_times(): no filter on the class (None is a class value: no class)
_ALL = object()


def _network_measures(exits, warmup, end_time):
    """W (and its spread), throughput, departures, lost and loss_probability of
    a list of (created, left, lost, class at creation, class at exit)."""
    from pyqsys.node.pqs_queue import _mean, spread
    duration = end_time - warmup
    done = [(c, t) for c, t, lost, *_ in exits if not lost and warmup <= t <= end_time]
    lost = sum(1 for _, t, l, *_ in exits if l and warmup <= t <= end_time)
    times = [t - c for c, t in done if c >= warmup]
    left = len(done) + lost
    return {"W": _mean(times), **spread("W", times),
            "throughput": len(done) / duration,
            "departures": len(done), "lost": lost,
            "loss_probability": lost / left if left else None,
            "customers_measured": len(times)}


class QueueSystem():
    def __init__(self, seed=None):
        """
        Args:
            seed (int, optional): seed of the random choices the system itself
                makes: where run_CQN places the initial customers (R3). The
                nodes have their own seeds. None means unseeded.
        """
        self.rng = random.default_rng(seed)
        self.scheduler = Scheduler()
        # end of the simulated period, set by run() and run_CQN()
        self.end_time = None
        # live callbacks: (callback, set of event types or None for all)
        self._listeners = []
        self._stop_requested = False
        self.queue_network= QueueNetwork(self.scheduler.schedule, on_exit=self._customer_left)
        # (time created, time left, lost, class at creation, class at exit) of every
        # customer that left the network
        self._exits = []
        # the ClassNetwork objects given to add_routes, by class
        self._class_network_objects = {}

    def add_generator( self, node :Generator , destination : Node):
        """Add a new node of type 'generator' to the queue Network

        Args:
            queue (generator): the instance of generator to be added
            destination (qn_abstract_object): The destination node is the node that determines where 
            the customer will go next after it is generated. 

        Raises:
            TypeError: If the node to add is not of type generator
            ValueError: If the destination queue is None
            TypeError: If the destination queue instance is not inherited from 'qn_abstract_object'
        """
        
        self.queue_network.add_generator(node, destination)

    def add_sub_network(self, node: SubNetwork, destination:Node = None, rejection_destination:Node = None):
        """Add a new node of type 'queue' to the queue Network

        Args:
            queue (sub_network): Queue to be added
            
            destination (sub_network, optional): The destination node is the node that determines where 
            the customer will go next after they finish their service at the current node. If the destination 
            node is set to None, it means that the customer has completed their journey and will leave the system.
            
            rejection_destination (qn_abstract_object, optional): The rejection_destination node is the node that 
            determines where the customer will go if no place is available in the waiting room. If the rejection_destination 
            node is set to None, it means that the customer will leave the system.

        Raises:
            TypeError: If the node to add is not of type sub_network
            TypeError: If the destination is not inherited from qn_abstract_object class
            TypeError: If the rejection_destination is not inherited from qn_abstract_object class
        """

        self.queue_network.add_sub_network(node,destination,rejection_destination)

    def add_queue(self, node: Queue, destination:Node = None, rejection_destination:Node = None):
        """Add a new node of type 'queue' to the queue Network

        Args:
            queue (qn_abstract_object): Queue to be added
            
            destination (qn_abstract_object, optional): The destination node is the node that determines where 
            the customer will go next after they finish their service at the current node. If the destination 
            node is set to None, it means that the customer has completed their journey and will leave the system.
            
            rejection_destination (qn_abstract_object, optional): The rejection_destination node is the node that 
            determines where the customer will go if no place is available in the waiting room. If the rejection_destination 
            node is set to None, it means that the customer will leave the system.

        Raises:
            TypeError: If the node to add is not of type queue
            TypeError: If the destination is not inherited from qn_abstract_object class
            TypeError: If the rejection_destination is not inherited from qn_abstract_object class
        """

        self.queue_network.add_queue(node,destination,rejection_destination)

    def add_ps_queue(self, node: Queue, destination:Node = None, rejection_destination:Node = None):
        """Add a new node of type 'queue' to the queue Network

        Args:
            queue (qn_abstract_object): Queue to be added
            
            destination (qn_abstract_object, optional): The destination node is the node that determines where 
            the customer will go next after they finish their service at the current node. If the destination 
            node is set to None, it means that the customer has completed their journey and will leave the system.
            
            rejection_destination (qn_abstract_object, optional): The rejection_destination node is the node that 
            determines where the customer will go if no place is available in the waiting room. If the rejection_destination 
            node is set to None, it means that the customer will leave the system.

        Raises:
            TypeError: If the node to add is not of type queue
            TypeError: If the destination is not inherited from qn_abstract_object class
            TypeError: If the rejection_destination is not inherited from qn_abstract_object class
        """

        self.queue_network.add_ps_queue(node,destination,rejection_destination)

    def add_flow_splitter(self, node : FlowSplitter, destination_list: list):
        """Add a new node of type 'flow_splitter' to the queue Network.

        Args:
            queue (flow_splitter): The node to be added, it should be of type flow_splitter
            destination_list (list): The destination_list provides the nodes to which the client could be re-directed. 
            The  destination node is randomly selected based on the probabilities associated with each node of 
            the listan

        Raises:
            TypeError: If the Node is not an istance of flow_splitter class
            TypeError: If destination_list is not a list 
            TypeError: If all the elements of the destination_list are not inherited from n_abstract_object class
            ValueError: If the destination_list is empty
            ValueError: If all the elements of the destination_list are not aleady added in the network
        """
        self.queue_network.add_flow_splitter(node, destination_list)

    def add_multi_queue(self, node, destination: Node = None, rejection_destination: Node = None):
        """Add a MultiQueue (n waiting lines served by m servers). destination:
        the next node after service (None: the customer leaves);
        rejection_destination: where rejected customers go (None: they leave)."""
        self.queue_network.add_multi_queue(node, destination, rejection_destination)

    def add_class_switch(self, node, destination: Node = None):
        """Add a ClassSwitch (it changes the class of the customers going through
        it), with the next node (None: they leave). With class networks, the
        switch is placed in them instead (ClassNetwork.add_class_switch)."""
        self.queue_network.add_class_switch(node, destination)

    def add_router(self, node, destination: list):
        """Add a Router (state-dependent routing: shortest queue, round robin, JIQ, JSQ(d))
        with the list of nodes it chooses from. They must already be added."""
        self.queue_network.add_router(node, destination)

    def add_section_edge(self, node: SectionEdge, destination:list):
        """Add a new node of type 'section_edge' to the queue Network. 
        The section_edge consists of two parts: the beginning edge and the ending edge of the section.

        Args:
            node (section_edge): the node to be added.
            destination_list (list): The first destination is the first node after the start edge. The second destination on the list, 
            is the first node outside the section (after the end adge) where the customer will go next after once he leafs the section.
            the end edge could be None, if it is also the end of the Network.

        Raises:
            TypeError: If node to be added is not of type section_edge
            TypeError: if destination_list is not of type List
            TypeError: If the first element of the list is not inhereted from qn_abstract_object or is None
            TypeError: If the second element of the list is not inhereted from qn_abstract_object ( None is accepted)
            ValueError: If the len of the destination_list is different of 2
            ValueError: If all the elements of the destination_list are not aleady added in the network
        """

        self.queue_network.add_section_edge(node,destination)
    
    def add_routes(self, class_network):
        """Add the network of one customer class (a ClassNetwork): its customers are
        then routed by its links, whatever the nodes' own destinations.

        The queues (Queue, PSQueue, MultiQueue, SubNetwork) must be in the system
        already; the generators, flow splitters, routers and section edges of the
        class network are added to it if they are not. A class gets its network
        once: to change it, build a new QueueSystem. See
        Documentation/design/design_class_networks.md.

        Raises:
            TypeError, ValueError: a class that already has a network, a node of the
                wrong kind or not in the system, a generator of another class, a
                destination outside the class network, ...
        """
        self.queue_network.add_class_network(class_network)
        self._class_network_objects[class_network.customer_class] = class_network

    def class_networks(self):
        """{class: ClassNetwork} of the classes that have their own network."""
        return dict(self._class_network_objects)

    def load_string(self, content_string):
        """Load a model written in the .pqs format (Documentation/6_pqs_format.md)
        and add its nodes to this system, and its class networks
        (<Network%"card">: see class_networks()).

        Raises:
            pyqsys.ParserException (a ValueError): a problem in the model, with its line.
        """
        for class_network in pqs.load(content_string, self.queue_network):
            self._class_network_objects[class_network.customer_class] = class_network

    def load_file(self, file_name):
        """Load a model from a .pqs file.

        Raises:
            OSError (e.g. FileNotFoundError): if the file cannot be read. It used to
                be ignored silently, leaving an empty model (E2).
        """
        with open(file_name, encoding="utf-8") as fhand:
            content_string = fhand.read()
        self.load_string(content_string)

    def run_CQN(self, initial_customer_number: int, execution_time : float, start_nodes=None):
        """Run a closed network: a fixed population circulates, nobody arrives or leaves.

        Args:
            initial_customer_number: the population.
            execution_time: the simulated time to run.
            start_nodes: the nodes where the customers are placed at time 0, each
                customer on one of them chosen at random (seeded by
                QueueSystem(seed=...)). Default: every queue and sub-network.
        """

        if isinstance(initial_customer_number, bool) or not isinstance(initial_customer_number, int):
            raise TypeError("initial_customer_number must be an int, got %s" % type(initial_customer_number).__name__)
        
        if initial_customer_number < 1 :
            raise ValueError("initial_customer_number must be >= 1, got %r" % (initial_customer_number,))
        
        if isinstance(execution_time, bool) or not isinstance(execution_time, (int, float)):
            raise TypeError("execution_time must be a number, got %s" % type(execution_time).__name__)
        
        if execution_time <= 0 :
            raise ValueError("execution_time must be > 0, got %r" % (execution_time,))
        
        if self.queue_network._class_networks:
            raise NotImplementedError("class networks are not supported in closed networks yet")

        # set the first event
        # where the customers can start: queues and sub-networks (stations)
        if start_nodes is None:
            queue_list = [x[1] for x in self.queue_network.queue_network
                          if x[0] in ("QUEUE", "SUBNET")]
        else:
            queue_list = list(start_nodes)
            for node in queue_list:
                if node not in self.queue_network._routes:
                    raise ValueError("start node '%s' is not part of the network"
                                     % getattr(node, "queue_name", node))
        if not queue_list:
            raise ValueError("a closed network needs at least one queue or sub-network "
                             "to place its customers on")

        for i in range ( 0, initial_customer_number) :
            # create a customer
            ref_queue = queue_list[int(self.rng.integers(len(queue_list)))]

            consummmer_obj = Customer(i)
            
            # log the customer event processing  
            consummmer_obj.add_event(ref_queue, "EVENT_GENERATE", 0)
            
            self.scheduler.schedule("EVENT_ENTER_QUEUE", ref_queue, consummmer_obj, 0)  # to be changed

        # start dispatching the events
        self._start_servers()
        self._dispatch_until(until=execution_time)

    def run(self, customer_number = None, until = None, drain = False):
        """Run the simulation of the queue network.

        Args:
            customer_number (int, optional): stop once this many customers have
                been generated (all generators together). With batch arrivals,
                the last batch is created whole, so there may be a few more.
            until (number, optional): stop at this simulated time: events after
                it are not processed.
            Give at least one of them: there is no default length (before
            0.4.0 it was 10 customers, far too few for reliable results).
            With both, it stops at whichever comes first.
            drain (bool): once the run stops, create no new customer but keep
                going until every customer in the system has left, so that all
                of them are measured.

        After the run, end_time holds the end of the simulated period: `until`
        if it was given and reached, otherwise the time of the last event
        (with drain: the last departure, if later).
        """
        _check_run_length(customer_number, until)

        if customer_number is not None:
            if isinstance(customer_number, bool) or not isinstance(customer_number, int):
                raise TypeError("customer_number must be an int, got %s" % type(customer_number).__name__)
            if customer_number < 1 :
                raise ValueError("customer_number must be >= 1, got %r" % (customer_number,))
        _check_time_limit("until", until)

        self.queue_network.check_class_networks()

        # set the first event
        self._start_servers()
        for x in self.queue_network.queue_network :
            if x[0] == "GENERATOR":
               self.scheduler.schedule("EVENT_GENERATE", x[1], None, 0) 

        self._dispatch_until(until=until, customer_number=customer_number, drain=drain)

    def _dispatch_until(self, until=None, customer_number=None, drain=False):
        """Process events in time order until the time limit, the number of
        generated customers, or the end of the event list."""
        generated = 0
        last_time = self.scheduler.get_current_time()
        reached_time_limit = False
        self._stop_requested = False
        while self.scheduler.get_event_count() != 0:
            if customer_number is not None and generated >= customer_number:
                break
            if until is not None and self.scheduler.next_event_time() > until:
                reached_time_limit = True
                break
            ev = self.scheduler.get_next_event()
            notification = self._notification(ev) if self._listeners else None
            self._dispatch(ev)
            last_time = ev.time
            if ev.type == "EVENT_GENERATE":
                generated += getattr(ev.queue, "last_batch", 1)
            if notification is not None:
                self._notify(notification)
                if self._stop_requested:
                    break
        else:
            # no event left: with a time limit, the system just stays idle until it
            reached_time_limit = until is not None
        self.end_time = until if reached_time_limit else last_time

        if drain and not self._stop_requested:
            self._drain()

    def _queue_nodes(self, entries=None):
        """Every node of the network, sub-networks included."""
        for entry in (self.queue_network.queue_network if entries is None else entries):
            yield entry[1]
            if entry[0] == "SUBNET":
                yield from self._queue_nodes(entry[1].queue_network)

    def _start_servers(self):
        """Schedule the first breakdowns and vacations (once per system)."""
        for node in self._queue_nodes():
            if hasattr(node, "start_servers"):
                node.start_servers(self.scheduler.get_current_time())

    def _system_empty(self):
        """No customer in any queue (waiting, in service or blocked)."""
        return not any(getattr(node, "list_waiting_customers", None) or
                       getattr(node, "list_customers_benning_served", None)
                       for node in self._queue_nodes())

    def _drain(self):
        """Let the customers in the system finish: process every remaining event
        except the creation of new customers. Server events (breakdowns,
        vacations) go on for ever: the drain stops when only they are left and
        no customer is in the system."""
        while self.scheduler.get_event_count() != 0:
            if self.scheduler.customer_event_count() == 0 and self._system_empty():
                break
            ev = self.scheduler.get_next_event()
            if ev.type == "EVENT_GENERATE":
                continue            # no new customer
            notification = self._notification(ev) if self._listeners else None
            self._dispatch(ev)
            self.end_time = max(self.end_time, ev.time)
            if notification is not None:
                self._notify(notification)
                if self._stop_requested:
                    break

    # --- live callbacks ---------------------------------------------------------

    def add_listener(self, callback, event_types=None):
        """Call callback(event) after each event of the simulation.

        event is a SimulationEvent with: time, type (e.g. "EVENT_ENTER_QUEUE",
        "EVENT_START_PROC", "EVENT_END_PROC", "EVENT_REJECT_ENTER", "EVENT_RENEGE",
        "EVENT_GENERATE", "EVENT_QUANTUM_END", "EVENT_BREAKDOWN", "EVENT_REPAIR",
        "EVENT_VACATION_END"), node and customer (None for EVENT_GENERATE and
        the server events). Events inside a sub-network are reported with the inner
        node. event_types: an iterable of types to receive (default: all).
        The callback may call stop() to end the run after this event.
        Returns the callback, for remove_listener().
        """
        types = frozenset(event_types) if event_types is not None else None
        self._listeners.append((callback, types))
        return callback

    def remove_listener(self, callback):
        """Stop calling a callback added with add_listener()."""
        self._listeners = [(c, t) for c, t in self._listeners if c is not callback]

    def stop(self):
        """End the current run after the event being processed (for callbacks)."""
        self._stop_requested = True

    def _notification(self, ev):
        """The SimulationEvent to report for a scheduler event, or None."""
        event_type, node = ev.type, ev.queue
        if event_type == "EVENT_DISPATCH_SUB_NT" and ev.additional_data:
            event_type, node = ev.additional_data["event"], ev.additional_data["queue"]
        if event_type == "EVENT_END_PROC" and ev.customer is not None and \
                getattr(ev.customer, "_end_time", ev.time) != ev.time:
            return None          # the end of an interrupted service: it does not happen
        if event_type == "EVENT_RENEGE" and ev.customer is not None and \
                getattr(ev.customer, "_renege_at", None) != ev.time:
            return None          # its service started in time: it does not renege
        return SimulationEvent(ev.time, event_type, node, ev.customer)

    def _notify(self, event):
        for callback, types in list(self._listeners):
            if types is None or event.type in types:
                callback(event)

    def _dispatch(self, ev):
        """Send one event to the node that must handle it."""
        if ev.type == "EVENT_GENERATE" :
            ev.queue.event_generate(ev.time)
        elif ev.type == "EVENT_ENTER_QUEUE":
            ev.queue.event_enter(ev.customer, ev.time)
        elif ev.type == "EVENT_START_PROC":
            ev.queue.event_start(ev.customer, ev.time)
        elif ev.type == "EVENT_QUANTUM_END":
            ev.queue.event_quantum_t(ev.customer, ev.time)
        elif ev.type == "EVENT_END_PROC":
            ev.queue.event_end(ev.customer, ev.time)
        elif ev.type == "EVENT_REJECT_ENTER":
            ev.queue.event_reject(ev.customer, ev.time)
        elif ev.type == "EVENT_RENEGE":
            ev.queue.event_renege(ev.customer, ev.time)
        elif ev.type in SERVER_EVENTS:
            ev.queue.event_server(ev.type, ev.time)
        elif ev.type == "EVENT_DISPATCH_SUB_NT":
            ev.queue.event_dispatch(ev.customer, ev.time, ev.additional_data)
        else:
            raise ValueError("Unknown event type %r for node '%s'"
                             % (ev.type, ev.queue.get_queue_name()))

    def _customer_left(self, time, customer, rejected):
        """A customer leaves the whole network: served, or lost (rejected,
        balked or reneged with no rejection destination)."""
        created = customer.events[0]["time"] if customer.events else time
        exit_class = getattr(customer, "customer_class", None)
        self._exits.append((created, time, rejected,
                            getattr(customer, "initial_class", exit_class), exit_class))

    def network_times(self, warmup=0.0, end_time=None, customer_class=_ALL, exit_class=_ALL):
        """{"W": [...]}: the time from creation to leaving the network of every
        customer measured by network_summary() (left normally, created after
        the warm-up, gone before end_time). customer_class: only the customers
        created with this class (None: those without a class); exit_class: only
        those that left with this class (they differ after a ClassSwitch)."""
        from pyqsys.node.pqs_queue import _check_window
        if end_time is None:
            end_time = self.end_time
        if end_time is None:
            raise RuntimeError("run the simulation first")
        _check_window(warmup, end_time)
        return {"W": [t - c for c, t, lost, first, last in self._exits
                      if not lost and c >= warmup and t <= end_time
                      and (customer_class is _ALL or first == customer_class)
                      and (exit_class is _ALL or last == exit_class)]}

    def network_summary(self, warmup=0.0, end_time=None):
        """Results for the whole network, from the moment a customer is created
        to the moment it leaves: W (and its spread), throughput, departures,
        lost customers and loss_probability. W only covers the customers who
        left normally, created after the warm-up and gone before end_time.

        "classes": the same measures for each customer class, {class: {...}},
        by the class the customers were created with (empty when customers have
        no class): with class networks, each class's time through its networks.
        "exit_classes": the same, by the class they left with; the two differ
        only when a ClassSwitch changes classes.

        None if no customer has left (a closed network)."""
        from pyqsys.node.pqs_queue import _check_window
        if not self._exits:
            return None
        if end_time is None:
            end_time = self.end_time
        _check_window(warmup, end_time)
        result = _network_measures(self._exits, warmup, end_time)
        for key, index in (("classes", 3), ("exit_classes", 4)):
            groups = {}
            for cls in dict.fromkeys(e[index] for e in self._exits if e[index] is not None):
                groups[cls] = _network_measures([e for e in self._exits if e[index] == cls],
                                                warmup, end_time)
            result[key] = groups
        result["warmup"], result["end_time"] = warmup, end_time
        return result

    def summary(self, warmup=0.0, target_wait=None):
        """Steady-state measures of every node that collects statistics
        (stat_indicator=True), over [warmup, end of the run].

        Returns {node name: dict of measures}; see queue.summary() for the
        measures. Nodes inside a sub-network are named "sub-network/node".
        The whole network has its own network_summary(). target_wait: adds each queue's
        service_level, the fraction of customers who waited at most this long.
        Run the simulation first.
        """
        if self.end_time is None:
            raise RuntimeError("run the simulation before asking for its summary")
        result = {}

        def collect(entries, prefix):
            for entry in entries:
                node = entry[1]
                metrics = getattr(node, "metrics_2", None)
                if hasattr(node, "summary") and metrics is not None and metrics.collect_data:
                    result[prefix + node.get_queue_name()] = node.summary(
                        warmup, self.end_time, target_wait=target_wait)
                if entry[0] == "SUBNET":
                    # the nodes inside a sub-network: "station/queue"
                    collect(node.queue_network, prefix + node.get_queue_name() + "/")

        collect(self.queue_network.queue_network, "")
        return result

    def get_queue_by_name(self, queue_name):
        return self.queue_network.get_queue_by_name(queue_name)

    def show (self, event):
        print("........time     :", event.time)
        print("........type     :", event.type)
        print("........queue    :", event.queue)
        print("........customer:", event.customer)
        print("\n")
