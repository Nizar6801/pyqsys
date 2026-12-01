# PYQSYS simulation step by step

Let’s delve into how to utilize the **PYQSYS** framework for simulating various queuing systems. 

- [PYQSYS simulation step by step](#pyqsys-simulation-step-by-step)
  - [M/M/1 queue](#mm1-queue)
    - [Step 1 -- Create the model](#step-1----create-the-model)
    - [Step 2 -- Run the simulation](#step-2----run-the-simulation)
    - [Step 3 -- Exploit the simulation result](#step-3----exploit-the-simulation-result)
  - [Ek/M/1 queue](#ekm1-queue)
  - [M/M/n queue](#mmn-queue)
  - [M/M/1/m queue](#mm1m-queue)
  - [Time-sharing queue](#time-sharing-queue)


## M/M/1 queue
To adhere to Kendall’s notation, we can represent this system as **M/M/1/$\infty$/$\infty$/FIFO**. Each component of the notation signifies specific characteristics of the queueing system:

|Parameter|Description|Value|Signification|
|---|---|:---|:---|
|A|The arrival process|M|Poisson process|
|S|The service time distribution|M|Markovian distribution|
|c|The number of servers|1|Only one server|
|K|The number of places in the queue|$\infty$ (default)|unlimited |
|N|the calling population|$\infty$ (default)|unlimited |
|D|the queue's discipline|FIFO (default)|first arrived first served|

Let’s delve into the three essential steps of simulation, as outlined in the introduction. The model can be visualized as follows:

:::mermaid
flowchart LR
    A(Generator) --> B(Queue)
    B --> C( )
:::


### Step 1 -- Create the model 

* To set up this system, we begin by creating an instance of a **queue_system**.

```python
from pyqsys.pqs_queue_system import queue_system

# Instantiate a queing system
qs= queue_system()
```

* Next, we create a customer or job **generator** that represents the arrivals occurring at a rate of (&lambda;) following a Poisson process.

```python
from pyqsys.node.pqs_generator import generator, distribution

lambda_rate = 2    

# Create a generator
arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
source = generator("GEN1",distribution.M ,distribution_param=arrival_param)
```

> Notes:  
> The properties of the *arrival_param* depend on the specific arrival distribution being used. In our case, we’re dealing with the Poisson distribution.  
> For the Poisson distribution, we only need one parameter: The *scale*.
> * The **scale** is utilized to compute the inter-arrival time. Specifically, it is expressed as 1/λ, where λ represents the arrival rate.
> * Optionally, we have the **seed** parameter. When provided, it ensures that the same sequence of inter-arrival times is generated each time we run the simulation. This feature is particularly useful for studying system behavior consistently.


* Following the setup, we create a **queue** characterized by the following components:

  * Buffer or Waiting Room: The queue has an unlimited number of places to accommodate waiting customers.  
  * Server: There is a single server responsible for serving customers.  
  * Service Time: The service time follows an Exponential distribution with a rate parameter of (&mu;).  

```python
from pyqsys.node.pqs_generator import generator
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_discipline import discipline

mu_rate = 4

# Create a queue
service_param = {"scale": 1/mu_rate, "seed": 23456}
q1 = queue("QUEUE1",
            server_capacity = 1,
            waiting_room_capacity = None,
            service_process = distribution.M,
            distribution_param = service_param,
            service_dicipline= discipline.FIFO,
            stat_indicator= True )
```

In the instructions provided, most of the parameters from Kendall’s notation are explicitly defined. However, the parameter “N” (representing the population size) is not explicitly considered and is assumed to be infinite ($\infty$). 

> Note:
> *waiting_room_capacity* is the number of customers that can wait while every server is busy:
> * *None* (the default): unlimited, the capacity is $\infty$
> * *0*: no waiting room. A customer who finds every server busy is rejected (loss system, M/M/c/c)
> * *n*: at most *n* customers wait. The next ones are rejected
>
> Before this version, *0* meant unlimited. Models that wrote *0* for an unlimited waiting room must now use *None*, or leave the parameter out.

When the *stat_indicator* is set to True, the simulation collects metrics during its execution. You can retrieve these metrics by calling the *get_metrics()* method. This feature allows you to analyze and evaluate the system’s performance based on the collected data.

* To finalize the setup, we must incorporate the nodes into the system. 

```python
# Add the generator to the system
qs.add_generator(source, q1)

# Add the queue to the system
qs.add_queue(q1)
```

Here the nodes are added to the *queue_system*. In addition to that, the links between the nodes will be specified. 

The *add_generator()* method takes 2 prameters. the first one is the generator to add (*source*) and the second is the destination node once the customer is generated (*q1*).

the *add_queue()* method takes also 2 parameters, the queue to add *q1* and the destinattion node. In our cas, the second parameter is omited since *q1* is the last node of the system.

### Step 2 -- Run the simulation
Once the System is build we can run the simulation.

```python
# Run the simulation - 50000 customers will be generated and pushed in the system
# before the simulation stops
qs.run(50000) 
```
To start the simulation we call the *run()* method with one paramter which is the number of customers to be generated before the simulation stops.

### Step 3 -- Exploit the simulation result 
To retrieve the simulation metrics, you can invoke the *get_metrics()* method. This function will provide us with valuable information collected during the simulation.

```python
# Get the simulation data
Shape1, Shape2 = q1.get_metrics()
```

The get_metrics() method returns two sets of metrics:
  * The first set provides customer number metrics.
  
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

  * The second set provides time metrics.
  
    | Data | Basic metrics | Full metrics |
    | -----| --------------| --------- |
    |Time| X | X |
    |Waiting time| X | X |
    |Service time| X | X |
    |Total time| X | X |
    |Mean time in system| | X |
    |Mean time in queue| | X |

By utilizing a plotting tool, we can delve into the simulation metrics and generate informative graphs. These visual representations help us analyze trends, patterns, and performance metrics effectively.

![](./Images/introduction_fing1.png)

![](./Images/MM1_customer_number.png)

![](./Images/MM1_times.png)

## Ek/M/1 queue

Building on the previous example, we'll keep the same system setup but swap the service time distribution. Instead of a *Markovian* distribution, we'll use an *Erlang* distribution this time.


```python
from pyqsys.node.pqs_generator import generator
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_discipline import discipline

mu_rate = 8

# Create a queue
service_param = {"scale": 1/mu_rate, "shape": 2, "seed": 23456}
q1 = queue("QUEUE1",
            server_capacity = 1,
            waiting_room_capacity = None,
            service_process = distribution.Ek,
            distribution_param = service_param,
            service_dicipline= discipline.FIFO,
            stat_indicator= True )
```

> Important:  
> The *Erlang* distribution needs two settings:
> * *scale* (Rate): This controls how often events occur.
> * *shape* (K): This represents the number of stages or tasks required to complete something. It must be a whole positive number (1, 2, 3, etc.).


> Note:
> If the *shape* is set to 1, the distribution is identital to *Exponential* distribution

Let’s dive into the simulation results.

![](./Images/ME21_fing1.png)

![](./Images/ME1_customer_number.png)

![](./Images/ME21_times.png)

## M/M/n queue
This sample builds on the first one, but with a key difference: we'll be using two servers instead of just one.

```python
from pyqsys.node.pqs_generator import generator
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_discipline import discipline

mu_rate = 4

# Create a queue
service_param = {"scale": 1/mu_rate, "seed": 23456}
q1 = queue("QUEUE1",
            server_capacity = 2,
            waiting_room_capacity = None,
            service_process = distribution.M,
            distribution_param = service_param,
            service_dicipline= discipline.FIFO,
            stat_indicator= True )
```

> Note:  
> the *server_capacity* parameter is now set to 2

![](./Images/MM2_fing1.png)

## M/M/1/m queue
In this example, we will restrict the capacity of the waiting room and observe how it affects both the waiting time and the number of customers in the queue.

> Note:  
> M/M/1/m queues limit the total number of customers in the system (including those being served) to m. In **PYQSYS**, this translates to restricting the waiting room's capacity. Therefore, to match the M/M/1/m behavior, set the *waiting_room_capacity* parameter to *m* - the number of servers (*server_capacity*).
> With *waiting_room_capacity* = 0, the queue has no waiting room at all: this is the M/M/c/c loss system (Erlang B).



```python
from pyqsys.node.pqs_generator import generator
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_discipline import discipline

mu_rate = 4
waiting_room_capacity= 3

# Create a queue
service_param = {"scale": 1/mu_rate, "seed": 23456}
q1 = queue("QUEUE1", 
            waiting_room_capacity = waiting_room_capacity,
            server_capacity = 1,
            service_process= distribution.M,
            distribution_param=service_param,
            service_dicipline= discipline.FIFO
            stat_indicator= True)
```

![](./Images/MM1n_figure1.png)

## Time-sharing queue

PYQSS provides an implementation of the time-sharing queue, which is also commonly referred to as Processor sharing.

>Processor sharing or egalitarian processor sharing is a service policy where the customers, clients or jobs are all served simultaneously, each receiving an equal fraction of the service capacity available. In such a system all jobs start service immediately (there is no queueing).
>*Source Wikipedia*: `https://en.wikipedia.org/wiki/Processor_sharing`

Operational principles of the time-sharing queue:
* Quantum: The processing time for each customer is divided into fixed-size chunks called quanta.
* Allocation: The processor is allocated to each customer for one quantum at a time in a circular fashion.
* Preemption: If a customer's quantum ends while being served, the processor is preempted and assigned to the next customer in the queue based on the round-robin principle.
* Last portion: The final portion of a customer's processing time may be less than a full quantum.
* New customer arrival: New customers join the queue and wait until the current customer's service finishes or a quantum ends, whichever comes first. This means their waiting time can be less than a quantum.


Let’s explore how to utilize the time-sharing queue in a system. For this illustration, we’ll consider the same system as in the first sample, but instead of the M/M/1 queue, we’ll replace it with the time-sharing queue.

```python
from pyqsys.node.pqs_timeshare_queue import ps_queue

mu_rate = 4

service_param = {"scale": 1/mu_rate, "seed": 23456}

q1 = ps_queue ("QUEUE1",
                server_capacity = 1,
                service_process=distribution.M,
                distribution_param=service_param,
                quantum_t = 1/10,
                stat_indicator= True)
```

A new paramter "quantum" specifies the portion of time allocated for the service.

> note:
>* By default, the service discipline is set to Processor Sharing (PS). 
>* Additionally, as an extension, the server_capacity can be configured to accommodate more than one server. 

By utilizing a plotting tool, we can delve into the simulation metrics and generate informative graphs. These visual representations help us analyze trends, patterns, and performance metrics effectively.

![](./Images/Time_shering_queue.png)
