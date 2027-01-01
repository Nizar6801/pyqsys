class Customer():
    def __init__(self, id, customer_class=None, priority=0):
        # customer identifier
        self.UUID = id

        # class label (any hashable, e.g. "A"): summary() reports measures per class
        self.customer_class = customer_class
        # the class at creation (a ClassSwitch may change customer_class on the way)
        self.initial_class = customer_class

        # priority for the PRIO and PRIO_PREEMPTIVE disciplines: lower is served first
        self.priority = priority

        # customer event list
        # It records all events involving the customer.
        # contains:
        #   * the queue reference
        #   * the event type
        #   * the time

        self.events = []

        # processing times
        self.processing_time = 0
        self.consumed_time = 0
        self.being_served = False

    def add_event(self, queue, event_type, time):
        event = {}
        event["queue"] = queue
        event["type"] = event_type
        event["time"] = time
        self.events.append(event)

    def set_processing_time(self, processing_time:float):
        if type(processing_time) != float:
            raise TypeError("processing time must be a float, got %s" % type(processing_time).__name__)
        if processing_time <= 0 :
            raise ValueError("processing time must be > 0, got %r" % (processing_time,))
        
        self.processing_time = processing_time
        self.consumed_time = 0

    def update_consumed_time(self, time:float):
        if type(time) != float:
            raise TypeError("consumed time must be a float, got %s" % type(time).__name__)
        if time <= 0  or self.consumed_time + time > self.processing_time:
            raise ValueError("consumed time %r is not > 0 or exceeds the remaining processing time" % (time,))
        
        self.consumed_time += time

    def get_service_state(self):
        return self.being_served

    def update_service_state(self, state):
        self.being_served = state

    def get_processing_time(self):
        return  self.processing_time ,  self.consumed_time 
