"""MultiQueue: n waiting lines served by a pool of m servers, in one node.

Design: Documentation/design/design_multi_queue.md: lines, servers, routing,
capacities, server rules (lines, exclusive / preferred priorities), the FIFO,
PRIO and PRIO_PREEMPTIVE disciplines, and jockeying.
"""
from numpy import random

from pyqsys.node.pqs_queue import (_check_waiting_room_capacity, _interruption_policies, _mean,
                                   _queue_metrics_2)
from pyqsys.node.pqs_queue_network_abstract_object import Node
from pyqsys.node.routing import join_idle, join_shortest, pick, sample_lines
from pyqsys.pqs_customer import Customer
from pyqsys.pqs_discipline import Discipline
from pyqsys.pqs_distribution import Distribution, RandomGenerator, derived_rng

ROUTINGS = ("jsq", "jiq", "jsq_d", "random")
WHEN_SAMPLED_FULL = ("reject", "any_line")
JIQ_FALLBACKS = ("jsq", "random")
SUPPORTED_DISCIPLINES = (Discipline.FIFO, Discipline.PRIO, Discipline.PRIO_PREEMPTIVE)
PRIORITY_DISCIPLINES = (Discipline.PRIO, Discipline.PRIO_PREEMPTIVE)
RULE_KEYS = ("priorities", "mode", "lines")
MODES = ("exclusive", "preferred")

# random streams derived from a shared service seed, one per server after the first
_SERVER_STREAM = 100
_COST_STREAM = 300                 # the resumption cost of server k > 0 (shared parameters)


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


class ServerRule:
    """What one server may do: the lines it takes customers from (None = all)
    and, with a mode, the priorities it serves only (exclusive) or first
    (preferred)."""

    def __init__(self, lines=None, priorities=None, mode=None):
        self.lines = lines
        self.priorities = priorities
        self.mode = mode

    def serves_line(self, line):
        return self.lines is None or line in self.lines

    def allows(self, priority):
        return self.mode != "exclusive" or priority in self.priorities

    def group(self, priority):
        """Order in which free servers take a customer of this priority:
        0 exclusive to it, 1 preferring it, 2 general, 3 preferring others."""
        if self.mode is None:
            return 2
        if priority in self.priorities:
            return 0 if self.mode == "exclusive" else 1
        return 3


def _check_rules(server_rules, n, m, name):
    """A ServerRule per server, from None or a list of m dicts."""
    if server_rules is None:
        return [ServerRule() for _ in range(m)]
    if not isinstance(server_rules, (list, tuple)):
        raise TypeError("MultiQueue '%s': server_rules must be a list of %d dicts (one per "
                        "server), got %r" % (name, m, server_rules))
    if len(server_rules) != m:
        raise ValueError("MultiQueue '%s': server_rules has %d entries, but there are %d servers"
                         % (name, len(server_rules), m))
    rules = []
    for k, rule in enumerate(server_rules):
        where = "MultiQueue '%s', server %d" % (name, k)
        if rule is None:
            rule = {}
        if not isinstance(rule, dict):
            raise TypeError("%s: a server rule must be a dict, got %r" % (where, rule))
        unknown = sorted(set(rule) - set(RULE_KEYS))
        if unknown:
            raise ValueError("%s: unknown key(s) %s in the server rule (use %s)"
                             % (where, ", ".join(map(repr, unknown)), ", ".join(RULE_KEYS)))
        if ("priorities" in rule) != ("mode" in rule):
            raise ValueError("%s: 'priorities' and 'mode' go together" % where)
        priorities = mode = lines = None
        if "mode" in rule:
            mode = rule["mode"]
            if mode not in MODES:
                raise ValueError("%s: unknown mode %r (use %s)" % (where, mode, ", ".join(MODES)))
            priorities = rule["priorities"]
            if isinstance(priorities, (str, bytes)) or not isinstance(priorities, (list, tuple)) \
                    or not priorities or not all(isinstance(x, int) and not isinstance(x, bool)
                                                  for x in priorities):
                raise ValueError("%s: priorities must be a non-empty list of whole numbers, "
                                 "got %r" % (where, priorities))
            priorities = frozenset(priorities)
        if "lines" in rule:
            lines = rule["lines"]
            if isinstance(lines, (str, bytes)) or not isinstance(lines, (list, tuple)) or not lines \
                    or not all(isinstance(x, int) and not isinstance(x, bool) and 0 <= x < n
                               for x in lines):
                raise ValueError("%s: lines must be a non-empty list of line numbers 0..%d, "
                                 "got %r" % (where, n - 1, lines))
            lines = frozenset(lines)
        rules.append(ServerRule(lines, priorities, mode))
    unserved = [i for i in range(n) if not any(r.serves_line(i) for r in rules)]
    if unserved:
        raise ValueError("MultiQueue '%s': no server takes customers from line(s) %s: add them "
                         "to a server's 'lines'" % (name, ", ".join(map(str, unserved))))
    return rules


class MultiQueue(Node):
    """n waiting lines and m servers in one node (n and m may differ).

    Server rules (server_rules, one dict per server, {} = a general server):
    "lines": the lines the server takes customers from (default: all);
    "priorities" with "mode": "exclusive" serves only these priorities (and
    stays idle otherwise), "preferred" serves them first. A server is
    *eligible* for a customer of line i if it takes customers from line i and
    its mode allows the customer's priority (lower number = higher priority).

    An arriving customer can only join a line with an eligible server. If the
    line chosen by `routing` has a free eligible server, the customer starts
    at once; otherwise it waits there, if there is room:

    - "jsq": the line with the fewest customers (waiting + in service from that
      line); ties at random.
    - "jiq": a line with a free server and nobody waiting; none: jiq_fallback,
      "jsq" (default) or "random".
    - "jsq_d": draw d lines (default 2) among all n, join the shortest of those
      with room. If none of the d has room, when_sampled_full decides: "reject"
      (default) or "any_line" (JSQ over all the lines with room).
    - "random": any line with room.

    "jiq" counts a line as idle when it has a free eligible server and nobody
    waiting. Lines with no room, or no eligible server, are never chosen.

    A server that becomes free looks at the customers waiting in its lines
    that it may serve; a preferred server keeps those of its priorities if
    there are any; with PRIO, the best priority; then it takes the one who
    joined their line first (ties: the lowest line number).
    Among free eligible servers, a customer takes one exclusive to its
    priority, then one preferring it, then a general one, then one
    preferring other priorities; the lowest number first in each group.

    Jockeying (jockeying=True): after every arrival and departure, while a
    line i has more customers than a line j by more than jockey_threshold,
    the last customer waiting in i moves to the end of j, if j has room and
    an eligible server for them (longest i first, then shortest j, ties at
    random). Their line time restarts at the move, and if j has a free
    eligible server they start at once. "Customers" counts the waiting ones
    when at least one server has no "lines" rule (a shared pool), and the
    waiting plus those in service from the line when every server is fixed
    to lines. Each move adds EVENT_JOCKEY to the customer's events.

    Preemption (service_discipline=Discipline.PRIO_PREEMPTIVE, otherwise as
    PRIO): when the chosen line has no free eligible server, an arriving
    customer interrupts the customer with the lowest priority (the one who
    started last among them) on a server eligible for them, if that priority
    is lower than theirs. The interrupted customer goes back to the head of
    their own line, keeps their line time, and later resumes with the work
    left (in time units, whatever server takes them then). Lines where the
    customer could preempt count as having room.

    Args:
        lines, servers: n and m.
        service_process, distribution_param: one law for every server, or a
            list of m (one per server). The service time is drawn from the law
            of the server that takes the customer. With one shared
            distribution_param, server 0 uses its seed and the others streams
            derived from it.
        service_discipline: Discipline.FIFO, PRIO or PRIO_PREEMPTIVE.
        server_rules: None (every server general) or a list of m dicts.
        waiting_room_capacity: waiting customers per line, one value or a list
            of n (None = no limit, 0 = no waiting).
        total_capacity: waiting customers in the whole node (None = no limit).
        jockeying, jockey_threshold: see above (threshold: a whole number
            >= 1, default 1).
        interrupted: with PRIO_PREEMPTIVE, what an interrupted customer does when
            a server takes it back: "resume" (the work it had left, default),
            "repeat" (all its work again; "restart" is another name) or
            "repeat_new" (a new service time, drawn from the law of the server
            that takes it back). Also {"preemption": policy}.
        resume_cost_process, resume_cost_param: with PRIO_PREEMPTIVE, a set-up
            time before each resumption (never on a first start), one value or
            a list of m (one per server, drawn from the law of the server that
            takes the customer back). A set-up that is interrupted is lost.
        seed: the routing choices (ties, samples, random lines).
        stat_indicator: collect statistics; summary() adds "lines" (one summary
            per line), the rejections by cause and "by_priority".

    Add it with QueueSystem.add_multi_queue(node, destination, rejection_destination).
    """

    def __init__(self, name, lines=1, servers=1, routing="jsq", d=None,
                 when_sampled_full=None, jiq_fallback=None, seed=None,
                 service_process=Distribution.M, distribution_param=None,
                 service_discipline=Discipline.FIFO, server_rules=None,
                 waiting_room_capacity=None, total_capacity=None,
                 jockeying=False, jockey_threshold=None, stat_indicator=False,
                 interrupted="resume", resume_cost_process=None, resume_cost_param=None):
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
            raise ValueError("MultiQueue '%s' supports the FIFO, PRIO and PRIO_PREEMPTIVE "
                             "disciplines, got %s"
                             % (name, service_discipline))
        self.service_discipline = service_discipline
        processes = _per_item(service_process, self.m, "server", "service_process", name,
                              lambda v: isinstance(v, str))         # Distribution is a str
        shared_param = distribution_param is None or isinstance(distribution_param, dict)
        params = _per_item(distribution_param, self.m, "server", "distribution_param", name,
                           lambda v: v is None or isinstance(v, dict))
        self.service_process = service_process
        self.server_rules = _check_rules(server_rules, self.n, self.m, name)
        self._reachable = {}                             # priority -> lines with an eligible server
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

        # interruptions (PRIO_PREEMPTIVE): what an interrupted customer does when it
        # gets a server back, and the set-up it costs (per server, like the laws)
        self.interrupted = interrupted
        self._policy = _interruption_policies(name, interrupted, causes=("preemption",))
        self.cost_generators = None
        if resume_cost_process is not None or resume_cost_param is not None:
            if service_discipline != Discipline.PRIO_PREEMPTIVE:
                raise ValueError("MultiQueue '%s': a resumption cost needs interruptions: "
                                 "PRIO_PREEMPTIVE" % name)
            cost_processes = _per_item(resume_cost_process, self.m, "server", "resume_cost_process",
                                       name, lambda v: v is None or isinstance(v, str))
            shared_cost = resume_cost_param is None or isinstance(resume_cost_param, dict)
            cost_params = _per_item(resume_cost_param, self.m, "server", "resume_cost_param", name,
                                    lambda v: v is None or isinstance(v, dict))
            self.cost_generators = []
            for k, (process, param) in enumerate(zip(cost_processes, cost_params)):
                generator = RandomGenerator(process if process is not None else Distribution.M,
                                            **(param or {}))
                if shared_cost and k > 0:
                    generator.rng = derived_rng(generator.seed, stream=_COST_STREAM + k)
                self.cost_generators.append(generator)

        # capacities (waiting customers only)
        capacities = _per_item(waiting_room_capacity, self.n, "line", "waiting_room_capacity",
                               name, lambda v: v is None or isinstance(v, int))
        self.waiting_room_capacity = [_check_waiting_room_capacity(c) for c in capacities]
        if total_capacity is not None:
            _whole(total_capacity, "total_capacity", name, 0)
        self.total_capacity = total_capacity
        self.block_senders = False

        # jockeying
        if not isinstance(jockeying, bool):
            raise TypeError("MultiQueue '%s': jockeying must be True or False, got %r"
                            % (name, jockeying))
        if jockey_threshold is not None and not jockeying:
            raise ValueError("MultiQueue '%s': jockey_threshold is only used with jockeying=True"
                             % name)
        self.jockeying = jockeying
        self.jockey_threshold = _whole(1 if jockey_threshold is None else jockey_threshold,
                                       "jockey_threshold", name, 1)
        # a shared pool counts waiting customers only (design, Q3)
        self._shared_pool = any(rule.lines is None for rule in self.server_rules)

        # state
        self.lines = [[] for _ in range(self.n)]        # waiting customers, in line-time order
        self._in_service = []                            # customers being served
        self._in_service_by_line = [0] * self.n
        self._server_free = [True] * self.m

        # statistics: the whole node, and each line
        self.metrics_2 = _queue_metrics_2(self.queue_name, stat_indicator)
        self.line_metrics = [_queue_metrics_2("%s[%d]" % (self.queue_name, i), stat_indicator)
                             for i in range(self.n)]
        self._rejections = [] if stat_indicator else None   # (time, cause, priority)
        # (departure time, arrival time, start time, priority) of each departure
        self._departures = [] if stat_indicator else None
        self._jockeys = [] if stat_indicator else None       # (time, from line, to line)
        self._preemptions = [] if stat_indicator else None   # times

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

    def lines_for(self, priority):
        """The lines where a customer of this priority has an eligible server."""
        lines = self._reachable.get(priority)
        if lines is None:
            lines = [i for i in range(self.n)
                     if any(r.serves_line(i) and r.allows(priority) for r in self.server_rules)]
            self._reachable[priority] = lines
        return lines

    def _free_server_for(self, priority, line):
        """The free server that takes a customer of this priority from this
        line (see the class doc for the order), or None."""
        best = None
        for k, rule in enumerate(self.server_rules):
            if self._server_free[k] and rule.serves_line(line) and rule.allows(priority):
                key = (rule.group(priority), k)
                if best is None or key < best:
                    best = key
        return None if best is None else best[1]

    def _victim_for(self, priority, line):
        """PRIO_PREEMPTIVE: the customer in service that a customer of this
        priority arriving in this line would interrupt, or None: the lowest
        priority below theirs on a server eligible for them, and among those
        the one who started last."""
        if self.service_discipline != Discipline.PRIO_PREEMPTIVE:
            return None
        lower = [c for c in self._in_service if c.priority > priority
                 and self.server_rules[c._mq_server].serves_line(line)
                 and self.server_rules[c._mq_server].allows(priority)]
        if not lower:
            return None
        return max(lower, key=lambda c: (c.priority, c._service_start))

    def _preempt(self, victim, time):
        """Interrupt the victim: it goes back to the head of its line with the
        work it has left. Returns its server, now free.
        A victim whose start is pending at this instant had not begun: it goes
        back without being interrupted (no EVENT_PREEMPT, not counted), and the
        service time drawn for that start is drawn again by the next server."""
        server = victim._mq_server
        self._in_service.remove(victim)
        self._in_service_by_line[victim._mq_line] -= 1
        self.metrics_2.server_busy_end(victim._mq_period, time)
        if not victim._mq_started:
            if victim._mq_drawn == "first":
                victim._mq_resume = None             # a new visit: draw at the next start
            elif victim._mq_drawn == "redraw":
                victim._mq_redraw = True             # repeat_new: draw at the next start
            victim._mq_server = None
            self.lines[victim._mq_line].insert(0, victim)
            self._server_free[server] = True
            return server
        elapsed = time - victim._service_start if victim._mq_started else 0.0
        setup = getattr(victim, "_attempt_setup", 0.0)
        victim._setup = getattr(victim, "_setup", 0.0) + min(elapsed, setup)   # never kept
        victim._attempt_setup = 0.0
        done = max(0.0, min(elapsed - setup, victim.processing_time - victim.consumed_time))
        policy = self._policy["preemption"]
        if policy == "resume":
            if done > 0:
                victim.update_consumed_time(float(done))
        else:
            # all the work done so far is lost; repeat_new draws a new demand from
            # the law of the server that takes the customer next (see _start)
            victim._wasted = getattr(victim, "_wasted", 0.0) + victim.consumed_time + done
            victim.consumed_time = 0
            victim._mq_redraw = policy == "repeat_new"
        victim._mq_server = None
        victim._end_time = None                  # its pending end of service is stale
        victim._preempted = True
        victim._interruptions = getattr(victim, "_interruptions", 0) + 1
        victim.add_event(self, "EVENT_PREEMPT", time)
        self.lines[victim._mq_line].insert(0, victim)
        self._server_free[server] = True
        if self._preemptions is not None:
            self._preemptions.append(time)
        return server

    def _choose_line(self, candidates, idle):
        """The line for an arriving customer, among the candidates (lines it may
        join), or None if the routing rejects it (jsq_d, sampled lines full).
        idle[i]: line i has a free eligible server and nobody waiting."""
        lengths = [self.line_length(i) for i in range(self.n)]
        if self.routing == "random":
            return pick(candidates, self.rng)
        if self.routing == "jsq":
            return join_shortest(lengths, self.rng, candidates)
        if self.routing == "jiq":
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

        priority = the_customer.priority
        free = {i: self._free_server_for(priority, i) for i in self.lines_for(priority)}
        victims = {i: self._victim_for(priority, i) for i, server in free.items() if server is None}
        node_full = self.total_capacity is not None and self._waiting() >= self.total_capacity
        candidates = [i for i, server in free.items()
                      if server is not None or victims.get(i) is not None
                      or (not node_full and self._room(i))]
        if not candidates and node_full and free:
            return self._schedule_reject(the_customer, "node_full", time)
        idle = [free.get(i) is not None and not self.lines[i] for i in range(self.n)]
        line = self._choose_line(candidates, idle) if candidates else None
        if line is None:
            return self._schedule_reject(the_customer, "line_full", time)

        the_customer._mq_line = line
        the_customer._mq_line_time = time
        the_customer._mq_arrival = time
        victim = victims.get(line)
        if free[line] is not None:
            self._start(the_customer, free[line], time)
        elif victim is not None:
            self._start(the_customer, self._preempt(victim, time), time)
        else:
            self.lines[line].append(the_customer)
        self.metrics_2.customer_arrival(self._waiting(), len(self._in_service), time, the_customer)
        self.line_metrics[line].customer_arrival(len(self.lines[line]),
                                                 self._in_service_by_line[line], time, the_customer)
        if victim is not None and free[line] is None and victim._mq_line != line:
            other = victim._mq_line
            self.line_metrics[other].state_change(len(self.lines[other]),
                                                  self._in_service_by_line[other], time)
        self._jockey(time)

    # --- jockeying --------------------------------------------------------------------

    def _jockey_count(self, i):
        """What jockeying compares: waiting customers (shared pool), or waiting
        plus in service from the line (every server fixed to lines)."""
        if self._shared_pool:
            return len(self.lines[i])
        return self.line_length(i)

    def _jockey_moves(self):
        """Every possible move (count of i, count of j, i, j)."""
        counts = [self._jockey_count(i) for i in range(self.n)]
        moves = []
        for i in range(self.n):
            if not self.lines[i]:
                continue
            last = self.lines[i][-1]
            for j in range(self.n):
                if j != i and counts[i] - counts[j] > self.jockey_threshold \
                        and self._room(j) and j in self.lines_for(last.priority):
                    moves.append((counts[i], counts[j], i, j))
        return moves

    def _jockey(self, time):
        """Move customers until no move is possible: the longest line first,
        then the shortest target, ties at random. Each move narrows the gap
        between two lines by 2 (threshold >= 1), so this ends."""
        if not self.jockeying:
            return
        while True:
            moves = self._jockey_moves()
            if not moves:
                return
            longest = max(m[0] for m in moves)
            moves = [m for m in moves if m[0] == longest]
            shortest = min(m[1] for m in moves)
            _, _, i, j = pick([m for m in moves if m[1] == shortest], self.rng)
            self._move(self.lines[i].pop(), i, j, time)

    def _move(self, the_customer, i, j, time):
        the_customer.add_event(self, "EVENT_JOCKEY", time)
        the_customer._mq_line = j
        the_customer._mq_line_time = time
        if self._jockeys is not None:
            self._jockeys.append((time, i, j))
        server = self._free_server_for(the_customer.priority, j)
        if server is not None:
            self._start(the_customer, server, time)
        else:
            self.lines[j].append(the_customer)
        self.metrics_2.state_change(self._waiting(), len(self._in_service), time)
        self.line_metrics[i].state_change(len(self.lines[i]), self._in_service_by_line[i], time)
        self.line_metrics[j].customer_arrival(len(self.lines[j]), self._in_service_by_line[j],
                                              time, the_customer)

    def _schedule_reject(self, the_customer, cause, time):
        the_customer._mq_reject = cause
        self.schedule("EVENT_REJECT_ENTER", self, the_customer, time)

    def _start(self, the_customer, server, time):
        """Server `server` takes the customer now: draw its service time from
        that server's law (a customer interrupted before keeps the work it
        has left). The start itself is an EVENT_START_PROC."""
        self._server_free[server] = False
        the_customer._service_start = time
        the_customer._mq_server = server
        the_customer._mq_period = self.metrics_2.server_busy_start(server, time)
        the_customer._mq_started = False
        the_customer._mq_drawn = None            # the service time drawn at this start, if any
        if getattr(the_customer, "_mq_resume", None) is not self:
            the_customer._mq_drawn = "first"
            the_customer.set_processing_time(float(self.server_generators[server].get_random()))
            the_customer._preempted = False
            the_customer._wasted, the_customer._interruptions = 0.0, 0
            the_customer._setup = the_customer._attempt_setup = 0.0
            the_customer._mq_redraw = False
            the_customer._mq_resume = self       # until it leaves: resume, do not redraw
        elif the_customer._mq_redraw:            # repeat_new: a new demand, this server's law
            the_customer._mq_drawn = "redraw"
            the_customer.set_processing_time(float(self.server_generators[server].get_random()))
            the_customer._mq_redraw = False
        self._in_service.append(the_customer)
        self._in_service_by_line[the_customer._mq_line] += 1
        self.schedule("EVENT_START_PROC", self, the_customer, time)

    def event_start(self, the_customer, time):
        # stale: interrupted before its start was processed, or already started
        if the_customer not in self._in_service or the_customer._mq_started:
            return
        the_customer._mq_started = True
        the_customer.add_event(self, "EVENT_START_PROC", time)
        the_customer._service_start = time
        # a resumption starts with a set-up, drawn from this server's cost law
        setup = (float(self.cost_generators[the_customer._mq_server].get_random())
                 if self.cost_generators is not None and the_customer._interruptions else 0.0)
        the_customer._attempt_setup = setup
        the_customer._end_time = time + setup + (the_customer.processing_time - the_customer.consumed_time)
        self.schedule("EVENT_END_PROC", self, the_customer, the_customer._end_time)

    def _next_customer(self, server):
        """The waiting customer this server takes now, removed from its line,
        or None: allowed customers, then (preferred server) its priorities,
        then (PRIO) the best priority, then the earliest line time and the
        lowest line number."""
        rule = self.server_rules[server]
        lines = range(self.n) if rule.lines is None else sorted(rule.lines)
        if rule.mode is None and self.service_discipline not in PRIORITY_DISCIPLINES:
            # FIFO, general server: the earliest head of its lines
            best = None
            for i in lines:
                line = self.lines[i]
                if line and (best is None or
                             line[0]._mq_line_time < self.lines[best][0]._mq_line_time):
                    best = i
            return self.lines[best].pop(0) if best is not None else None
        allowed = [(c, i, j) for i in lines for j, c in enumerate(self.lines[i])
                   if rule.allows(c.priority)]
        if not allowed:
            return None
        if rule.mode == "preferred":
            preferred = [x for x in allowed if x[0].priority in rule.priorities]
            allowed = preferred or allowed
        if self.service_discipline in PRIORITY_DISCIPLINES:
            top = min(x[0].priority for x in allowed)
            allowed = [x for x in allowed if x[0].priority == top]
        # the first in (lines, positions) order among the earliest line times
        customer, i, j = min(allowed, key=lambda x: (x[0]._mq_line_time, x[1], x[2]))
        return self.lines[i].pop(j)

    def event_end(self, the_customer, time):
        # stale: the end of a service that was interrupted
        if the_customer not in self._in_service or getattr(the_customer, "_end_time", None) != time:
            return
        # the set-up of this attempt is done
        the_customer._setup = getattr(the_customer, "_setup", 0.0) + getattr(the_customer, "_attempt_setup", 0.0)
        the_customer._attempt_setup = 0.0
        the_customer._mq_resume = None
        the_customer.add_event(self, "EVENT_END_PROC", time)
        self._in_service.remove(the_customer)
        line = the_customer._mq_line
        self._in_service_by_line[line] -= 1
        server = the_customer._mq_server
        self.metrics_2.server_busy_end(the_customer._mq_period, time)
        the_customer._mq_server = None

        self._server_free[server] = True
        following = self._next_customer(server)
        if following is not None:
            self._start(following, server, time)          # the freed server takes it
        if self._departures is not None:
            # an interrupted customer was served in several parts: its wait is
            # everything but its whole service, its lost work and its set-ups
            start = (time - the_customer.processing_time - the_customer._wasted - the_customer._setup
                     if the_customer._preempted else the_customer._service_start)
            self._departures.append((time, the_customer._mq_arrival, start, the_customer.priority))

        self.metrics_2.customer_departure(self._waiting(), len(self._in_service), time,
                                          the_customer.events, self, the_customer)
        # the line's times start when the customer joined this line
        in_line = ({"queue": self, "type": "EVENT_ENTER_QUEUE", "time": the_customer._mq_line_time},
                   {"queue": self, "type": "EVENT_START_PROC", "time": the_customer._service_start})
        self.line_metrics[line].customer_departure(len(self.lines[line]),
                                                   self._in_service_by_line[line], time,
                                                   in_line, self, the_customer)
        if following is not None and following._mq_line != line:
            other = following._mq_line
            self.line_metrics[other].state_change(len(self.lines[other]),
                                                  self._in_service_by_line[other], time)
        self._jockey(time)
        the_customer._preempted = False          # measured: the next node must not see it
        the_customer._wasted, the_customer._interruptions = 0.0, 0
        the_customer._setup, the_customer._mq_redraw = 0.0, False
        self.send_to_next(time, self, the_customer)

    def event_reject(self, the_customer, time):
        the_customer.add_event(self, "EVENT_REJECT", time)
        self.metrics_2.customer_rejection(time, the_customer)
        if self._rejections is not None:
            self._rejections.append((time, getattr(the_customer, "_mq_reject", "line_full"),
                                     the_customer.priority))
        self.send_to_next(time, self, the_customer, rejection_indicator=True)

    # --- statistics ------------------------------------------------------------------

    def summary(self, warmup=0.0, end_time=None, target_wait=None):
        """The usual measures for the whole node (see Queue.summary), plus:

        lines: one summary per line (L, Lq, W, Wq, throughput, ...; its
            utilization is None, the servers belong to the node);
        rejection_rate, rejection_line_full, rejection_node_full: rejections
            per time unit, in total and by cause (no line with room for the
            customer / the node's total_capacity reached);
        preemptions: services interrupted by a higher priority (PRIO_PREEMPTIVE);
        jockeys, jockey_rate: moves between lines (number, per time unit);
            each line also has jockeys_in and jockeys_out. A line's W and Wq
            start when the customer joined that line.
        by_priority: for each priority seen, {W, Wq, waiting_probability,
            throughput, departures, rejected, customers_measured} (same
            window rules as the node's W and Wq).
        """
        result = self.metrics_2.summary(warmup, end_time, servers=self.m, target_wait=target_wait)
        end_time = result["end_time"]
        duration = end_time - warmup
        moves = [(i, j) for t, i, j in self._jockeys if warmup <= t <= end_time]
        lines = []
        for k, metrics in enumerate(self.line_metrics):
            line = metrics.summary(warmup, end_time, servers=None, target_wait=target_wait)
            line["utilization"] = None
            line["jockeys_in"] = sum(1 for _, j in moves if j == k)
            line["jockeys_out"] = sum(1 for i, _ in moves if i == k)
            lines.append(line)
        rejections = [(cause, p) for t, cause, p in self._rejections if warmup <= t <= end_time]
        causes = [cause for cause, _ in rejections]
        result.update({
            "lines": lines,
            "rejection_rate": len(causes) / duration,
            "rejection_line_full": causes.count("line_full") / duration,
            "rejection_node_full": causes.count("node_full") / duration,
            "preemptions": sum(1 for t in self._preemptions if warmup <= t <= end_time),
            "jockeys": len(moves),
            "jockey_rate": len(moves) / duration,
            "by_priority": self._by_priority(warmup, end_time, rejections),
        })
        return result

    def _by_priority(self, warmup, end_time, rejections):
        duration = end_time - warmup
        out = {}
        priorities = {row[3] for row in self._departures} | {p for _, p in rejections}
        for p in sorted(priorities):
            rows = [r for r in self._departures if r[3] == p]
            measured = [r for r in rows if r[1] >= warmup and r[0] <= end_time]
            departures = sum(1 for r in rows if warmup <= r[0] <= end_time)
            waits = [r[2] - r[1] for r in measured]
            out[p] = {
                "W": _mean([r[0] - r[1] for r in measured]),
                "Wq": _mean(waits),
                "waiting_probability": (sum(1 for w in waits if w > 1e-12) / len(waits)
                                        if waits else None),
                "throughput": departures / duration,
                "departures": departures,
                "rejected": sum(1 for _, q in rejections if q == p),
                "customers_measured": len(measured),
            }
        return out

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
