# About PYQSYS
**PYQSYS** is a Python API for simulating queuing systems:

* **Theoretical Alignment**: **PYQSYS** closely aligns with queueing theory by incorporating essential concepts such as [Kandell's notation](`https://en.wikipedia.org/wiki/Kendall%27s_notation`), [Jackson network](`https://en.wikipedia.org/wiki/Jackson_network`), [Gordon–Newell network](`https://en.wikipedia.org/wiki/Gordon%E2%80%93Newell_theorem`). These theoretical foundations enhance its accuracy and applicability.  
* **User-Friendly**: **PYQSYS** prioritizes ease of use. Simulating any queueing network involves just three straightforward steps: modeling the system, launching the simulation, and analyzing the collected data.  
* **Adaptability**: As systems evolve, so does **PYQSYS**. It simplifies the integration of new queue types, service distributions, and disciplines, ensuring flexibility and adaptability.

**PYQSYS** relies on a discrete-event simulation approach. In this framework:

  *   **Nodes** within the system have the capability to generate events and also handle them once they occur.  
  * A **scheduler** plays a crucial role by maintaining a list of pending events. It determines the “next-event” and effectively manages the virtual time of the system.  
   
This design allows **PYQSYS** to model and simulate queuing systems efficiently, capturing the dynamic behavior of events as they unfold in time.

---
## First Simulation 
Before diving into a detailed description of all that **PYQSYS** offers, let’s explore how to simulate an M/M/1 Queue.

> An M/M/1 queue represents the queue length in a system having a single server, where arrivals are determined by a Poisson process and job service times have an exponential distribution. The model name is written in Kendall's notation.   
> *Source Wikipedia*: `https://en.wikipedia.org/wiki/M/M/1_queue`  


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

* Following the setup, we create a **queue** characterized by the following components:

  * Buffer or Waiting Room: The queue has an unlimited number of places to accommodate waiting customers.  
  * Server: There is a single server responsible for serving customers.  
  * Service Time: The service time follows an Exponential distribution with a rate parameter of (&mu;).  


```python
from pyqsys.node.pqs_generator import generator, distribution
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

* To finalize the setup, we must incorporate the nodes into the system. 

```python
# Add the generator to the system
qs.add_generator(source, q1)

# Add the queue to the system
qs.add_queue(q1)
```

### Step 2 : Run the simulation
With all the components in place, it’s time to execute the simulation.

```python
# Run the simulation - 50000 customers will be generated and pushed in the system
# before the simulation stops
qs.run(50000)
```

### Step 3 -- Exploit the simulation result 
Let’s delve into the behavior of our M/M/1 queue and analyze key metrics, for example:

* Mean Customer Time in the System: This metric represents the average time a customer spends in the entire system, including both waiting time in the queue and service time by the server.  
* Mean Number of Customers: This metric provides insight into the average number of customers present in the system (both in the queue and being served) over a given period.  
By observing these metrics, we can evaluate the efficiency and performance of our M/M/1 queue

```python
# Get the simulation data
Shape1, Shape2 = q1.get_metrics()
```

Let’s delve into the key metrics of the M/M/1 queue using **matplotlib**. The graph below illustrates the relevant information.

![](./Images/introduction_fing1.png)

---
## Compatibility and Dependencies 

---
## Installation

