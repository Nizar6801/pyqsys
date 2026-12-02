
from pyqsys.pqs_distribution import derived_rng, distribution, random_generator
from pyqsys.pqs_discipline import discipline
from pyqsys.pqs_customer import customer
from pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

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
    """Metrics of one queue (shared by `queue` and `ps_queue`).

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

    def _close_interval(self, time):
        """Record the interval [last event, time] with the state it had."""
        if self.collect_data:
            waiting = self.last_customer_number_in_waiting_room
            in_service = self.last_customer_number_in_service
            self.schape_customer_number.append([
                time, time - self.last_event_time, waiting, in_service,
                waiting + in_service, self.customer_rejected])
        self.last_event_time = time

    def customer_arrival(self, waiting_number, service_number, time):
        self._close_interval(time)
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number

    def customer_departure(self, waiting_number, service_number, time, event_list, queue):
        self._close_interval(time)
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number

        if self.collect_data:
            enter_time, start_time = _current_visit_times(event_list, queue)
            if enter_time is not None and start_time is not None:
                self.schape_times.append([time, start_time - enter_time,
                                          time - start_time, time - enter_time])

    def customer_rejection(self, time):
        # The state does not change, but the interval up to now must be counted
        # exactly once (C14: it used to repeat the previous interval).
        self.customer_rejected += 1
        self._close_interval(time)

    def _check_collected(self):
        if not self.collect_data:
            raise RuntimeError("No metrics were collected for '%s': create it with "
                               "stat_indicator=True" % self.queue_name)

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


class queue(qn_abstract_object):
    def __init__(self,
                 name:str,
                 waiting_room_capacity: int = None,
                 server_capacity: int = 1,
                 service_dicipline: discipline = discipline.FIFO,
                 service_process: distribution = distribution.M,
                 distribution_param={},
                 stat_indicator=False):

        super(queue, self).__init__(name)

        # Maximum number of customers waiting (not counting those in service):
        # None = unlimited, 0 = no waiting room, n = at most n waiting.
        self.waiting_room_capacity = _check_waiting_room_capacity(waiting_room_capacity)
        
        # Number of servers available 
        self.server_capacity = server_capacity

        # Service discipline
        # example : FIFO, LIFO 
        self.service_discipline = service_dicipline

        self.list_waiting_customers=[]
        self.list_customers_benning_served=[]

        # service processing distribution
        self.service_process = service_process
        self.rnd_generator = random_generator(service_process, **distribution_param)

        # SIRO picks the next customer from its own stream, derived from the
        # service seed, so seeded runs are reproducible (R1) and the service
        # times stay the same whatever the discipline.
        self.selection_rng = derived_rng(self.rnd_generator.seed, stream=1)

        #metrics
        self.metrics_2 = _queue_metrics_2(self.queue_name, stat_indicator)

    def _get_customer_from_list(self):
        """Select from the waiting room, the next customer to be served according to the service discipline 

        Returns:
            object: the customer object or 'None' if no customer is waiting
        """
        customer = None
        try:
            if self.service_discipline == discipline.FIFO :
                customer = self.list_waiting_customers.pop(0)
            
            elif self.service_discipline == discipline.FILO :
                customer = self.list_waiting_customers.pop(-1)
            
            elif self.service_discipline == discipline.SIRO :
                index = int(self.selection_rng.integers(len(self.list_waiting_customers)))
                # log 
                #print ("customer:",index,"choosen from:",len(self.list_waiting_customers))
                customer = self.list_waiting_customers.pop(index)
            
            elif self.service_discipline == discipline.SPT :
                min = self.list_waiting_customers[0].get_processing_time()[0]
                index = 0
                str_log = str(min)+","
                for i in range( 1, len(self.list_waiting_customers)):
                    if self.list_waiting_customers[i].get_processing_time()[0] < min:
                        index = i
                        min = self.list_waiting_customers[i].get_processing_time()[0]
                    
                    str_log = str_log + str(self.list_waiting_customers[i].get_processing_time()[0]) + ","
                # log 
                # print ("customer:",min,"list:",str_log)                
                
                if index != None :
                    customer = self.list_waiting_customers.pop(index)
            
            elif self.service_discipline == discipline.BIFS :
                max = self.list_waiting_customers[0].get_processing_time()[0]
                index = 0
                str_log = str(max)+","
                for i in range( 1, len(self.list_waiting_customers)):
                    if max < self.list_waiting_customers[i].get_processing_time()[0] :
                        index = i
                        max = self.list_waiting_customers[i].get_processing_time()[0]
                    
                    str_log = str_log + str(self.list_waiting_customers[i].get_processing_time()[0]) + ","

                # log 
                
                #print ("customer:",max,"list:",str_log)                
                
                if index != None :
                    customer = self.list_waiting_customers.pop(index)

        except:
            # case the waiting list is empty
            pass
        
        return customer

    def event_enter(self, the_customer, time):
        """Trigeres the 'Enter' event

        Args:
            the_customer (object): The customer that enter to the queue
            time (float): The time the customer enters to the queue
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, customer ):
            raise TypeError

        # log the customer event 
        the_customer.add_event(self, "EVENT_ENTER_QUEUE", time)

        # Admission: a customer is rejected only when every server is busy AND
        # the waiting room is full (None = unlimited, 0 = no waiting room).
        server_free = self.server_capacity > len(self.list_customers_benning_served)
        room_left = self.waiting_room_capacity is None or \
            len(self.list_waiting_customers) < self.waiting_room_capacity
        if not server_free and not room_left:
            self.schedule("EVENT_REJECT_ENTER", self, the_customer, time)
            return

        # Assign the processing Time to the customer
        processing_time = self.rnd_generator.get_random()
        the_customer.set_processing_time(processing_time)        

        # checking the server avaibility 
        if server_free:
            self.schedule("EVENT_START_PROC", self, the_customer, time)
        else :
            self.list_waiting_customers.append(the_customer)

        # update the metrics
        self._update_metrics("IN", time)
   
    def event_start(self, the_customer, time) :
        """Trigeres the 'Start' event

        Args:
            the_customer (object): The customer that start to be served
            time (float): The time the customer start the service
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, customer ):
            raise TypeError
        
        # log the customer event 
        the_customer.add_event(self, "EVENT_START_PROC", time)


        if the_customer is not None :
            self.list_customers_benning_served.append(the_customer)
        else:
            # need to handel this case:
            return

        # get the processsing time of the customer
        time = time + the_customer.get_processing_time()[0]


        # scedule the end time
        self.schedule("EVENT_END_PROC", self, the_customer, time)

    def event_end(self, the_customer, time) :
        """Trigeres the 'End' event

        Args:
            the_customer (object): The customer that finished to be served
            time (float): The time the customer finished the service
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, customer ):
            raise TypeError

        # log the customer event
        the_customer.add_event(self, "EVENT_END_PROC", time)

        # Remove the customer from the processing list
        customer_index = self.list_customers_benning_served.index(the_customer)
        self.list_customers_benning_served.pop(customer_index)

        # check if there is a cusummer waiting
        customer_next = None

        if len(self.list_waiting_customers) != 0 :
            customer_next = self._get_customer_from_list()

            if customer_next is not None :
                self.schedule("EVENT_START_PROC", self, customer_next, time)
            else:
                # need to handel this case:
                return

        # update the metrics
        self._update_metrics("OUT", time, customer_next != None, event_list = the_customer.events )

        # move the customer that finished the processing to the next queue
        self.send_to_next ( time, self, the_customer)

    def event_reject(self, the_customer, time):
        """Trigeres the 'REJECT' event which ocurs when the raiting room is full.

        Args:
            the_customer (object): The customer that finished to be served
            time (float): The time the customer finished the service
        """        
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, customer ):
            raise TypeError

        # log the customer event
        the_customer.add_event(self, "EVENT_REJECT", time)

        self._update_metrics("REJECT",time)
        self.send_to_next ( time, self, the_customer, rejection_indicator = True)

    def _update_metrics(self, action, time, cunsummer_starting = False, event_list =[]):
        """Updates the metrics of the queue 

        Args:
            action (String): The event type leading to this call
            time (Float): The time the event occurs
            event_list (list, optional): List of all the events happned on the customer
        """
        if action == "IN":
            if self.server_capacity > len(self.list_customers_benning_served):
                self.metrics_2.customer_arrival( len(self.list_waiting_customers) , len(self.list_customers_benning_served) + 1, time)
            else:
                self.metrics_2.customer_arrival( len(self.list_waiting_customers) , len(self.list_customers_benning_served), time)
        
        elif action == "OUT":
            if cunsummer_starting == True :
                self.metrics_2.customer_departure(len(self.list_waiting_customers), len(self.list_customers_benning_served) + 1,time,event_list, self)
            else:
                self.metrics_2.customer_departure(len(self.list_waiting_customers), len(self.list_customers_benning_served),time,event_list, self)                

        elif action == "REJECT":
            self.metrics_2.customer_rejection(time)

        else:
            pass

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













            