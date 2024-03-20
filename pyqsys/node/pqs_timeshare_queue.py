from  pyqsys.pqs_distribution import distribution, random_generator
from  pyqsys.pqs_discipline import discipline
from  pyqsys.pqs_customer import customer
from  pyqsys.node.pqs_queue_network_abstract_object import qn_abstract_object

from numpy import random

class _queue_metrics():
    def __init__(self,queue_name):
        self.queue_name = queue_name
        # self.nb_in_out = 0 # to be deleted

        self.total_number_of_customers_entred = 0
        self.total_number_of_customers_left = 0
        self.average_number_of_customers = 0
        self.average_number_of_waiting_customers = 0

        self.number_of_customer_in = 0
        self.number_of_wiating_customer =0

        self.mean_time_spent_in_queue =0
        self.mean_waiting_time = 0
        self.mean_service_time = 0

        self.last_transition_time = 0
        self.somme_number_of_customer = 0
        self.somme_waiting_customer_number = 0
        self.last_waiting_customer_number =0
        self.last_in_queue_number = 0

        self.total_number_of_customer_rejected =0
        self.average_number_of_rejected_customers =0
        self.somme_number_of_customer_rejected =0
        self.last_rejected_time =0
        self.first_customer_time = 0

    def customer_rejected(self,time):
        self.total_number_of_customer_rejected += 1

        self.last_rejected_time = time

    def customer_arrival_new(self, waiting_number, service_number, time):
        if self.total_number_of_customers_entred == 0:
            self.first_customer_time = time

        self.total_number_of_customers_entred += 1

        system_number = self.last_waiting_customer_number+  self.last_in_queue_number

        if time > 0 :
            self.somme_number_of_customer = self.somme_number_of_customer + (self.last_waiting_customer_number+  self.last_in_queue_number) * (time - self.last_transition_time)
            self.somme_waiting_customer_number = self.somme_waiting_customer_number + self.last_waiting_customer_number * (time - self.last_transition_time)

            self.average_number_of_customers = self.somme_number_of_customer / (time - self.first_customer_time )
            self.average_number_of_waiting_customers = self.somme_waiting_customer_number / (time - self.first_customer_time )

            self.number_of_customer_in = system_number
            self.number_of_wiating_customer = self.last_waiting_customer_number

        self.last_transition_time = time
        self.last_waiting_customer_number = waiting_number
        self.last_in_queue_number = service_number        
        
        self.print_metrics("In ", waiting_number, service_number)

    def customer_departure_new(self, waiting_number, service_number, time):
        self.total_number_of_customers_left +=1

        system_number = self.last_waiting_customer_number+  self.last_in_queue_number

        if time > 0 :
            self.somme_number_of_customer = self.somme_number_of_customer + (self.last_waiting_customer_number+  self.last_in_queue_number) * (time - self.last_transition_time)
            self.somme_waiting_customer_number = self.somme_waiting_customer_number + self.last_waiting_customer_number * (time - self.last_transition_time)


            self.average_number_of_customers = self.somme_number_of_customer / (time - self.first_customer_time )
            self.average_number_of_waiting_customers = self.somme_waiting_customer_number / (time - self.first_customer_time )

            self.number_of_customer_in = system_number
            self.number_of_wiating_customer = self.last_waiting_customer_number

        self.last_transition_time = time
        self.last_waiting_customer_number = waiting_number
        self.last_in_queue_number = service_number 
        self.print_metrics("Out", waiting_number, service_number)

    def customer_departure_2(self,event_list, queue):
        if len(event_list) < 4:
            return

        for x in event_list:
            if x["queue"] == queue:
                if x["type"] == "EVENT_ENTER_QUEUE":
                    enter_time= x["time"]
                elif x["type"] == "EVENT_START_PROC":
                    start_processing_time = x["time"]
                elif x["type"] == "EVENT_END_PROC":
                    end_processing_time = x["time"]
                else:
                    return
                
        waiting_time = start_processing_time - enter_time
        service_time = end_processing_time - start_processing_time

        self.mean_time_spent_in_queue = (self.mean_time_spent_in_queue * (self.total_number_of_customers_left-1) + waiting_time + service_time) / self.total_number_of_customers_left
        self.mean_waiting_time = (self.mean_waiting_time * (self.total_number_of_customers_left-1) + waiting_time) / self.total_number_of_customers_left
        self.mean_service_time = (self.mean_service_time * (self.total_number_of_customers_left-1) + service_time) / self.total_number_of_customers_left

        self.print_metrics_times()


                    
    def print_metrics_times(self):
        return 
        print(  "Mean time in queue:",self.mean_time_spent_in_queue,\
                "/ Mean waiting time:",self.mean_waiting_time,\
                "/ Mean service time:",self.mean_service_time)


    def print_metrics(self, action,waiting_number, service_number):
        return
        print(self.queue_name, "/", action,"/ Waiting: ", waiting_number, \
            "/ Service: ", service_number, \
            "/ Average waiting room length: ", self.average_number_of_waiting_customers, \
            "/ Average customer nb in system: ", self.average_number_of_customers )


class _queue_metrics_2():
    def __init__(self,queue_name, collect_data= False):
        self.queue_name = queue_name

        self.last_event_time = 0
        self.last_customer_number_in_waiting_room = 0
        self.last_customer_number_in_service = 0

        self.quantum_time = 0
        self.customer_number_in_waiting_room = 0
        self.customer_number_in_service = 0

        self.customer_rejected = 0
        self.last_rejected_time = 0

        # data collection
        self.collect_data = collect_data
        if self.collect_data == True:
            self.schape_customer_number=[["Time","quantum-time","customers in queue","customers in service", "customers in system","customers rejected"]]
            self.schape_times=[["Time","Waiting time","Service time","Total time"]]
        else:
            self.schape_customer_number=None
            self.schape_times=None

    def customer_arrival(self, waiting_number, service_number, time):
        self.quantum_time = time -   self.last_event_time
        self.customer_number_in_waiting_room = self.last_customer_number_in_waiting_room
        self.customer_number_in_service = self.last_customer_number_in_service

        self.last_event_time = time
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number
        
        self.collect_metrics("IN")


    def customer_departure(self, waiting_number, service_number, time, event_list, queue):
        self.quantum_time = time -   self.last_event_time
        self.customer_number_in_waiting_room = self.last_customer_number_in_waiting_room
        self.customer_number_in_service = self.last_customer_number_in_service

        self.last_event_time = time
        self.last_customer_number_in_waiting_room = waiting_number
        self.last_customer_number_in_service = service_number
        
        for x in event_list:
            if x["queue"] == queue:
                if x["type"] == "EVENT_ENTER_QUEUE":
                    enter_time= x["time"]
                elif x["type"] == "EVENT_START_PROC":
                    start_processing_time = x["time"]
                elif x["type"] == "EVENT_END_PROC":
                    end_processing_time = x["time"]
                else:
                    return
                
        self.waiting_time = start_processing_time - enter_time
        self.service_time = end_processing_time - start_processing_time
        self.queue_time = end_processing_time - enter_time

        self.collect_metrics("OUT")

    def customer_rejected(self,time):
        self.customer_rejected += 1

        self.last_rejected_time = time

        self.collect_metrics("REJECT")
    
    def collect_metrics(self, event_type):
        if self.collect_data == True:
            self.schape_customer_number.append ([
                self.last_event_time,
                self.quantum_time,
                self.customer_number_in_waiting_room ,
                self.customer_number_in_service,
                self.customer_number_in_waiting_room + self.customer_number_in_service,
                self.customer_rejected
            ]
            )
            if event_type == "OUT":
                self.schape_times.append([
                    self.last_event_time,
                    self.waiting_time,
                    self.service_time,
                    self.queue_time               
                ])            
    
    def _compute_average_numbers(self):
        S = 0
        Sq =0

        self.schape_customer_number[0].append("Average customer number in system")
        self.schape_customer_number[0].append("Average customer number in queue")

        for x in self.schape_customer_number[1:]:
            S = S + x[1] * x[4]
            Sq = Sq + x[1] * x[2]
            if x[0] != 0 :
                x.append (S/x[0])
                x.append (Sq/x[0])            
            else :
                x.append (0)
                x.append (0)

    def _compute_mean_times(self):
        Wq = 0
        Ws = 0
        N = 0

        self.schape_times[0].append("Mean time in system")
        self.schape_times[0].append("Mean time in queue")

        for x in self.schape_times[1:]:
            Wq += x[1]
            Ws += x[3]
            N += 1

            if N != 0:
                x.append (Ws/N)  
                x.append (Wq/N)
            else :
                x.append (0)
                x.append (0)

    
    def get_metrics(self, type="Basic"):   # Basic or Full
        
        if type == "Full":
            self._compute_average_numbers()
            self._compute_mean_times()  
        else:
            # considered as Basic
            pass    
        return  self.schape_customer_number,  self.schape_times



class ps_queue(qn_abstract_object):
    """Prosess sharing queue

    Args:
        qn_abstract_object (_type_): inherites from qn_abstract_object class
    """
    def __init__(self,
                 name:str,
                 waiting_room_capacity: int = 0,
                 server_capacity: int = 1,
                 service_dicipline: discipline = discipline.PS,
                 service_process: distribution = distribution.M,
                 distribution_param={},
                 stat_indicator=False,
                 quantum = 1/20):

        super(ps_queue, self).__init__(name)

        if service_dicipline != discipline.PS :
            raise ValueError

        # Maximum number of customers inline
        # 0 means illimited
        self.waiting_room_capacity = waiting_room_capacity
        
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
                index = random.randint(0, len(self.list_waiting_customers) )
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

        # checking the waiting list avaibility 
        if self.waiting_room_capacity == 0 or  \
            len(self.list_waiting_customers) < self.waiting_room_capacity :
              pass
        else:
            self.schedule("EVENT_REJECT_ENTER", self, the_customer, time)
            return

        # checking the server avaibility 
        if self.server_capacity > len(self.list_customers_benning_served):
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
            self.metrics.customer_rejected(time)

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













            