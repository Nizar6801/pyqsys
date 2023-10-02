#from pqs_distribution import distribution_type, exponential
#from pyqsys.pqs_discipline import pqs_discipline
from pyqsys.pqs_customer import customer
from pyqsys.pqs_queue_network_abstract_object import qn_abstract_object

class section_metrics():
    def __init__(self,section_name):
        self.queue_name = section_name
        self.nb_customer_in_section = 0
        self.total_number_of_customers_entred = 0
        self.total_number_of_customers_left = 0
        self.somme_number_of_customer = 0
        self.average_number_of_customers = 0
        self.mean_time_spent_in_section =0
        self.last_transition_time = 0

    def customer_arrival(self,time):
        self.total_number_of_customers_entred += 1

        if time > 0 :
            self.somme_number_of_customer = self.somme_number_of_customer + self.nb_customer_in_section * (time - self.last_transition_time)
            self.average_number_of_customers = self.somme_number_of_customer / time

        self.last_transition_time = time
        self.nb_customer_in_section += 1     
        self.print_metrics("In section")

    def customer_departure(self, time):
        self.total_number_of_customers_left +=1

        if time > 0 :
            self.somme_number_of_customer = self.somme_number_of_customer + self.nb_customer_in_section * (time - self.last_transition_time)
            self.average_number_of_customers = self.somme_number_of_customer / time

        self.last_transition_time = time
        self.nb_customer_in_section -= 1 
        self.print_metrics("Out section")

    def customer_departure_2(self,event_list, section):
        if len(event_list) < 4:
            return

        for x in event_list:
            if x["queue"] == section:
                if x["type"] == "EVENT_ENTER_SECTION":
                    enter_time= x["time"]
                elif x["type"] == "EVENT_EXIT_SECTION":
                    end_processing_time = x["time"]
                else:
                    return
                
        self.mean_time_spent_in_section = (self.mean_time_spent_in_section * (self.total_number_of_customers_left-1) + ( end_processing_time - enter_time)) / self.total_number_of_customers_left

        self.print_metrics_times()


                    
    def print_metrics_times(self):
        return 
        print(  "Mean time in section:",self.mean_time_spent_in_queue)


    def print_metrics(self, action):
        return
        print(self.queue_name, "/", action, \
              "/ Current Nomber od customer in section: ", self.nb_customer_in_section, \
            "/ Average customer nb in system: ", self.average_number_of_customers )

class section_metrics_2():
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

        for x in event_list:
            if x["queue"] == section:
                if x["type"] == "EVENT_ENTER_SECTION":
                    enter_time= x["time"]
                elif x["type"] == "EVENT_EXIT_SECTION":
                    end_processing_time = x["time"]
                else:
                    return
                
        self.time_in_section = end_processing_time - enter_time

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
    
    def _compute_average_numbers(self):
        S = 0
        self.schape_customer_number[0].append("Average customer number in system")

        for x in self.schape_customer_number[1:]:
            S = S + x[1] * x[2]
            if x[0] != 0 :
                x.append (S/x[0])        
            else :
                x.append (0)

    def _compute_mean_times(self):
        Ws = 0
        N = 0

        self.schape_times[0].append("Mean time in system")

        for x in self.schape_times[1:]:
            Ws += x[1]
            N += 1

            if N != 0:
                x.append (Ws/N)  
            else :
                x.append (0)

    def get_metrics(self, type="Basic"):   # Basic or Full
        if type == "Full":
            self._compute_average_numbers()
            self._compute_mean_times()  
        else:
            # considered as Basic
            pass    
        return  self.schape_customer_number,  self.schape_times


class section_edge(qn_abstract_object):
    def __init__(self,
                 name:str,
                 stat_indicator=False):

        super(section_edge, self).__init__(name)

        #metrics
        self.metrics_2 = section_metrics_2(self.queue_name, stat_indicator)

    def event_enter(self, customer, time):
        """Trigeres the 'Enter' event

        Args:
            customer (object): The customer that enter to the queue
            time (float): The time the customer enter to the queue
        """

        # check if we are entering or leaving the section
        for x in customer.events:
            if x["type"] == "EVENT_ENTER_SECTION" and x["queue"] == self:
                event_type =  "EVENT_EXIT_SECTION"
                break
        else:
            event_type =  "EVENT_ENTER_SECTION"

        # log the customer event 
        customer.add_event(self, event_type, time)

        # update the metrics
        self.update_metrics(event_type, time, event_list = customer.events)

        # move the customer that finished the processing to the next queue
        # the queue_index 0 means the first queue after the start marker
        # the queue_index 1 means the first queue after the End marke
        self.send_to_next ( time, self, customer, 0 if event_type == "EVENT_ENTER_SECTION" else 1) 


    def update_metrics(self, action, time, cunsummer_starting = False, event_list =[]):
        if action == "EVENT_ENTER_SECTION":
            self.metrics_2.customer_arrival(time)
        elif action == "EVENT_EXIT_SECTION":
            self.metrics_2.customer_departure(time,event_list, self)   
    
    def get_metrics(self, type="Full" ):        
        return self.metrics_2.get_metrics(type)










            