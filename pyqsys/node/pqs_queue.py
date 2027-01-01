
import heapq
import itertools

import numpy as np

from pyqsys.pqs_distribution import derived_rng, Distribution, RandomGenerator
from pyqsys.pqs_discipline import Discipline
from pyqsys.pqs_customer import Customer
from pyqsys.node.pqs_queue_network_abstract_object import Node

def _check_waiting_room_capacity(value):
    """waiting_room_capacity: None = unlimited, 0 = no waiting room (a customer who
    finds every server busy is rejected), n > 0 = at most n customers waiting (C9)."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("waiting_room_capacity must be None (unlimited) or an int >= 0, "
                        "got %r" % (value,))
    if value < 0:
        raise ValueError("waiting_room_capacity must be None (unlimited) or an int >= 0, "
                         "got %r" % (value,))
    return value


def _check_window(warmup, end_time):
    if warmup < 0:
        raise ValueError("warmup must be >= 0, got %r" % (warmup,))
    if end_time <= warmup:
        raise ValueError("the observation window is empty: warmup (%r) must be before "
                         "the end of the run (%r)" % (warmup, end_time))


def _mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def _optional_distribution(process, param):
    """A RandomGenerator, or None when neither is given; a parameter alone
    means exponential."""
    if process is None and param is None:
        return None
    return RandomGenerator(process if process is not None else Distribution.M, **(param or {}))


INTERRUPTION_POLICIES = ("resume", "repeat", "repeat_new")
INTERRUPTION_CAUSES = ("preemption", "breakdown")


def _interruption_policies(name, interrupted, causes=INTERRUPTION_CAUSES):
    """{cause: policy} from `interrupted`: one policy for every cause, or a dict
    per cause (a missing cause resumes). "restart" is another name for "repeat"."""
    def policy(value):
        value = "repeat" if value == "restart" else value
        if value not in INTERRUPTION_POLICIES:
            raise ValueError("node '%s': an interruption policy must be one of %s (or \"restart\"), "
                             "got %r" % (name, ", ".join('"%s"' % p for p in INTERRUPTION_POLICIES), value))
        return value
    if isinstance(interrupted, dict):
        unknown = set(interrupted) - set(causes)
        if unknown:
            raise ValueError("node '%s': interrupted has no cause %s; the causes are %s"
                             % (name, ", ".join(repr(u) for u in sorted(unknown, key=str)),
                                ", ".join('"%s"' % c for c in causes)))
        return {cause: policy(interrupted.get(cause, "resume")) for cause in causes}
    return {cause: policy(interrupted) for cause in causes}


# percentiles are only given with at least this many customers: fewer give
# misleading values
MIN_CUSTOMERS_FOR_PERCENTILES = 100
PERCENTILES = (50, 90, 95, 99)


def spread(prefix, values):
    """Spread of a list of times: {prefix_std, prefix_max, prefix_p50, ...}.
    std needs 2 values, max 1, and the percentiles MIN_CUSTOMERS_FOR_PERCENTILES."""
    n = len(values)
    out = {prefix + "_std": float(np.std(values, ddof=1)) if n >= 2 else None,
           prefix + "_max": float(max(values)) if n else None}
    enough = n >= MIN_CUSTOMERS_FOR_PERCENTILES
    points = np.percentile(values, PERCENTILES) if enough else [None] * len(PERCENTILES)
    for p, value in zip(PERCENTILES, points):
        out["%s_p%d" % (prefix, p)] = float(value) if value is not None else None
    return out


def _fraction(flags):
    flags = list(flags)
    return sum(flags) / len(flags) if flags else None


def _check_balking(balking):
    """balking: None, a function f(n), or a non-empty list of probabilities."""
    if balking is None or callable(balking):
        return balking
    if isinstance(balking, (str, bytes)) or not hasattr(balking, "__len__") or len(balking) == 0:
        raise ValueError("balking must be a function f(n) or a non-empty list of probabilities")
    for p in balking:
        if isinstance(p, bool) or not isinstance(p, (int, float)) or not 0 <= p <= 1:
            raise ValueError("balking probabilities must be numbers between 0 and 1, got %r" % (p,))
    return [float(p) for p in balking]


def _current_visit_times(event_list, node):
    """Return (enter_time, start_time) of the customer's current visit to `node`.

    Walks the event log backwards and stops at the visit's EVENT_ENTER_QUEUE, so the
    cost depends on the length of this visit, not on the customer's whole history
    (C10). Events of other types (EVENT_QUANTUM_END, EVENT_GENERATE, ...) and events
    logged by other nodes are skipped instead of aborting the measurement (C12, C16).
    """
    enter_time = start_time = None
    for event in reversed(event_list):
        if event["queue"] is not node:
            continue
        if event["type"] == "EVENT_START_PROC" and start_time is None:
            start_time = event["time"]
        elif event["type"] == "EVENT_ENTER_QUEUE":
            enter_time = event["time"]
            break
    return enter_time, start_time


class _queue_metrics_2():
    """Metrics of one queue (shared by `Queue` and `PSQueue`).

    customers table: one row per event, describing the interval that ENDS at the
    event: [time, interval length, waiting, in service, in system, rejected so far].
    times table: one row per departure: [time, waiting time, service time, total].
    """
    NUMBERS_HEADER = ["Time", "Delta-time", "customers in queue", "customers in service",
                      "customers in system", "customers rejected"]
    TIMES_HEADER = ["Time", "Waiting time", "Service time", "Total time"]

    def __init__(self, queue_name, collect_data=False):
        self.queue_name = queue_name

        self.last_event_time = 0
        self.last_customer_number_in_waiting_room = 0
        self.last_customer_number_in_service = 0
        self.customer_rejected = 0

        self.collect_data = collect_data
        self.schape_customer_number = [list(self.NUMBERS_HEADER)] if collect_data else None
        self.schape_times = [list(self.TIMES_HEADER)] if collect_data else None
        # (time, "in" | "out" | "reject") of every event, used by summary() to count
        # arrivals and rejections inside the observation window
        self.event_log = [] if collect_data else None
        # class of the customer of each row of the times table
        self.departure_classes = [] if collect_data else None
        # (time, broken servers, servers on vacation) at each change
        self.server_log = [(0.0, 0, 0)] if collect_data else None
        # class of the customer of each event_log entry
        self.event_classes = [] if collect_data else None
        # [start, end or None] of each period a server spent blocked
        self.blocked_log = [] if collect_data else None
        # (time left, time spent waiting, class) of each customer who abandoned
        self.abandon_times = [] if collect_data else None
        # [server number, start, end or None] of each period a server was busy
        self.server_busy_log = [] if collect_data else None
        # (wasted work, set-up time, interruptions) of each row of the times table
        self.interruption_rows = [] if collect_data else None

    def _close_interval(self, time):
        """Record the interval [last event, time] with the state it had."""
        if self.collect_data:
            waiting = self.last_customer_number_in_waiting_room
            in_service = self.last_customer_number_in_service
            self.schape_customer_number.append([
                time, time - self.last_event_time, waiting, in_service,
                waiting + in_service, self.customer_rejected])
        self.last_event_time = time

    def _log(self, time, kind, customer=None):
        if self.collect_data:
            self.event_log.append((time, kind))
            self.event_classes.append(getattr(customer, "customer_class", None))

    def customer_arrival(self, waiting_number, service_number, time, customer=None):
        self._log(time, "in", customer)
        self._close_interval(time)
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number

    def customer_departure(self, waiting_number, service_number, time, event_list, queue, customer=None):
        self._log(time, "out", customer)
        self._close_interval(time)
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number

        if self.collect_data:
            enter_time, start_time = _current_visit_times(event_list, queue)
            if enter_time is not None and start_time is not None:
                if getattr(customer, "_preempted", False):
                    # served in several attempts: service = the useful work (the
                    # demand of the attempt that finished), the work lost in the
                    # other attempts is wasted, waiting = everything else
                    service = customer.processing_time
                    wasted = getattr(customer, "_wasted", 0.0)
                    setup = getattr(customer, "_setup", 0.0)
                    self.schape_times.append([time, (time - enter_time) - service - wasted - setup,
                                              service, time - enter_time])
                    self.interruption_rows.append((wasted, setup, getattr(customer, "_interruptions", 0)))
                else:
                    self.schape_times.append([time, start_time - enter_time,
                                              time - start_time, time - enter_time])
                    self.interruption_rows.append((0.0, 0.0, 0))
                self.departure_classes.append(getattr(customer, "customer_class", None))

    def state_change(self, waiting_number, service_number, time):
        """Customers moved between the waiting room and the servers (a breakdown,
        a repair, the end of a vacation)."""
        self._close_interval(time)
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number

    def server_busy_start(self, server, time):
        """Server number `server` takes a customer; returns its period number."""
        if not self.collect_data:
            return None
        self.server_busy_log.append([server, time, None])
        return len(self.server_busy_log) - 1

    def server_busy_end(self, period, time):
        if self.collect_data and period is not None:
            self.server_busy_log[period][2] = time

    def _server_utilization(self, servers, warmup, end_time):
        """Fraction of [warmup, end_time] each server spent busy."""
        busy = [0.0] * servers
        for server, start, end in self.server_busy_log:
            end = end_time if end is None else end
            overlap = min(end, end_time) - max(start, warmup)
            if overlap > 0:
                busy[server] += overlap
        return [b / (end_time - warmup) for b in busy]

    def blocked_start(self, time):
        """A server starts holding a blocked customer; returns its period number."""
        if not self.collect_data:
            return None
        self.blocked_log.append([time, None])
        return len(self.blocked_log) - 1

    def blocked_end(self, period, time):
        if self.collect_data and period is not None:
            self.blocked_log[period][1] = time

    def _busy_periods(self, intervals, warmup, end_time):
        """Busy periods (at least one customer present) and idle periods that
        start and end inside [warmup, end_time]: (number of busy periods,
        mean busy length, mean idle length)."""
        busy, idle = [], []
        state, since = None, None              # None until the window starts
        for start, end, waiting, in_service in intervals:
            if end <= warmup or start >= end_time or end <= start:
                continue
            present = waiting + in_service > 0
            if state is None:
                state, since = present, None   # entered mid-period: not counted
                continue
            if present != state:
                if since is not None:
                    (idle if present else busy).append(start - since)
                state, since = present, start
        return len(busy), _mean(busy), _mean(idle)

    def _blocked_average(self, warmup, end_time):
        """Time-average number of servers holding a blocked customer."""
        total = 0.0
        for start, end in self.blocked_log:
            end = end_time if end is None else end
            overlap = min(end, end_time) - max(start, warmup)
            if overlap > 0:
                total += overlap
        return total / (end_time - warmup)

    def times(self, warmup=0.0, end_time=None):
        """{"W": [...], "Wq": [...]}: the time in the system and the waiting time
        of every customer measured by summary() over [warmup, end_time] (arrived
        after the warm-up, left before end_time)."""
        self._check_collected()
        if end_time is None:
            end_time = self.last_event_time
        _check_window(warmup, end_time)
        measured = [row for row in self.schape_times[1:]
                    if row[0] - row[3] >= warmup and row[0] <= end_time]
        return {"W": [row[3] for row in measured], "Wq": [row[1] for row in measured]}

    def counts(self, start, end):
        """Events in the half-open interval [start, end): arrivals, departures,
        rejected, balked, abandoned. Adjacent intervals split the events exactly
        (summary() counts both ends of its window)."""
        self._check_collected()
        kinds = [kind for time, kind in self.event_log if start <= time < end]
        rejected, balked = kinds.count("reject"), kinds.count("balk")
        return {"arrivals": kinds.count("in") + rejected + balked,
                "departures": kinds.count("out"), "rejected": rejected,
                "balked": balked, "abandoned": kinds.count("abandon")}

    def times_by_arrival(self, start, end):
        """{"W": [...], "Wq": [...]} of the customers who arrived in [start, end)
        and have left (whenever they left): the times of the customers of a
        period of the day, even if they left after it."""
        self._check_collected()
        rows = [row for row in self.schape_times[1:] if start <= row[0] - row[3] < end]
        return {"W": [row[3] for row in rows], "Wq": [row[1] for row in rows]}

    def number_distribution(self, warmup=0.0, end_time=None):
        """Time-weighted distribution of the number of customers present
        (waiting or in service) over [warmup, end_time]: a list p with p[n] the
        fraction of time with n customers."""
        self._check_collected()
        if end_time is None:
            end_time = self.last_event_time
        _check_window(warmup, end_time)
        times = {}
        for start, end, waiting, in_service in self.intervals(end_time):
            overlap = min(end, end_time) - max(start, warmup)
            if overlap > 0:
                n = waiting + in_service
                times[n] = times.get(n, 0.0) + overlap
        duration = end_time - warmup
        return [times.get(n, 0.0) / duration for n in range(max(times, default=-1) + 1)]

    def servers_change(self, down, on_vacation, time):
        """Number of broken servers and of servers on vacation, from `time` on."""
        if self.collect_data:
            self.server_log.append((time, down, on_vacation))

    def _server_averages(self, warmup, end_time):
        """Time averages of the broken servers and of the servers on vacation."""
        log = self.server_log + [(end_time, 0, 0)]
        down = vacation = 0.0
        for (t0, d, v), (t1, _, _) in zip(log, log[1:]):
            overlap = min(t1, end_time) - max(t0, warmup)
            if overlap > 0:
                down += overlap * d
                vacation += overlap * v
        duration = end_time - warmup
        return down / duration, vacation / duration

    def customer_rejection(self, time, customer=None):
        # The state does not change, but the interval up to now must be counted
        # exactly once (C14: it used to repeat the previous interval).
        self.customer_rejected += 1
        self._log(time, "reject", customer)
        self._close_interval(time)

    def customer_balk(self, time, customer=None):
        """An arrival that refused to join: the state does not change."""
        self._log(time, "balk", customer)

    def customer_abandon(self, waiting_number, service_number, time, customer=None, queue=None):
        """A waiting customer ran out of patience and left (reneging)."""
        self._log(time, "abandon", customer)
        if self.collect_data and customer is not None:
            enter_time, _ = _current_visit_times(customer.events, queue)
            if enter_time is not None:
                self.abandon_times.append((time, time - enter_time,
                                           getattr(customer, "customer_class", None)))
        self._close_interval(time)
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number

    def _check_collected(self):
        if not self.collect_data:
            raise RuntimeError("No metrics were collected for '%s': create it with "
                               "stat_indicator=True" % self.queue_name)

    def intervals(self, end_time):
        """Every recorded interval (start, end, waiting, in service), plus the
        interval from the last event to end_time with the current state."""
        self._check_collected()
        out = [(row[0] - row[1], row[0], row[2], row[3]) for row in self.schape_customer_number[1:]]
        if end_time > self.last_event_time:
            out.append((self.last_event_time, end_time,
                        self.last_customer_number_in_waiting_room,
                        self.last_customer_number_in_service))
        return out

    def summary(self, warmup=0.0, end_time=None, servers=None, target_wait=None):
        """Steady-state performance measures over the window [warmup, end_time].

        Args:
            warmup: the start of the run to ignore (the transient phase).
            end_time: end of the observation window. Defaults to the last event
                recorded by this queue.
            servers: number of servers, for the utilisation. None: utilisation is
                the fraction of time the queue is not empty (processor sharing).
            target_wait: adds service_level, the fraction of the measured
                customers who waited at most this long.

        Time averages (L, Lq, utilisation) use the time inside the window. Times
        (W, Wq) use the customers who arrived after the warm-up and left before
        end_time. Throughput counts departures inside the window. Values that
        cannot be computed (e.g. W when nobody left) are None.
        """
        self._check_collected()
        if end_time is None:
            end_time = self.last_event_time
        _check_window(warmup, end_time)
        duration = end_time - warmup

        intervals = self.intervals(end_time)
        area_queue = area_service = busy_time = 0.0
        n_max = 0
        for start, end, waiting, in_service in intervals:
            overlap = min(end, end_time) - max(start, warmup)
            if overlap > 0:
                area_queue += overlap * waiting
                area_service += overlap * in_service
                n_max = max(n_max, waiting + in_service)
                if waiting + in_service > 0:
                    busy_time += overlap

        # times rows: [departure time, waiting time, service time, total time]
        measured = [row for row in self.schape_times[1:]
                    if row[0] - row[3] >= warmup and row[0] <= end_time]
        departures = sum(1 for row in self.schape_times[1:] if warmup <= row[0] <= end_time)
        in_window = [kind for time, kind in self.event_log if warmup <= time <= end_time]
        events_by_class = {}
        for (time, kind), cls in zip(self.event_log, self.event_classes):
            if cls is not None and warmup <= time <= end_time:
                events_by_class.setdefault(cls, []).append(kind)
        rejected = in_window.count("reject")
        balked = in_window.count("balk")
        abandoned = in_window.count("abandon")
        arrivals = rejected + balked + in_window.count("in")

        L = (area_queue + area_service) / duration
        busy_periods, busy_period_mean, idle_period_mean = self._busy_periods(
            intervals, warmup, end_time)
        servers_down, servers_on_vacation = self._server_averages(warmup, end_time)

        # per customer class: rows of the times table with their class
        classes = {cls: {"measured": [], "departures": 0, "lost": []} for cls in events_by_class}
        for row, cls, lost_row in zip(self.schape_times[1:], self.departure_classes,
                                      self.interruption_rows):
            if cls is None:
                continue
            c = classes.setdefault(cls, {"measured": [], "departures": 0, "lost": []})
            if warmup <= row[0] <= end_time:
                c["departures"] += 1
            if row[0] - row[3] >= warmup and row[0] <= end_time:
                c["measured"].append(row)
                c["lost"].append(lost_row)
        by_class = {}
        for cls, c in sorted(classes.items(), key=lambda kv: str(kv[0])):
            W_c = _mean(row[3] for row in c["measured"])
            Wq_c = _mean(row[1] for row in c["measured"])
            throughput_c = c["departures"] / duration
            kinds = events_by_class.get(cls, [])
            lost = {k: kinds.count(k) for k in ("reject", "balk", "abandon")}
            arrivals_c = kinds.count("in") + lost["reject"] + lost["balk"]
            # L and Lq per class by Little's law over the window, counting every
            # customer who spent time here: the served ones and those who abandoned
            gave_up = [t for left, t, c in self.abandon_times
                       if c == cls and left - t >= warmup and left <= end_time]
            passed = (c["departures"] + lost["abandon"]) / duration
            sojourn = _mean([row[3] for row in c["measured"]] + gave_up)
            waiting = _mean([row[1] for row in c["measured"]] + gave_up)
            by_class[cls] = {
                "L": passed * sojourn if sojourn is not None else None,
                "Lq": passed * waiting if waiting is not None else None,
                "W": W_c,
                "Wq": Wq_c,
                "throughput": throughput_c,
                "arrivals": arrivals_c,
                "departures": c["departures"],
                "rejected": lost["reject"],
                "balked": lost["balk"],
                "abandoned": lost["abandon"],
                "abandonment_probability": lost["abandon"] / arrivals_c if arrivals_c else None,
                "interruptions": _mean(n for _, _, n in c["lost"]),
                "wasted_work": _mean(w for w, _, _ in c["lost"]),
                "resume_cost_time": _mean(k for _, k, _ in c["lost"]),
                "customers_measured": len(c["measured"]),
            }
        waits = [row[1] for row in measured]
        totals = [row[3] for row in measured]
        # interruptions: of the measured customers (means), and of the departures
        # inside the window (rate, server time lost)
        lost_measured = [lost for row, lost in zip(self.schape_times[1:], self.interruption_rows)
                         if row[0] - row[3] >= warmup and row[0] <= end_time]
        lost_departed = [lost for row, lost in zip(self.schape_times[1:], self.interruption_rows)
                         if warmup <= row[0] <= end_time]
        server_time_lost = sum(w + k for w, k, _ in lost_departed)
        utilization = (area_service / duration / servers) if servers else busy_time / duration

        return {
            "L": L,
            "Lq": area_queue / duration,
            "W": _mean(row[3] for row in measured),
            "Wq": _mean(row[1] for row in measured),
            "utilization": utilization,
            "useful_utilization": (utilization - server_time_lost / duration / servers
                                   if servers else None),
            "throughput": departures / duration,
            "blocking_probability": rejected / arrivals if arrivals else None,
            "balking_probability": balked / arrivals if arrivals else None,
            "abandonment_probability": abandoned / arrivals if arrivals else None,
            "arrivals": arrivals,
            "departures": departures,
            "rejected": rejected,
            "balked": balked,
            "abandoned": abandoned,
            "servers_down": servers_down,
            "servers_on_vacation": servers_on_vacation,
            "servers_blocked": self._blocked_average(warmup, end_time),
            "server_utilization": (self._server_utilization(servers, warmup, end_time)
                                   if servers else None),
            "waiting_probability": _fraction(w > 1e-12 for w in waits),
            "service_level": (_fraction(w <= target_wait for w in waits)
                              if target_wait is not None else None),
            "target_wait": target_wait,
            "N_max": n_max,
            "busy_periods": busy_periods,
            "busy_period_mean": busy_period_mean,
            "idle_period_mean": idle_period_mean,
            **spread("W", totals),
            **spread("Wq", waits),
            "interruptions": _mean(n for _, _, n in lost_measured),
            "interruption_rate": sum(n for _, _, n in lost_departed) / duration,
            "wasted_work": _mean(w for w, _, _ in lost_measured),
            "resume_cost_time": _mean(k for _, k, _ in lost_measured),
            "customers_measured": len(measured),
            "classes": by_class,
            "warmup": warmup,
            "end_time": end_time,
        }

    def get_metrics(self, type="Basic"):   # Basic or Full
        """Return (customers table, times table) as new lists.

        "Full" adds the running time-average number in system / in queue and the
        running mean time in system / in queue. The stored data is never modified,
        so calling this several times gives the same result (C6).
        """
        self._check_collected()
        numbers = [list(row) for row in self.schape_customer_number]
        times = [list(row) for row in self.schape_times]
        if type == "Full":
            numbers[0] += ["Average customer number in system", "Average customer number in queue"]
            area_system = area_queue = 0
            for row in numbers[1:]:
                area_system += row[1] * row[4]
                area_queue += row[1] * row[2]
                row += [area_system / row[0], area_queue / row[0]] if row[0] != 0 else [0, 0]

            times[0] += ["Mean time in system", "Mean time in queue"]
            total_system = total_queue = 0
            for n, row in enumerate(times[1:], start=1):
                total_queue += row[1]
                total_system += row[3]
                row += [total_system / n, total_queue / n]
        return numbers, times


class Queue(Node):
    SUPPORTED_DISCIPLINES = (Discipline.FIFO, Discipline.FILO, Discipline.SIRO,
                             Discipline.SPT, Discipline.BIFS,
                             Discipline.PRIO, Discipline.PRIO_PREEMPTIVE)

    def __init__(self,
                 name:str,
                 waiting_room_capacity: int = None,
                 server_capacity: int = 1,
                 service_discipline: Discipline = Discipline.FIFO,
                 service_process: Distribution = Distribution.M,
                 distribution_param=None,
                 stat_indicator=False,
                 balking=None,
                 patience_process=None,
                 patience_param=None,
                 block_senders=False,
                 breakdown_process=None,
                 breakdown_param=None,
                 repair_process=None,
                 repair_param=None,
                 interrupted="resume",
                 vacation_process=None,
                 vacation_param=None,
                 resume_cost_process=None,
                 resume_cost_param=None):
        """
        Impatient customers (both go to the rejection destination, or leave):
        balking: the probability that an arriving customer refuses to join, given
            the number n of customers already in the queue (waiting or served):
            a function f(n), or a list [p0, p1, p2, ...] (the last value is used
            for larger n). Drawn from a stream derived from the service seed.
        patience_process, patience_param: reneging. A customer who has waited
            this long without starting service leaves, e.g.
            patience_process=Distribution.M, patience_param={"scale": 2, "seed": 5}.

        block_senders: blocking after service. When this queue is full (every
            server busy and the waiting room full), a Queue that sends it a
            customer keeps that customer in its server ("blocked") until a place
            frees here, instead of the customer being rejected. Needs a finite
            waiting room. Customers from other nodes (a generator, a splitter)
            are still rejected when it is full.

        Server breakdowns: each server works for a time drawn from
        breakdown_process/breakdown_param (time to failure, counted whether it
        is busy or idle), then is repaired in a time drawn from
        repair_process/repair_param. The customer it was serving goes back to
        the head of the waiting room; what it does when served again is set by
        `interrupted` (below).
        A *_param without its *_process means exponential.

        interrupted: what an interrupted customer (preempted by a higher priority
            with PRIO_PREEMPTIVE, or stopped by a breakdown) does when it gets a
            server back: "resume" (the work it had left, the default), "repeat"
            (all its work again; "restart" is another name) or "repeat_new" (a new
            service time, drawn again). One policy for both causes, or a dict such
            as {"preemption": "repeat", "breakdown": "resume"} (a missing cause
            resumes). The work lost is reported as wasted_work, not as waiting.
        resume_cost_process, resume_cost_param: a set-up time the server spends
            each time an interrupted customer gets a server back, before its work
            (never on a first start). A set-up that is interrupted is lost, and
            done again at the next resumption. Reported as resume_cost_time.
            A *_param without its *_process means exponential.

        Server vacations (vacation_process/vacation_param): a server that finds
        nobody to serve leaves for a vacation; when it comes back, it serves
        the waiting customers, or leaves again if there are none (multiple
        vacations). Cannot be combined with breakdowns.
        """
        super(Queue, self).__init__(name)

        # Maximum number of customers waiting (not counting those in service):
        # None = unlimited, 0 = no waiting room, n = at most n waiting.
        self.waiting_room_capacity = _check_waiting_room_capacity(waiting_room_capacity)
        
        # Number of servers available 
        self.server_capacity = server_capacity

        # Service discipline
        if service_discipline not in Queue.SUPPORTED_DISCIPLINES:
            raise ValueError("Queue does not support the %s discipline (supported: %s). "
                             "Use PSQueue for processor sharing."
                             % (service_discipline, ", ".join(str(d) for d in Queue.SUPPORTED_DISCIPLINES)))
        self.service_discipline = service_discipline

        self.list_waiting_customers=[]
        self.list_customers_benning_served=[]

        # order of arrival, for FIFO order within a priority (PRIO disciplines)
        self._arrival_order = itertools.count()

        # service processing distribution
        self.service_process = service_process
        self.rnd_generator = RandomGenerator(service_process, **(distribution_param or {}))

        # SIRO picks the next customer from its own stream, derived from the
        # service seed, so seeded runs are reproducible (R1) and the service
        # times stay the same whatever the discipline.
        self.selection_rng = derived_rng(self.rnd_generator.seed, stream=1)

        # blocking after service: senders wait for a place (see is_full)
        if block_senders and self.waiting_room_capacity is None:
            raise ValueError("queue '%s': block_senders needs a finite waiting_room_capacity"
                             % name)
        self.block_senders = bool(block_senders)
        self._blocked_senders = []        # (sending queue, customer), first blocked first
        self._reserved = 0                # places promised to released customers

        # impatient customers
        self.balking = _check_balking(balking)
        self.balking_rng = derived_rng(self.rnd_generator.seed, stream=2)
        if patience_process is None and patience_param is not None:
            patience_process = Distribution.M
        self.patience = (RandomGenerator(patience_process, **(patience_param or {}))
                         if patience_process is not None else None)

        # unreliable servers and vacations
        self.uptime = _optional_distribution(breakdown_process, breakdown_param)
        self.repair = _optional_distribution(repair_process, repair_param)
        self.vacation = _optional_distribution(vacation_process, vacation_param)
        if (self.uptime is None) != (self.repair is None):
            raise ValueError("queue '%s': breakdowns need both a breakdown (time to failure) "
                             "and a repair distribution" % name)
        if self.uptime is not None and self.vacation is not None:
            raise ValueError("queue '%s': breakdowns and vacations cannot be combined" % name)
        self.interrupted = interrupted
        self._policy = _interruption_policies(name, interrupted)
        self.resume_cost = _optional_distribution(resume_cost_process, resume_cost_param)
        if self.resume_cost is not None and self.uptime is None and \
                service_discipline != Discipline.PRIO_PREEMPTIVE:
            raise ValueError("queue '%s': a resumption cost needs interruptions: "
                             "PRIO_PREEMPTIVE or breakdowns" % name)
        self._servers_down = 0
        self._on_vacation = 0
        # customers whose service starts now but whose EVENT_START_PROC has not
        # been processed yet: they already hold a server (batches arrive together)
        self._starting = []          # customers whose start (EVENT_START_PROC) is pending
        # numbers of the free servers: a customer takes the lowest one
        # (ordered entry), for the utilization of each server
        self._free_servers = list(range(server_capacity))
        self._servers_started = False

        #metrics
        self.metrics_2 = _queue_metrics_2(self.queue_name, stat_indicator)

    # --- servers: breakdowns, repairs, vacations -----------------------------------

    def _busy(self):
        """Servers in use: customers in service, and those about to start."""
        return len(self.list_customers_benning_served) + len(self._starting)

    def _schedule_start(self, the_customer, time):
        self._starting.append(the_customer)
        self._take_server(the_customer, time)
        self.schedule("EVENT_START_PROC", self, the_customer, time)

    def _is_starting(self, the_customer):
        return any(c is the_customer for c in self._starting)

    def _cancel_start(self, the_customer, time):
        """Take back a start that is pending at this instant (to give its server to
        a higher priority, or because a server broke): the customer had not begun,
        so it is not interrupted; it waits again, and its EVENT_START_PROC is
        ignored (see event_start)."""
        self._starting = [c for c in self._starting if c is not the_customer]
        self._release_server(the_customer, time)
        if self.patience is not None and the_customer._renege_at is None:
            # it found a free server on arrival, so it had no patience yet
            the_customer._renege_at = time + self.patience.get_random()
            self.schedule("EVENT_RENEGE", self, the_customer, the_customer._renege_at)

    def _take_server(self, the_customer, time):
        server = heapq.heappop(self._free_servers) if self._free_servers else None
        the_customer._server = server
        the_customer._server_period = (self.metrics_2.server_busy_start(server, time)
                                       if server is not None else None)

    def _release_server(self, the_customer, time):
        server = getattr(the_customer, "_server", None)
        if server is not None:
            self.metrics_2.server_busy_end(the_customer._server_period, time)
            heapq.heappush(self._free_servers, server)
            the_customer._server = None

    def servers_available(self):
        """Servers that can serve now: neither broken nor on vacation."""
        return self.server_capacity - self._servers_down - self._on_vacation

    def start_servers(self, time):
        """At the start of a run: schedule each server's first breakdown, or
        send the (idle) servers on vacation."""
        if self._servers_started:
            return
        self._servers_started = True
        for _ in range(self.server_capacity):
            if self.uptime is not None:
                self.schedule("EVENT_BREAKDOWN", self, None, time + self.uptime.get_random())
            elif self.vacation is not None:
                self._start_vacation(time)

    def _start_vacation(self, time):
        self._on_vacation += 1
        self.metrics_2.servers_change(self._servers_down, self._on_vacation, time)
        self.schedule("EVENT_VACATION_END", self, None, time + self.vacation.get_random())

    def _start_waiting_customers(self):
        """Start serving waiting customers while servers are available.
        Returns how many were started."""
        started = 0
        while self.list_waiting_customers and self._busy() < self.servers_available():
            customer_next = self._get_customer_from_list()      # never None: the list is not empty
            self._schedule_start(customer_next, self._now)
            started += 1
        return started

    def event_server(self, event_type, time):
        """EVENT_BREAKDOWN, EVENT_REPAIR or EVENT_VACATION_END of one server."""
        self._now = time
        if event_type == "EVENT_BREAKDOWN":
            self._servers_down += 1
            self._interrupt_if_needed(time)
            self.schedule("EVENT_REPAIR", self, None, time + self.repair.get_random())
            started = 0
        elif event_type == "EVENT_REPAIR":
            self._servers_down -= 1
            self.schedule("EVENT_BREAKDOWN", self, None, time + self.uptime.get_random())
            started = self._start_waiting_customers()
        else:                                       # EVENT_VACATION_END
            self._on_vacation -= 1
            started = self._start_waiting_customers()
            if started == 0:
                # nobody to serve: another vacation
                self._on_vacation += 1
                self.schedule("EVENT_VACATION_END", self, None, time + self.vacation.get_random())
        self.metrics_2.servers_change(self._servers_down, self._on_vacation, time)
        self.metrics_2.state_change(len(self.list_waiting_customers), self._busy(), time)

    def _interrupt_if_needed(self, time):
        """A server broke: if more customers are in service than servers left,
        the one that started last goes back to the head of the waiting room.
        A blocked customer has finished its service and stays."""
        if self._busy() <= self.servers_available():
            return
        if self._starting:
            # a customer about to start at this instant has not begun: it waits again
            victim = self._starting[-1]
            self._cancel_start(victim, time)
            self.list_waiting_customers.insert(0, victim)
            return
        busy = [c for c in self.list_customers_benning_served if not getattr(c, "_blocked", False)]
        if not busy:
            return
        victim = max(busy, key=lambda c: c._service_start)
        self.list_customers_benning_served.remove(victim)
        self._release_server(victim, time)
        self._interrupt(victim, time, "breakdown")
        victim.add_event(self, "EVENT_INTERRUPTED", time)
        self.list_waiting_customers.insert(0, victim)

    def _interrupt(self, victim, time, cause):
        """Stop the service of `victim` (cause "preemption" or "breakdown") and
        apply the interruption policy of that cause to the work it had done:
        "resume" keeps it; "repeat" loses it (the same demand will be done again);
        "repeat_new" loses it and draws a new demand."""
        processing_time, consumed_time = victim.get_processing_time()
        elapsed = time - victim._service_start
        setup = getattr(victim, "_attempt_setup", 0.0)
        # a set-up is never kept: the part of it done here is lost
        victim._setup = getattr(victim, "_setup", 0.0) + min(elapsed, setup)
        victim._attempt_setup = 0.0
        done = min(elapsed - setup, processing_time - consumed_time)
        policy = self._policy[cause]
        if policy == "resume":
            if done > 0:
                victim.update_consumed_time(float(done))
        else:
            # everything done so far is lost, the useful work of earlier attempts too
            victim._wasted = getattr(victim, "_wasted", 0.0) + consumed_time + max(done, 0.0)
            if policy == "repeat":
                victim.consumed_time = 0
            else:
                victim.set_processing_time(self.rnd_generator.get_random())
        victim._interruptions = getattr(victim, "_interruptions", 0) + 1
        victim._end_time = None                    # its pending end of service is stale
        victim._preempted = True

    def _get_customer_from_list(self):
        """Select from the waiting room, the next customer to be served according to the service discipline 

        Returns:
            object: the customer object or 'None' if no customer is waiting

        Raises:
            RuntimeError: if the service discipline has no rule here (a discipline
                added without one): the caller would otherwise lose a customer
        """
        if not self.list_waiting_customers:
            return None

        if self.service_discipline == Discipline.FIFO :
            customer = self.list_waiting_customers.pop(0)
        
        elif self.service_discipline == Discipline.FILO :
            customer = self.list_waiting_customers.pop(-1)
        
        elif self.service_discipline == Discipline.SIRO :
            index = int(self.selection_rng.integers(len(self.list_waiting_customers)))
            customer = self.list_waiting_customers.pop(index)

        elif self.service_discipline == Discipline.SPT :
            # shortest processing time first (the first one in case of a tie)
            waiting = self.list_waiting_customers
            index = min(range(len(waiting)), key=lambda i: waiting[i].get_processing_time()[0])
            customer = waiting.pop(index)

        elif self.service_discipline in (Discipline.PRIO, Discipline.PRIO_PREEMPTIVE):
            # lowest priority number first; first arrived first within a priority
            waiting = self.list_waiting_customers
            index = min(range(len(waiting)), key=lambda i: (waiting[i].priority, waiting[i]._visit_order))
            customer = waiting.pop(index)

        elif self.service_discipline == Discipline.BIFS :
            # biggest processing time first (the first one in case of a tie)
            waiting = self.list_waiting_customers
            index = max(range(len(waiting)), key=lambda i: waiting[i].get_processing_time()[0])
            customer = waiting.pop(index)

        else:
            raise RuntimeError("queue %r: no rule to choose the next customer for the service "
                               "discipline %r" % (self.queue_name, self.service_discipline))

        return customer

    def event_enter(self, the_customer, time):
        """Trigeres the 'Enter' event

        Args:
            the_customer (object): The customer that enter to the queue
            time (float): The time the customer enters to the queue
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, Customer ):
            raise TypeError("expected a customer, got %s" % type(the_customer).__name__)

        # log the customer event 
        the_customer.add_event(self, "EVENT_ENTER_QUEUE", time)

        # a customer released from a blocked sender takes the place reserved for it
        if getattr(the_customer, "_reserved_at", None) is self:
            self._reserved -= 1
            the_customer._reserved_at = None

        # Balking: the customer may refuse to join, depending on how many are here
        if self.balking is not None:
            present = len(self.list_waiting_customers) + self._busy()
            if self.balking_rng.random() < self._balk_probability(present):
                the_customer.add_event(self, "EVENT_BALK", time)
                self.metrics_2.customer_balk(time, the_customer)
                self.send_to_next(time, self, the_customer, rejection_indicator=True)
                return

        # Admission: a customer is rejected only when every server is busy AND
        # the waiting room is full (None = unlimited, 0 = no waiting room).
        server_free = self.servers_available() > self._busy()
        if (not server_free and self.service_discipline == Discipline.PRIO_PREEMPTIVE
                and self._preempt_for(the_customer, time)):
            server_free = True
        room_left = self.waiting_room_capacity is None or \
            len(self.list_waiting_customers) < self.waiting_room_capacity
        if not server_free and not room_left:
            self.schedule("EVENT_REJECT_ENTER", self, the_customer, time)
            return

        # Assign the processing Time to the customer
        processing_time = self.rnd_generator.get_random()
        the_customer.set_processing_time(processing_time)
        the_customer._visit_order = next(self._arrival_order)
        the_customer._preempted = False
        the_customer._wasted, the_customer._interruptions = 0.0, 0
        the_customer._setup = the_customer._attempt_setup = 0.0

        # checking the server avaibility 
        the_customer._renege_at = None
        if server_free:
            self._schedule_start(the_customer, time)
        else :
            self.list_waiting_customers.append(the_customer)
            if self.patience is not None:
                # reneging: leave if service has not started by then
                the_customer._renege_at = time + self.patience.get_random()
                self.schedule("EVENT_RENEGE", self, the_customer, the_customer._renege_at)

        # update the metrics
        self._update_metrics("IN", time, customer=the_customer)

    def _balk_probability(self, present):
        if callable(self.balking):
            p = self.balking(present)
        else:
            p = self.balking[min(present, len(self.balking) - 1)]
        if isinstance(p, bool) or not isinstance(p, (int, float)) or not 0 <= p <= 1:
            raise ValueError("queue '%s': the balking probability for %d customers must be "
                             "a number between 0 and 1, got %r" % (self.queue_name, present, p))
        return p

    def event_renege(self, the_customer, time):
        """A waiting customer's patience runs out: it leaves the queue, unless its
        service has started (then the event is stale and ignored)."""
        if getattr(the_customer, "_renege_at", None) != time or \
                the_customer not in self.list_waiting_customers:
            return
        self.list_waiting_customers.remove(the_customer)
        the_customer._renege_at = None
        the_customer.add_event(self, "EVENT_RENEGE", time)
        self.metrics_2.customer_abandon(len(self.list_waiting_customers),
                                        self._busy(), time, the_customer, self)
        self.send_to_next(time, self, the_customer, rejection_indicator=True)
        self._release_blocked(time)
   
    def _preempt_for(self, newcomer, time):
        """PRIO_PREEMPTIVE: interrupt the lowest-priority customer in service, if
        its priority is lower than the newcomer's. The interrupted customer goes
        back to the waiting room and later resumes with the work it has left.
        Returns True if a server was freed."""
        # a blocked customer has finished its service: it cannot be interrupted
        lower = [c for c in self.list_customers_benning_served
                 if c.priority > newcomer.priority and not getattr(c, "_blocked", False)]
        # a customer about to start at this instant has not begun: it is taken back
        pending = [c for c in self._starting if c.priority > newcomer.priority]
        if pending:
            victim = max(pending, key=lambda c: c.priority)
            if not lower or victim.priority >= max(c.priority for c in lower):
                self._cancel_start(victim, time)
                self.list_waiting_customers.append(victim)
                return True
        if not lower:
            return False
        # the lowest priority; among those, the one that started last
        victim = max(lower, key=lambda c: (c.priority, c._service_start))
        self.list_customers_benning_served.remove(victim)
        self._release_server(victim, time)
        self._interrupt(victim, time, "preemption")
        victim.add_event(self, "EVENT_PREEMPT", time)
        self.list_waiting_customers.append(victim)
        return True

    def event_start(self, the_customer, time) :
        """Trigeres the 'Start' event

        Args:
            the_customer (object): The customer that start to be served
            time (float): The time the customer start the service
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, Customer ):
            raise TypeError("expected a customer, got %s" % type(the_customer).__name__)
        
        # a start taken back (preemption, breakdown) is stale: the customer waits
        if not self._is_starting(the_customer):
            return
        self._starting = [c for c in self._starting if c is not the_customer]

        # log the customer event 
        the_customer.add_event(self, "EVENT_START_PROC", time)

        self.list_customers_benning_served.append(the_customer)

        # its service starts: it can no longer renege
        the_customer._renege_at = None

        # the work left (all of it, unless the customer was interrupted before),
        # after a set-up if it was interrupted and the queue has a resumption cost
        processing_time, consumed_time = the_customer.get_processing_time()
        the_customer._service_start = time
        setup = (self.resume_cost.get_random()
                 if self.resume_cost is not None and getattr(the_customer, "_interruptions", 0)
                 else 0.0)
        the_customer._attempt_setup = setup
        time = time + setup + (processing_time - consumed_time)

        # scedule the end time; a preemption makes this event stale (see event_end)
        the_customer._end_time = time
        self.schedule("EVENT_END_PROC", self, the_customer, time)

    def event_end(self, the_customer, time) :
        """Trigeres the 'End' event

        Args:
            the_customer (object): The customer that finished to be served
            time (float): The time the customer finished the service
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, Customer ):
            raise TypeError("expected a customer, got %s" % type(the_customer).__name__)

        # An end of service planned before a preemption is stale: the customer was
        # interrupted, and its new end (if any) is another event.
        if getattr(the_customer, "_end_time", time) != time or \
                the_customer not in self.list_customers_benning_served:
            return
        the_customer._setup = getattr(the_customer, "_setup", 0.0) + getattr(the_customer, "_attempt_setup", 0.0)
        the_customer._attempt_setup = 0.0

        # blocking after service: the next queue is full, so the customer stays
        # in its server until a place frees there
        network = getattr(self, "_parent_network", None)
        destination = (network.blocking_destination(self, the_customer)
                       if network is not None else None)
        if destination is not None:
            the_customer.add_event(self, "EVENT_BLOCKED", time)
            the_customer._end_time = None
            the_customer._blocked = True
            the_customer._blocked_period = self.metrics_2.blocked_start(time)
            destination._blocked_senders.append((self, the_customer))
            return

        self._finish(the_customer, time)

    def _finish(self, the_customer, time):
        """The customer leaves the server: start the next one, update the
        metrics, send the customer on, and release the senders blocked here."""
        if getattr(the_customer, "_blocked", False):
            self.metrics_2.blocked_end(the_customer._blocked_period, time)
        the_customer._blocked = False
        # log the customer event
        the_customer.add_event(self, "EVENT_END_PROC", time)

        # Remove the customer from the processing list
        customer_index = self.list_customers_benning_served.index(the_customer)
        self.list_customers_benning_served.pop(customer_index)
        self._release_server(the_customer, time)

        # check if there is a cusummer waiting (and a server to serve it: one
        # may have broken down while this customer was blocked)
        customer_next = None

        if self.list_waiting_customers and self._busy() < self.servers_available():
            customer_next = self._get_customer_from_list()      # never None: the list is not empty
            self._schedule_start(customer_next, time)
        elif self.vacation is not None and not self.list_waiting_customers:
            self._start_vacation(time)             # nobody to serve: the server leaves

        # update the metrics
        self._update_metrics("OUT", time, customer_next != None, event_list = the_customer.events,
                             customer = the_customer)

        # measured here: the next node must not see this visit's interruptions
        the_customer._preempted = False
        the_customer._wasted, the_customer._interruptions = 0.0, 0
        the_customer._setup = the_customer._attempt_setup = 0.0

        # move the customer that finished the processing to the next queue
        self.send_to_next ( time, self, the_customer)

        # a place may have freed here: release the senders blocked by this queue
        self._release_blocked(time)

    def is_full(self):
        """Every place taken: servers, waiting room, and places promised to
        customers released from blocked senders."""
        if self.waiting_room_capacity is None:
            return False
        present = (self._busy() + len(self.list_waiting_customers)
                   + self._reserved)
        return present >= self.server_capacity + self.waiting_room_capacity

    def _release_blocked(self, time):
        """While there is room, let the first blocked sender send its customer."""
        while self._blocked_senders and not self.is_full():
            sender, blocked = self._blocked_senders.pop(0)
            self._reserved += 1
            blocked._reserved_at = self
            sender._finish(blocked, time)

    def event_reject(self, the_customer, time):
        """Trigeres the 'REJECT' event which ocurs when the raiting room is full.

        Args:
            the_customer (object): The customer that finished to be served
            time (float): The time the customer finished the service
        """        
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, Customer ):
            raise TypeError("expected a customer, got %s" % type(the_customer).__name__)

        # log the customer event
        the_customer.add_event(self, "EVENT_REJECT", time)

        self._update_metrics("REJECT", time, customer=the_customer)
        self.send_to_next ( time, self, the_customer, rejection_indicator = True)

    def _update_metrics(self, action, time, cunsummer_starting = False, event_list = (), customer = None):
        """Updates the metrics of the queue 

        Args:
            action (String): The event type leading to this call
            time (Float): The time the event occurs
            event_list (list, optional): List of all the events happned on the customer
        """
        if action == "IN":
            # a customer who found a free server is already counted in _busy()
            self.metrics_2.customer_arrival(len(self.list_waiting_customers), self._busy(), time,
                                            customer)
        
        elif action == "OUT":
            # the next customer, if one starts, is already counted in _busy()
            self.metrics_2.customer_departure(len(self.list_waiting_customers), self._busy(),
                                              time, event_list, self, customer)

        elif action == "REJECT":
            self.metrics_2.customer_rejection(time, customer)

        else:
            pass

    def summary(self, warmup=0.0, end_time=None, target_wait=None):
        """Steady-state performance measures of this node, over [warmup, end_time].

        Returns a dict: L, Lq, W, Wq, utilization, throughput, the loss
        probabilities and counts, the spread of W and Wq (std, max, p50, p90,
        p95, p99), waiting_probability, service_level (with target_wait),
        N_max, servers_down / on_vacation / blocked, per-class measures, ...
        (see Documentation/5_statistics.md). Needs stat_indicator=True.
        QueueSystem.summary() calls this for every node with the right end_time.
        """
        return self.metrics_2.summary(warmup, end_time, servers=self.server_capacity,
                                      target_wait=target_wait)

    def number_distribution(self, warmup=0.0, end_time=None):
        """p[n] = fraction of the time with n customers present, over [warmup, end_time]."""
        return self.metrics_2.number_distribution(warmup, end_time)

    def times(self, warmup=0.0, end_time=None):
        """{"W": [...], "Wq": [...]} of the customers measured over [warmup, end_time]."""
        return self.metrics_2.times(warmup, end_time)

    def times_by_arrival(self, start, end):
        """{"W": [...], "Wq": [...]} of the customers who arrived in [start, end)."""
        return self.metrics_2.times_by_arrival(start, end)

    def counts(self, start, end):
        """Arrivals, departures and lost customers in [start, end)."""
        return self.metrics_2.counts(start, end)

    def get_metrics(self, type="Full" ):
        """Ruturs back the metrics 

        Args:
            type (str, optional): The type of metrics. 
            "Basic": Only the values recorded during the simulation.
            "Full": The mean/average value will be computed


        Returns:
            shape: two shapes will be returned, the first giving the number of consumer metrics 
            and the second the different times.
        """ 
        return self.metrics_2.get_metrics(type)













            
