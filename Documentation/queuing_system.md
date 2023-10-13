# Queueing System Simulation
- [Queueing System Simulation](#queueing-system-simulation)
  - [qn\_abstract\_object class](#qn_abstract_object-class)
  - [queue class](#queue-class)
    - [*event\_enter* method](#event_enter-method)
    - [*event\_start* method](#event_start-method)
    - [*event\_end* method](#event_end-method)
    - [*event\_reject* method](#event_reject-method)
    - [\_get\_customer\_from\_list method](#_get_customer_from_list-method)
    - [\_update\_metrics method](#_update_metrics-method)
    - [get\_metrics method](#get_metrics-method)
  - [generator](#generator)
    - [distribution\_type class](#distribution_type-class)
    - [random\_generator class](#random_generator-class)
      - [get\_random method](#get_random-method)
  - [flow\_splitter](#flow_splitter)
  - [section\_edge](#section_edge)
  - [queue\_system](#queue_system)
  - [scheduler](#scheduler)
  - [customer](#customer)
  - [discipline](#discipline)
  - [distribution](#distribution)

## qn_abstract_object class
An abstract class from which all the queuing network  nodes inherit.

*Arguments*
- **name**: String name of the node

*Methods*
- **set_environment**: Adds a callback functions to enable the node to interact with the queuing system..
    - **schedule_cbk** : adds a new event to the scheduler that will be triggred at the specified time.
    - **send_to_next** : Moves the customer to the subsequent queue or outside the system.

- **get_queue_name**: returns the name of the node.  
**Returns**  
the string name of the node.

- **get_queue_uuid**: returns the UUID of the node which is created at the instantiation of the class.   
**Returns**  
the string UUID of the node

## queue class
This class creates a elementary Queue. 

Diffrent types of queues can be created: M/M/1, M/M/n, M/M/n/m ...
``` python
def __init__(self, 
                name:str,
                waiting_room_capacity: int = 0,
                server_capacity: int = 1,
                service_dicipline: pqs_discipline = "FIFO",
                service_process: distribution_type = "M",
                distribution_param={},
                stat_indicator=False)
```
*Arguments*

- **name** : the name of the queue provided by the user
- **waiting_room_capacity** : specifies the size of the waiting room. The value 0 means that the size is unlimited.
- **server_capacity** : specifies the number of servers available simultanuislly
- **service_dicipline** : specifies the order in which customers are served.
  | Discipline | Description |
  | ---------- | ----------- |
  | FIFO | First in first out |
  | LIFO | Last in first out |
  | SIRO | Random selection |
  | SPT | Short processing time first |
  | BIFS | Biggest in first served |

- **service_process** : specifies the service time distribution
  
  | Discipline | Description |
  | ---------- | ----------- |
  | M | Poisson  distribution|
  | Ek | Erlang distribution with shape paramter egal to k |

- **distribution_param** : A list of parameters that are necessary for the distribution used by the service process. It is provided by a key-value list. The parameters included in this list depend on the distribution.
> Note:   
> A *seed* parameter can be added for all distributions to reproduce the same random number generation sequence, which is very useful in simulation.

``` python
# for a Poisson arrival
arrival_param = {"scale": 1/2, "seed": 12347}
```
- **stat_indicator** : indicates if the simulation data will be collected.

*Methods*  
### *event_enter* method
This function is called when a customer enter to the queue.
``` python
def event_enter(self, customer, time)
```
**Arguments**
- **customer** : an object that represents the customer entring in the queue.
- **time**: the entring time in unit of time 

### *event_start* method
This function is called when a customer begins to be served.
``` python
def event_start(self, customer, time)
```
**Arguments**
- **customer** : an object the represents the customer entring in the queue.
- **time**: the entring time in unit of time 

### *event_end* method
This function is called when a customer finishes to be served.
``` python
def event_end (self, customer, time)
```
**Arguments**
- **customer** : an object the represents the customer entring in the queue.
- **time**: the entring time in unit of time 

### *event_reject* method
This function is called when a customer finishes to be served.
``` python
def event_end (self, customer, time)
```
**Arguments**
- **customer** : an object the represents the customer being rejected due to no available place in the queue.
- **time**: the entring time in unit of time 

### _get_customer_from_list method 
This method is called internally to provide the next customer to be served from the waiting room according the the service decipline specified.
``` python
def _get_customer_from_list(self):
```
**Returns**
- the customer object if any or None if no customer is waiting

### _update_metrics method
This method is called internally to update the metrics collected uring the simulation.
``` python
def update_metrics(self, action, time, cunsummer_starting = False, event_list =[]):
```
**Arguments**  
- **action** : A String, specifying the action that prompted the call. *IN*: when the customer enters the queue. *OUT*: when the customer exits the queue. *REJECT* when the customer is rejected before entering the queue.   
- **time**: A Float, specifying the time when the action happens.
- **cunsummer_starting**: A Boolean, indicates if a customer is starting the service.
- **event_list** : A List, specifying all the events that occurred to the customer during their journey through the system.

### get_metrics method
This method provides the metrics collected by the queue durring the simulation.
``` python
def get_metrics(self, type="Full" ) 
```

**Arguments**
- **type** : A String, specifying the type of metrics required. "Full": the average number of customers and the mean time in the queue are computed before returning. If this parameter is not provided a basic metric is returned.

**Returns**
- Two shapes, the first it  represents the metrics of the customer number and the second represents the time spend by the customers in the queue.

Customer metrics:  

| Data | Basic metrics | Full metrics |
| -----| --------------| --------- |
|Time | X | X |
|Delta-time | X | X |
|customers in queue| X | X |
|customers in service |  X | X |
|customers in system | X | X |
|customers rejected | X | X |
|Average customer number in system |  | X |
|Average customer number in queue | | X | 

Time metrics:  
| Data | Basic metrics | Full metrics |
| -----| --------------| --------- |
|Time| X | X |
|Waiting time| X | X |
|Service time| X | X |
|Total time| X | X |
|Mean time in system| | X |
|Mean time in queue| | X |

## generator

### distribution_type class
Creates an enum type of all supported distributions.

``` python
class distribution_type(Enum):
    M = 1  # M for a Poisson arrival distribution
    Ek = 2  # erlang distribution with shape = k
    G = 3  # G for a general distribution (mean and variance)
```

### random_generator class
Creates a random number gennerator according to distributions specified.
``` python
def __init__(self, distribution :distribution_type="M", **kwargs)
```

**Arguments**
- **distribution** : specifies the distribution of generator
  
    | Distribution | Description |
    | ---------- | ----------- |
    | M | Poisson  distribution|
    | Ek | Erlang distribution with shape paramter egal to k |

- **kwargs** : A list of parameters that are necessary for the distribution. It is provided by a key-value list. The parameters included in this list depend on the distribution.

    |Distribution| seed | scale | shape | comment |
    | ------------ | ----- | ------| -------| -----------|
    | M | Optional | Yes | | |
    | Ek| Optional | Yes | Yes | k interger > 0 |

> Note:   
> A *seed* parameter can be added for all distributions to reproduce the same random number generation sequence, which is very useful in simulation.

#### get_random method
Generates a random number and returns it.
``` python
get_random(self):
```

**Returns**
- a float, a number that is randomly selected from the parameterized distribution.


## flow_splitter
## section_edge
## queue_system
## scheduler
## customer
## discipline
## distribution