"""MultiQueue: n waiting lines served by a pool of m servers, in one node.

Design: Documentation/design_multi_queue.md. This is phase 2 (the core):
every server is general (serves every line and every customer), FIFO order.
Server rules, priorities, jockeying and preemption come in later phases.
"""
import heapq

from numpy import random

from pyqsys.node.pqs_queue import _check_waiting_room_capacity, _queue_metrics_2
from pyqsys.node.pqs_queue_network_abstract_object import Node
from pyqsys.node.routing import join_idle, join_shortest, pick, sample_lines
from pyqsys.pqs_customer import Customer
from pyqsys.pqs_discipline import Discipline
from pyqsys.pqs_distribution import Distribution, RandomGenerator, derived_rng

ROUTINGS = ("jsq", "jiq", "jsq_d", "random")
WHEN_SAMPLED_FULL = ("reject", "any_line")
JIQ_FALLBACKS = ("jsq", "random")
SUPPORTED_DISCIPLINES = (Discipline.FIFO,)

# random streams derived from a shared service seed, one per server after the first
_SERVER_STREAM = 100


def _whole(value, name, node, minimum):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError("MultiQueue '%s': %s must be a whole number >= %d, got %r"
                         % (node, name, minimum, value))
    return value


def _per_item(value, count, what, name, node, is_single):
    """One value for all, or a list of `count` values (one per line or server)."""
    if is_single(value):
        return [value] * count
    if not isinstance(value, (list, tuple)):
        raise TypeError("MultiQueue '%s': %s must be one value or a list of %d (one per %s), "
                        "got %r" % (node, name, count, what, value))
    if len(value) != count:
        raise ValueError("MultiQueue '%s': %s has %d entries, but there are %d %ss"
                         % (node, name, len(value), count, what))
    return list(value)


class MultiQueue(Node):
    """n waiting lines and m servers in one node (n and m may differ).

    An arriving customer who finds a free server starts at once; otherwise it
    joins a line chosen by `routing`, if there is room:

    - "jsq": the line with the fewest customers (waiting + in service from that
      line); ties at random.
    - "jiq": a line with a free server and nobody waiting; none: jiq_fallback,
      "jsq" (default) or "random".
    - "jsq_d": draw d lines (default 2) among all n, join the shortest of those
      with room. If none of the d has room, when_sampled_full decides: "reject"
      (default) or "any_line" (JSQ over all the lines with room).
    - "random": any line with room.

    A server that becomes free takes the waiting customer who joined their line
    first (compares the heads of the lines; ties: the lowest line number).
    Free servers are taken lowest number first (ordered entry).

    Args:
        lines, servers: n and m.
        service_process, distribution_param: one law for every server, or a
            list of m (one per server). The service time is drawn from the law
            of the server that takes the customer. With one shared
            distribution_param, server 0 uses its seed and the others streams
            derived from it.
        service_discipline: Discipline.FIFO (PRIO comes with server rules).
        waiting_room_capacity: waiting customers per line, one value or a list
            of n (None = no limit, 0 = no waiting).
        total_capacity: waiting customers in the whole node (None = no limit).
        seed: the routing choices (ties, samples, random lines).
        stat_indicator: collect statistics; summary() adds "lines" (one summary
            per line) and the rejections by cause.

    Add it with QueueSystem.add_multi_queue(node, destination, rejection_destination).
    """

    def __init__(self, name, lines=1, servers=1, routing="jsq", d=None,
                 when_sampled_full=None, jiq_fallback=None, seed=None,
                 service_process=Distribution.M, distribution_param=None,
                 service_discipline=Discipline.FIFO,
                 waiting_room_capacity=None, total_capacity=None,
                 stat_indicator=False):
        super(MultiQueue, self).__init__(name)
        self.n = _whole(lines, "lines", name, 1)
        self.m = _whole(servers, "servers", name, 1)

        # routing
        if routing not in ROUTINGS:
            raise ValueError("MultiQueue '%s': unknown routing %r (use %s)"
                             % (name, routing, ", ".join(ROUTINGS)))
        if d is not None and routing != "jsq_d":
            raise ValueError("MultiQueue '%s': d is only used with the jsq_d routing" % name)
        if when_sampled_full is not None and routing != "jsq_d":
            raise ValueError("MultiQueue '%s': when_sampled_full is only used with the "
                             "jsq_d routing" % name)
        if jiq_fallback is not None and routing != "jiq":
            raise ValueError("MultiQueue '%s': jiq_fallback is only used with the jiq routing"
                             % name)
        if routing == "jsq_d":
            d = _whole(2 if d is None else d, "d", name, 1)
            if d > self.n:
                raise ValueError("MultiQueue '%s': d = %d but only %d lines" % (name, d, self.n))
            when_sampled_full = when_sampled_full or "reject"
            if when_sampled_full not in WHEN_SAMPLED_FULL:
                raise ValueError("MultiQueue '%s': unknown when_sampled_full %r (use %s)"
                                 % (name, when_sampled_full, ", ".join(WHEN_SAMPLED_FULL)))
        if routing == "jiq":
            jiq_fallback = jiq_fallback or "jsq"
            if jiq_fallback not in JIQ_FALLBACKS:
                raise ValueError("MultiQueue '%s': unknown jiq_fallback %r (use %s)"
                                 % (name, jiq_fallback, ", ".join(JIQ_FALLBACKS)))
        self.routing = routing
        self.d = d
        self.when_sampled_full = when_sampled_full
        self.jiq_fallback = jiq_fallback
        self.rng = random.default_rng(seed)

        # service
        if service_discipline not in SUPPORTED_DISCIPLINES:
            raise ValueError("MultiQueue '%s' supports only the FIFO discipline for now, got %s"
                             % (name, service_discipline))
        self.service_discipline = service_discipline
        processes = _per_item(service_process, self.m, "server", "service_process", name,
                              lambda v: isinstance(v, str))         # Distribution is a str
        shared_param = distribution_param is None or isinstance(distribution_param, dict)
        params = _per_item(distribution_param, self.m, "server", "distribution_param", name,
                           lambda v: v is None or isinstance(v, dict))
        self.service_process = service_process
        self.server_generators = []
        for k, (process, param) in enumerate(zip(processes, params)):
            if param is not None and not isinstance(param, dict):
                raise TypeError("MultiQueue '%s': distribution_param of server %d must be a "
                                "dict, got %r" % (name, k, param))
            generator = RandomGenerator(process, **(param or {}))
            if shared_param and k > 0:
                # same law and seed for all: each server gets its own stream
                generator.rng = derived_rng(generator.seed, stream=_SERVER_STREAM + k)
            self.server_generators.append(generator)

        # capacities (waiting customers only)
        capacities = _per_item(waiting_room_capacity, self.n, "line", "waiting_room_capacity",
                               name, lambda v: v is None or isinstance(v, int))
        self.waiting_room_capacity = [_check_waiting_room_capacity(c) for c in capacities]
        if total_capacity is not None:
            _whole(total_capacity, "total_capacity", name, 0)
        self.total_capacity = total_capacity
        self.block_senders = False

        # state
        self.lines = [[] for _ in range(self.n)]        # waiting customers, in line-time order
        self._in_service = []                            # customers being served
        self._in_service_by_line = [0] * self.n
        self._free_servers = list(range(self.m))         # a heap: lowest number first

        # statistics: the whole node, and each line
        self.metrics_2 = _queue_metrics_2(self.queue_name, stat_indicator)
        self.line_metrics = [_queue_metrics_2("%s[%d]" % (self.queue_name, i), stat_indicator)
                             for i in range(self.n)]
        self._rejections = [] if stat_indicator else None   # (time, "line_full" | "node_full")

    # --- state seen by the rest of the library ----------------------------------

    @property
    def server_capacity(self):
        return self.m

    @property
    def list_waiting_customers(self):
        """Every waiting customer, all lines together (a new list)."""
        return [c for line in self.lines for c in line]

    @property
    def list_customers_benning_served(self):
        return list(self._in_service)

    def _waiting(self):
        return sum(len(line) for line in self.lines)

    def line_length(self, i):
        """Customers of line i: waiting in it, and in service coming from it."""
        return len(self.lines[i]) + self._in_service_by_line[i]

    def _room(self, i):
        capacity = self.waiting_room_capacity[i]
        return capacity is None or len(self.lines[i]) < capacity

    # --- routing ---------------------------------------------------------------------

    def _choose_line(self, candidates, server_free):
        """The line for an arriving customer, among the candidates (lines it may
        join), or None if the routing rejects it (jsq_d, sampled lines full)."""
        lengths = [self.line_length(i) for i in range(self.n)]
        if self.routing == "random":
            return pick(candidates, self.rng)
        if self.routing == "jsq":
            return join_shortest(lengths, self.rng, candidates)
        if self.routing == "jiq":
            idle = [server_free and not self.lines[i] for i in range(self.n)]
            return join_idle(idle, lengths, self.rng, self.jiq_fallback, candidates)
        allowed = set(candidates)
        sampled = [i for i in sample_lines(self.n, self.d, self.rng) if i in allowed]
        if sampled:
            return join_shortest(lengths, self.rng, sampled)
        if self.when_sampled_full == "any_line":
            return join_shortest(lengths, self.rng, candidates)
        return None

    # --- events ----------------------------------------------------------------------

    def event_enter(self, the_customer, time):
        if not isinstance(the_customer, Customer):
            raise TypeError("expected a customer, got %s" % type(the_customer).__name__)
        the_customer.add_event(self, "EVENT_ENTER_QUEUE", time)

        server_free = bool(self._free_servers)
        if not server_free and self.total_capacity is not None \
                and self._waiting() >= self.total_capacity:
            return self._schedule_reject(the_customer, "node_full", time)
        candidates = [i for i in range(self.n) if server_free or self._room(i)]
        line = self._choose_line(candidates, server_free) if candidates else None
        if line is None:
            return self._schedule_reject(the_customer, "line_full", time)

        the_customer._mq_line = line
        the_customer._mq_line_time = time
        if server_free:
            self._start(the_customer, heapq.heappop(self._free_servers), time)
        else:
            self.lines[line].append(the_customer)
        self.metrics_2.customer_arrival(self._waiting(), len(self._in_service), time, the_customer)
        self.line_metrics[line].customer_arrival(len(self.lines[line]),
                                                 self._in_service_by_line[line], time, the_customer)

    def _schedule_reject(self, the_customer, cause, time):
        the_customer._mq_reject = cause
        self.schedule("EVENT_REJECT_ENTER", self, the_customer, time)

    def _start(self, the_customer, server, time):
        """Server `server` takes the customer now: draw its service time from
        that server's law. The start itself is an EVENT_START_PROC."""
        the_customer._mq_server = server
        the_customer._mq_period = self.metrics_2.server_busy_start(server, time)
        the_customer.set_processing_time(float(self.server_generators[server].get_random()))
        the_customer._preempted = False
        self._in_service.append(the_customer)
        self._in_service_by_line[the_customer._mq_line] += 1
        self.schedule("EVENT_START_PROC", self, the_customer, time)

    def event_start(self, the_customer, time):
        the_customer.add_event(self, "EVENT_START_PROC", time)
        the_customer._service_start = time
        the_customer._end_time = time + the_customer.processing_time
        self.schedule("EVENT_END_PROC", self, the_customer, the_customer._end_time)

    def _next_customer(self):
        """The waiting customer a free server takes: the earliest line time,
        then the lowest line number. Removes it from its line."""
        best = None
        for i, line in enumerate(self.lines):
            if line and (best is None or line[0]._mq_line_time < self.lines[best][0]._mq_line_time):
                best = i
        return self.lines[best].pop(0) if best is not None else None

    def event_end(self, the_customer, time):
        if the_customer not in self._in_service:
            return
        the_customer.add_event(self, "EVENT_END_PROC", time)
        self._in_service.remove(the_customer)
        line = the_customer._mq_line
        self._in_service_by_line[line] -= 1
        server = the_customer._mq_server
        self.metrics_2.server_busy_end(the_customer._mq_period, time)
        the_customer._mq_server = None

        following = self._next_customer()
        if following is not None:
            self._start(following, server, time)          # the freed server takes it
        else:
            heapq.heappush(self._free_servers, server)

        self.metrics_2.customer_departure(self._waiting(), len(self._in_service), time,
                                          the_customer.events, self, the_customer)
        self.line_metrics[line].customer_departure(len(self.lines[line]),
                                                   self._in_service_by_line[line], time,
                                                   the_customer.events, self, the_customer)
        if following is not None and following._mq_line != line:
            other = following._mq_line
            self.line_metrics[other].state_change(len(self.lines[other]),
                                                  self._in_service_by_line[other], time)
        self.send_to_next(time, self, the_customer)

    def event_reject(self, the_customer, time):
        the_customer.add_event(self, "EVENT_REJECT", time)
        self.metrics_2.customer_rejection(time, the_customer)
        if self._rejections is not None:
            self._rejections.append((time, getattr(the_customer, "_mq_reject", "line_full")))
        self.send_to_next(time, self, the_customer, rejection_indicator=True)

    # --- statistics ------------------------------------------------------------------

    def summary(self, warmup=0.0, end_time=None, target_wait=None):
        """The usual measures for the whole node (see Queue.summary), plus:

        lines: one summary per line (L, Lq, W, Wq, throughput, ...; its
            utilization is None, the servers belong to the node);
        rejection_rate, rejection_line_full, rejection_node_full: rejections
            per time unit, in total and by cause (no line with room for the
            customer / the node's total_capacity reached).
        """
        result = self.metrics_2.summary(warmup, end_time, servers=self.m, target_wait=target_wait)
        end_time = result["end_time"]
        duration = end_time - warmup
        lines = []
        for metrics in self.line_metrics:
            line = metrics.summary(warmup, end_time, servers=None, target_wait=target_wait)
            line["utilization"] = None
            lines.append(line)
        causes = [cause for t, cause in self._rejections if warmup <= t <= end_time]
        result.update({
            "lines": lines,
            "rejection_rate": len(causes) / duration,
            "rejection_line_full": causes.count("line_full") / duration,
            "rejection_node_full": causes.count("node_full") / duration,
        })
        return result

    def number_distribution(self, warmup=0.0, end_time=None):
        """p[n] = fraction of the time with n customers in the node."""
        return self.metrics_2.number_distribution(warmup, end_time)

    def times(self, warmup=0.0, end_time=None):
        return self.metrics_2.times(warmup, end_time)

    def times_by_arrival(self, start, end):
        return self.metrics_2.times_by_arrival(start, end)

    def counts(self, start, end):
        return self.metrics_2.counts(start, end)

    def get_metrics(self, type="Full"):
        return self.metrics_2.get_metrics(type)
