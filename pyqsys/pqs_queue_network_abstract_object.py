import uuid
class qn_abstract_object():
    def __init__ ( self, 
                  name:str):
        #Node name assigned by the user
        self.queue_name = name

        #generate a random uuid
        self.UUID = str(uuid.uuid4())    

        #callback functions
        self.schedule = None
        self.send_to_next = None   

    def set_environment (self, schedule_cbk, send_to_next_cbk):
        """ Add the callback functions needed by the queue

        Args:
            schedule_cbk (function): Callback function to push the event to the scheduler.
            send_to_next_cbk (function): Callback function to send the customer to the next queue.
        """
        self.schedule = schedule_cbk
        self.send_to_next = send_to_next_cbk  

    def get_queue_name(self):
        return self.queue_name
    
    def get_queue_uuid(self):
        return self.self.UUID