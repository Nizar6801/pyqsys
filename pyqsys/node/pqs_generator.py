import bisect

from numpy import random as np_random

from pyqsys.pqs_distribution import derived_rng, distribution, random_generator
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

# Thinning gives up after this many rejected candidates in a row: the rate has
# become (practically) zero for good, and the generator stops creating customers.
_MAX_REJECTED_CANDIDATES = 1_000_000


class Generator(qn_abstract_object):
    def __init__(self,
                 name:str,
                 generation_process: distribution = distribution.M,
                 distribution_param=None,
                 customer_class=None,
                 priority=0,
                 rate_schedule=None,
                 schedule_period=None,
                 rate_function=None,
                 max_rate=None,
                 batch_size=1):
        """
        customer_class: label given to every customer created here (e.g. "A");
            summary() then reports W, Wq and throughput for each class.
        priority: priority of these customers for the PRIO / PRIO_PREEMPTIVE
            disciplines. Lower numbers are served first (0 before 1).

        Arrival rate that varies over time (a non-homogeneous Poisson process),
        instead of generation_process:
        rate_schedule: [(start, rate), ...] with starts increasing from 0: the
            rate is `rate` from `start` until the next start. With
            schedule_period, the schedule repeats (e.g. 24 for a daily pattern).
        rate_function, max_rate: any function rate(t) >= 0, with max_rate an
            upper bound of it.
        distribution_param then only needs a seed: {"seed": 12}.

        batch_size: customers per arrival (batch arrivals). An int for a fixed
            size, or a list of probabilities [p1, p2, ...] of sizes 1, 2, ...
            (adding up to 1), drawn from a stream derived from the seed.
        """
        super(generator, self).__init__(name)

        if isinstance(priority, bool) or not isinstance(priority, (int, float)):
            raise TypeError("priority must be a number, got %s" % type(priority).__name__)
        self.customer_class = customer_class
        self.priority = priority
        self.customer_id = 0

        self.rate = None                       # rate(t) for a time-varying generator
        if rate_schedule is not None or rate_function is not None:
            self._setup_varying_rate(rate_schedule, schedule_period, rate_function, max_rate,
                                     distribution_param or {})
            self.rnd_generator = None
        else:
            if schedule_period is not None or max_rate is not None:
                raise ValueError("schedule_period and max_rate need a rate_schedule or a rate_function")
            self.rnd_generator = random_generator(generation_process, **(distribution_param or {}))

        self.batch_size, self.batch_probabilities = _check_batch_size(name, batch_size)
        self.batch_rng = derived_rng((distribution_param or {}).get("seed"), stream=3)
        self.last_batch = 0                    # customers created by the last arrival

    def _setup_varying_rate(self, schedule, period, function, max_rate, params):
        if schedule is not None and function is not None:
            raise ValueError("give a rate_schedule or a rate_function, not both")
        unknown = set(params) - {"seed"}
        if unknown:
            raise ValueError("a time-varying generator only takes a seed in distribution_param, "
                             "got %s" % ", ".join(sorted(unknown)))
        self.rng = np_random.default_rng(params.get("seed"))
        if function is not None:
            if not callable(function):
                raise TypeError("rate_function must be a function rate(t)")
            if not _number(max_rate) or max_rate <= 0:
                raise ValueError("a rate_function needs max_rate > 0, an upper bound of the rate")
            self.rate, self.max_rate = function, float(max_rate)
            self.rate_ends = False
            return
        steps = [tuple(step) for step in schedule] if hasattr(schedule, "__len__") else None
        if not steps or any(len(step) != 2 or not all(_number(v) for v in step) for step in steps):
            raise ValueError("rate_schedule must be a non-empty list of (start, rate) pairs")
        starts = [float(s) for s, _ in steps]
        rates = [float(r) for _, r in steps]
        if starts[0] != 0 or any(b <= a for a, b in zip(starts, starts[1:])):
            raise ValueError("rate_schedule must start at 0, with increasing starts")
        if any(r < 0 for r in rates) or max(rates) <= 0:
            raise ValueError("rate_schedule rates must be >= 0, and not all 0")
        if period is not None and (not _number(period) or period <= starts[-1]):
            raise ValueError("schedule_period must be after the last start of the schedule")

        def rate(t):
            if period is not None:
                t = t % period
            return rates[bisect.bisect_right(starts, t) - 1]

        self.rate, self.max_rate = rate, max(rates)
        # without a period, the last step lasts forever: if its rate is 0, no
        # customer will ever come again
        self.rate_ends = period is None and rates[-1] == 0
        self._last_start = starts[-1]

    def _next_arrival(self, time):
        """Time of the next arrival after `time`, or None if there is none."""
        if self.rate is None:
            return time + self.rnd_generator.get_random()
        # thinning: candidates at max_rate, each kept with probability rate / max_rate
        t = time
        for _ in range(_MAX_REJECTED_CANDIDATES):
            t += self.rng.exponential(1 / self.max_rate)
            if self.rate_ends and t >= self._last_start:
                return None
            if self.rng.random() * self.max_rate <= self.rate(t):
                return t
        return None

    def _draw_batch(self):
        if self.batch_probabilities is None:
            return self.batch_size
        return 1 + int(self.batch_rng.choice(len(self.batch_probabilities),
                                             p=self.batch_probabilities))

    def event_generate(self, time):
        # schedule another generation event
        next_time = self._next_arrival(time)
        if next_time is not None:
            self.schedule("EVENT_GENERATE", self, None, next_time)

        # one customer, or a batch arriving together
        self.last_batch = self._draw_batch()
        for _ in range(self.last_batch):
            consummmer_obj = customer(self.customer_id, self.customer_class, self.priority)
            self.customer_id += 1

            # log the customer event processing
            consummmer_obj.add_event(self, "EVENT_GENERATE", time)
            self.send_to_next (time, self, consummmer_obj)


def _check_batch_size(name, batch_size):
    """(fixed size, None) or (None, probabilities of sizes 1, 2, ...)."""
    if isinstance(batch_size, int) and not isinstance(batch_size, bool):
        if batch_size < 1:
            raise ValueError("generator '%s': batch_size must be >= 1, got %r" % (name, batch_size))
        return batch_size, None
    if isinstance(batch_size, (list, tuple)) and batch_size and all(
            _number(p) and p >= 0 for p in batch_size):
        if abs(sum(batch_size) - 1) > 1e-9:
            raise ValueError("generator '%s': the batch size probabilities add up to %.10g "
                             "instead of 1" % (name, sum(batch_size)))
        return None, [float(p) for p in batch_size]
    raise ValueError("generator '%s': batch_size must be an int >= 1 or a list of "
                     "probabilities of sizes 1, 2, ..., got %r" % (name, batch_size))


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# Old name, kept so that existing code and .pqs files keep working
generator = Generator
