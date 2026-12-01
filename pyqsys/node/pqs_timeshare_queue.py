from  pyqsys.pqs_distribution import derived_rng, distribution, random_generator
from  pyqsys.pqs_discipline import discipline
from  pyqsys.pqs_customer import customer
from  pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object
from  pyqsys.node.pqs_queue import _check_waiting_room_capacity, _queue_metrics_2


class ps_queue(qn_abstract_object):
    """Prosess sharing queue

    Args:
        qn_abstract_object (_type_): inherites from qn_abstract_object class
    """
    def __init__(self,
                 name:str,
                 waiting_room_capacity: int = None,
                 server_capacity: int = 1,
                 service_dicipline: discipline = discipline.PS,
                 service_process: distribution = distribution.M,
                 distribution_param={},
                 stat_indicator=False,
                 quantum = 1/20):

        super(ps_queue, self).__init__(name)

        if service_dicipline != discipline.PS :
            raise ValueError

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

        # quantum
        # by default it is set to 1/10 of the service rate
        self.quantum = quantum

    def _get_customer_from_waiting_list(self):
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

            elif self.service_discipline == discipline.PS:
                customer = self.list_waiting_customers.pop(0)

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

    def _get_customer_to_be_served(self, customer_index):
        """ Returns the customer that will be served from the service list. 
        The Round-robin alogorithm is used to find the next customer.

        Args:
            customer_index (int): currently in service

        Returns:
            int: The index of the customer that will be served or None if no customer is in the list.
        """

        for i in range(customer_index-1, -1, -1):
            if self.list_customers_benning_served[i].get_service_state() == False:
                customer_index = i
                break
        else:
            for i in range( len(self.list_customers_benning_served) -1,customer_index -1,-1):
                if self.list_customers_benning_served[i].get_service_state() == False:
                    customer_index = i
                    break
            else:
                customer_index = None
        
        return customer_index

    def event_enter(self, the_customer, time):
        """Handels the 'Enter' event

        Args:
            the_customer (object): The customer that enter to the queue
            time (float): The time the customer enter to the queue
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

        # checking the server avaibility 
        if server_free:
            self.schedule("EVENT_START_PROC", self, the_customer, time)
        else :
            self.list_waiting_customers.append(the_customer)

        # update the metrics
        self.update_metrics("IN", time)
   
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

        if the_customer is None :
             return
        
        self.list_customers_benning_served.append(the_customer)

        # set the processsing time of the customer
        processing_time = self.rnd_generator.get_random()
        the_customer.set_processing_time(processing_time)

        if processing_time >= self.quantum : 
            # scedule the first quantum_time event
            self.schedule("EVENT_QUANTUM_END", self, the_customer, time +self.quantum)
            the_customer.update_service_state(True)
        else:
            #update the remainnig time for the end processing
            the_customer.update_consumed_time(processing_time)

            # schedule end processing event
            self.schedule("EVENT_END_PROC", self, the_customer, time + processing_time)
            the_customer.update_service_state(True)


    def event_quantum_t(self,the_customer, time):
        """Trigeres the 'Start' event

        Args:
            customer (object): The customer that start to be served
            time (float): The time the customer start the service
        """
        # Check if the the_customer variable is an instance of customer class
        if not isinstance(the_customer, customer ):
            raise TypeError
        
        # log the customer event 
        the_customer.add_event(self, "EVENT_QUANTUM_END", time)

        #update the remainnig time
        the_customer.update_consumed_time(self.quantum)
        the_customer.update_service_state(False)

        # check if there is a cusummer waiting
        next_customer = None

        if len(self.list_waiting_customers) != 0 :
            next_customer = self._get_customer_from_waiting_list()

            if next_customer is not None :
                self.schedule("EVENT_START_PROC", self, next_customer, time)
            else:
                # need to handel this case:
                return
        else:
            # continue with the customers already started their processing
            customer_index = self.list_customers_benning_served.index(the_customer)

            # if customer_index > 0:
            #     customer_index += -1
            # else:
            #     if len(self.list_customers_benning_served) != 0 :
            #         customer_index = len(self.list_customers_benning_served) - 1
            #     else:
            #         customer_index = None

            customer_index= self._get_customer_to_be_served(customer_index)
            
            if customer_index != None :
                next_customer = self.list_customers_benning_served[customer_index]

                
                p_time, r_time = next_customer.get_processing_time()

                if r_time + self.quantum >= p_time :
                    # schedule end processing event
                    self.schedule("EVENT_END_PROC", self, next_customer, time + p_time - r_time)

                    #update the remainnig time for the end processing
                    next_customer.update_consumed_time(p_time - r_time)
                    next_customer.update_service_state(True)
                else:
                    # schedule next quantum event for the cunsummer
                    self.schedule("EVENT_QUANTUM_END", self, next_customer, time + self.quantum)
                    next_customer.update_service_state(True)

    def event_end(self, the_customer, time) :
        """Trigeres the 'End' event

        Args:
            customer (object): The customer that finished to be served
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
        the_customer.update_service_state(False)

        # check if there is a cusummer waiting
        customer_next = None

        if len(self.list_waiting_customers) != 0 :
            customer_next = self._get_customer_from_waiting_list()

            if customer_next is not None :
                self.schedule("EVENT_START_PROC", self, customer_next, time)
            else:
                # need to handel this case:
                return
        else:
            # continue with the customers already started their processing

            # if customer_index > 0:
            #     customer_index += -1
            # else:
            #     if len(self.list_customers_benning_served) != 0 :
            #         customer_index = len(self.list_customers_benning_served) - 1
            #     else:
            #         customer_index = None

            customer_index= self._get_customer_to_be_served(customer_index)


            if customer_index != None :
                next_customer = self.list_customers_benning_served[customer_index]
                

                p_time, r_time = next_customer.get_processing_time()

                if r_time + self.quantum >= p_time :
                    # schedule end processing event
                    self.schedule("EVENT_END_PROC", self, next_customer, time + p_time - r_time)

                    #update the remainnig time for the end processing
                    next_customer.update_consumed_time(p_time - r_time)
                    next_customer.update_service_state(True)
                else:
                    # schedule next quantum_t event for the cunsummer
                    self.schedule("EVENT_QUANTUM_END", self, next_customer, time + self.quantum)
                    next_customer.update_service_state(True)
        
        # log on the std output for testing
        # self.log_event_out(customer)

        # update the metrics
        self.update_metrics("OUT", time, customer_next != None, event_list = the_customer.events )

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

        self.update_metrics("REJECT",time)
        self.send_to_next ( time, self, the_customer, rejection_indicator = True)

    def update_metrics(self, action, time, cunsummer_starting = False, event_list =[]):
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
    
    def log_event_out(self,customer) :
        print ("The customer", customer.UUID,":" )
        for x in customer.events:
            print("     ",x["type"],":",x["time"])













            