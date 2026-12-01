import uuid
class Node():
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
        """Returns the Name of the queue as provided by the user

        Returns:
            String: The name of the queue
        """
        return self.queue_name
    
    def get_queue_uuid(self):
        """Returns the UUID of the queue. The UUID will be set automatically when the queue is instantiated

        Returns:
            String: The UUID of the queue
        """
        return self.UUID


# Old name, kept so that existing code and .pqs files keep working
qn_abstract_object = Node