import weakref
#from pqs_distribution import distribution_type, exponential
#from pyqsys.pqs_discipline import pqs_discipline
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

class _section_metrics_2():
    def __init__(self,section_name, collect_data= False):
        self.queue_name = section_name

        self.nb_customer_in_section = 0
        self.last_nb_customer_in_section =0

        self.delta_time = 0

        self.last_transition_time = 0
        self.time_in_section=0

        # data collection
        self.collect_data = collect_data
        if self.collect_data == True:
            self.schape_customer_number=[["time","Delta-time","customer in sytem"]]
            self.schape_times=[["time","Time in system"]]
        else:
            self.schape_customer_number=None
            self.schape_times=None 

    def customer_arrival(self,time): 
        self.delta_time = time -   self.last_transition_time
        self.last_transition_time = time

        self.nb_customer_in_section = self.last_nb_customer_in_section
        self.last_nb_customer_in_section += 1   

        self.collect_metrics ("EVENT_ENTER_SECTION")

    def customer_departure(self, time, event_list, section):
        self.delta_time = time -   self.last_transition_time 
        self.last_transition_time = time
        self.nb_customer_in_section = self.last_nb_customer_in_section
        self.last_nb_customer_in_section -= 1 

        # time of the matching entry: the most recent EVENT_ENTER_SECTION here
        enter_time = next(x["time"] for x in reversed(event_list)
                          if x["queue"] is section and x["type"] == "EVENT_ENTER_SECTION")
        self.time_in_section = time - enter_time

        self.collect_metrics ("EVENT_EXIT_SECTION")

    def collect_metrics(self, event_type):
        if self.collect_data == True :
            self.schape_customer_number.append ([
                self.last_transition_time,  #0
                self.delta_time, #1
                self.nb_customer_in_section #2
            ])
            if event_type == "EVENT_EXIT_SECTION":
                self.schape_times.append([
                    self.last_transition_time, #0
                    self.time_in_section  #1              
                ])        
    
    def intervals(self, end_time):
        """Every recorded interval (start, end, customers in the section), plus the
        interval from the last event to end_time with the current number."""
        out = [(row[0] - row[1], row[0], row[2]) for row in self.schape_customer_number[1:]]
        if end_time > self.last_transition_time:
            out.append((self.last_transition_time, end_time, self.last_nb_customer_in_section))
        return out

    def summary(self, warmup=0.0, end_time=None):
        """L (mean number in the section), W (mean time in the section, customers
        who entered after the warm-up) and throughput (exits per unit of time)
        over [warmup, end_time]."""
        from pyqsys.node.pqs_queue import _check_window, _mean, spread
        if not self.collect_data:
            raise RuntimeError("No metrics were collected for '%s': create it with "
                               "stat_indicator=True" % self.queue_name)
        if end_time is None:
            end_time = self.last_transition_time
        _check_window(warmup, end_time)
        duration = end_time - warmup

        intervals = self.intervals(end_time)
        area = 0.0
        for start, end, number in intervals:
            overlap = min(end, end_time) - max(start, warmup)
            if overlap > 0:
                area += overlap * number

        # times rows: [exit time, time in the section]
        measured = [row for row in self.schape_times[1:]
                    if row[0] - row[1] >= warmup and row[0] <= end_time]
        exits = sum(1 for row in self.schape_times[1:] if warmup <= row[0] <= end_time)
        return {
            "L": area / duration,
            "W": _mean(row[1] for row in measured),
            "throughput": exits / duration,
            **spread("W", [row[1] for row in measured]),
            "customers_measured": len(measured),
            "warmup": warmup,
            "end_time": end_time,
        }

    def get_metrics(self, type="Basic"):   # Basic or Full
        """Return (customers table, times table) as new lists.

        "Full" adds the running time-average number in the section and the running
        mean time in the section. The stored data is never modified, so calling
        this several times gives the same result (C6).
        """
        if not self.collect_data:
            raise RuntimeError("No metrics were collected for '%s': create it with "
                               "stat_indicator=True" % self.queue_name)
        numbers = [list(row) for row in self.schape_customer_number]
        times = [list(row) for row in self.schape_times]
        if type == "Full":
            numbers[0].append("Average customer number in system")
            area = 0
            for row in numbers[1:]:
                area += row[1] * row[2]
                row.append(area / row[0] if row[0] != 0 else 0)

            times[0].append("Mean time in system")
            total = 0
            for n, row in enumerate(times[1:], start=1):
                total += row[1]
                row.append(total / n)
        return numbers, times


class SectionEdge(qn_abstract_object):
    def __init__(self,
                 name:str,
                 stat_indicator=False):

        super(section_edge, self).__init__(name)

        #metrics
        self.metrics_2 = _section_metrics_2(self.queue_name, stat_indicator)

        # customers currently inside the section. A WeakSet compares by identity
        # and forgets customers that left the system without leaving the section.
        self._inside = weakref.WeakSet()

    def event_enter(self, the_customer, time):
        """Trigeres the 'Enter' event

        Args:
            customer (object): The customer that enter to the queue
            time (float): The time the customer enters to the queue
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, customer ):
            raise TypeError("expected a customer, got %s" % type(the_customer).__name__)

        # Entering or leaving? The section keeps track of the customers inside it,
        # so a customer can pass through the same section several times (C18).
        if the_customer in self._inside:
            self._inside.discard(the_customer)
            event_type = "EVENT_EXIT_SECTION"
        else:
            self._inside.add(the_customer)
            event_type = "EVENT_ENTER_SECTION"

        # log the event in the event_log of the customer
        the_customer.add_event(self, event_type, time)

        # update the metrics
        self._update_metrics(event_type, time, event_list = the_customer.events)

        # move the customer that finished the processing to the next queue
        # the queue_index 0 it is the first queue after the start marker
        # the queue_index 1 it is the first queue after the End marker
        self.send_to_next ( time, self, the_customer, 0 if event_type == "EVENT_ENTER_SECTION" else 1) 


    def _update_metrics(self, action, time, event_list = ()):
        """Updates the metrics of the queue 

        Args:
            action (String): The event type leading to this call
            time (Float): The time the event occurs
            event_list (list, optional): List of all the events happned on the customer
        """
        if action == "EVENT_ENTER_SECTION":
            self.metrics_2.customer_arrival(time)
        elif action == "EVENT_EXIT_SECTION":
            self.metrics_2.customer_departure(time,event_list, self)   
    
    def summary(self, warmup=0.0, end_time=None, target_wait=None):
        """Steady-state measures of the section over [warmup, end_time]: L, W,
        throughput. Needs stat_indicator=True."""
        return self.metrics_2.summary(warmup, end_time)

    def times(self, warmup=0.0, end_time=None):
        """{"W": [...]}: the time spent in the section by every customer measured
        by summary() over [warmup, end_time]."""
        from pyqsys.node.pqs_queue import _check_window
        m = self.metrics_2
        if not m.collect_data:
            raise RuntimeError("No metrics were collected for '%s': create it with "
                               "stat_indicator=True" % self.queue_name)
        if end_time is None:
            end_time = m.last_transition_time
        _check_window(warmup, end_time)
        return {"W": [row[1] for row in m.schape_times[1:]
                      if row[0] - row[1] >= warmup and row[0] <= end_time]}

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


# Old name, kept so that existing code and .pqs files keep working
section_edge = SectionEdge










            