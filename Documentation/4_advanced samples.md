# PYQSYS concepts

We are going to expose how to use the advencet featurs of PYQSYS API. These features will empower us to create sophisticated queuing networks.

- [PYQSYS concepts](#pyqsys-concepts)
  - [Tandem queues model](#tandem-queues-model)
    - [Step 1 -- Create the model](#step-1----create-the-model)
    - [Step 2 -- Run the simulation](#step-2----run-the-simulation)
    - [Step 3 -- Exploit the simulation result](#step-3----exploit-the-simulation-result)
  - [Flow dispatcher](#flow-dispatcher)
    - [Step 1 -- Create the model](#step-1----create-the-model-1)
    - [Step 2 -- Run the simulation](#step-2----run-the-simulation-1)
    - [Step 3 -- Exploit the simulation result](#step-3----exploit-the-simulation-result-1)
  - [Jackson network](#jackson-network)
    - [Step 1 -- Create the model](#step-1----create-the-model-2)
    - [Step 2 -- Run the simulation](#step-2----run-the-simulation-2)
    - [Step 3 -- Exploit the simulation result](#step-3----exploit-the-simulation-result-2)
  - [Closed queue network](#closed-queue-network)
    - [Step 1 -- Create the model](#step-1----create-the-model-3)
    - [Step 2 -- Run the simulation](#step-2----run-the-simulation-3)
    - [Step 3 -- Exploit the simulation result](#step-3----exploit-the-simulation-result-3)
  - [Sub-network](#sub-network)
    - [Step 1 -- Create the propriety queue](#step-1----create-the-propriety-queue)
    - [Step 2 -- Use the proprietary queue](#step-2----use-the-proprietary-queue)
    - [Step 3 -- Exploit the simulation result](#step-3----exploit-the-simulation-result-4)


## Tandem queues model
Let’s explore simulating a queueing network with five identical M/M/1 queues in tandem.

The model looks like this:
```mermaid
flowchart LR
        Node_0(GEN1)--> Node_1(SECTION_1)
        Node_1(SECTION_1)--> Node_2(QUEUE_0)
        Node_2(QUEUE_0)--> Node_3(QUEUE_1)
        Node_3(QUEUE_1)--> Node_4(QUEUE_2)
        Node_4(QUEUE_2)--> Node_5(QUEUE_3)
        Node_5(QUEUE_3)--> Node_6(QUEUE_4)
        Node_6(QUEUE_4)--> Node_7(SECTION_1 End)
        Node_7(SECTION_1 End)--> End( )
```

In the network graph, the five queues are enclosed by two nodes: *SECTION_1* and *SECTION_1* End. These nodes represent a section_edge object, which provides simulation metrics for the portion of the network situated between these two endpoints.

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

* Following that step, we proceed to create a network section.

```python
from pyqsys.node.pqs_nt_section_edge import section_edge

# Instantiate a section
section = section_edge("SECTION_1", True)
```

> Note:  
> * The Section Name: In this example, we use the name **SECTION_1** to identify a specific portion of the network.
> * The Metrics Flag: When set to True, the section_edge object collects simulation metrics for the defined section.


* Next we create the 5 *queue* objects

```python
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_discipline import discipline

mu_rate = 4
queue_number = 5

# Instantiate the queues
queues= [None] * queue_number
for i in range(0, len(queues)):
    queues[i] = queue("QUEUE_"+str(i),
                      server_capacity = 1, 
                      service_process=distribution.M ,
                      distribution_param = {"scale": 1/lambda_rate},
                      service_dicipline = discipline.FIFO,
                      stat_indicator= None)
```
> Note:
> * In the *distribution_param*, the *seed* parameter is not set. As a result, the service time of each queue remains independent, allowing for more realistic variations.
> * The *stat_indicator* is set to None, indicating that queue metrics will not be collected during the simulation.


* To finalize the model creation, we must add all the nodes to the queue_system that has already been instantiated. This step ensures that the entire network is properly configured and ready for simulation.


```python
# Add the generator to the system
qs.add_generator(source, section)

# Add tandem queues to the system 
for i in range(0, len(queues)): 
    if i < len(queues) -1:       
        qs.add_queue(queues[i],queues[i+1] )
    else:
        qs.add_queue(queues[i],section )
# Add the section to the system     
qs.add_section_edge(section, [queues[0], None])
```

Let’s discuss the add_section_edge() method and its parameters:

* The section_edge node to add.
* A node list containing two items:
  * The first item indicates the entry node of the section.
  * The second item indicates the destination node of the customer once they leave the network section.

In our case, since the section serves as the last node of the system, the second item is set to None. 

### Step 2 -- Run the simulation
With all the components in place, it’s time to execute the simulation.

```python
# Run the simulation - 50000 customers will be generated and pushed in the system
# before the simulation stops
qs.run(50000) 
```
To initiate the simulation, we invoke the *run()* method with a single parameter: the number of customers to be generated before the simulation concludes.

### Step 3 -- Exploit the simulation result 
To retrieve the simulation metrics, we can call the *get_metrics()* method of the *section_edge* node. This will provide valuable insights into the performance and behavior of the network section. 

```python
# Get the simulation data
 Shape1, Shape2 = section.get_metrics()
```
This method returns 2 shapes:  
  * The first shape gives the customer number metrics:
  
    | Data | Basic metrics | Full metrics |
    | -----| --------------| --------- |
    |Time | X | X |
    |Delta-time | X | X |
    |customers in system | X | X |
    |Average customer number in system |  | X |

  * The second shape gives the time metrics:
  
    | Data | Basic metrics | Full metrics |
    | -----| --------------| --------- |
    |Time| X | X |
    |Time in system| X | X |
    |Mean time in system| | X |


Let’s delve into the key metrics of the queue network using **matplotlib**. The graph below illustrates the relevant information.

![](./Images/tendem_queues_figure1.png)

## Flow dispatcher

As highlighted in the overview, queue nodes typically have a single destination parameter. However, to construct intricate queue networks, we often encounter scenarios where customers, upon completing service at a queue, must choose between multiple destination nodes based on transition probabilities. This is where the Flow Dispatcher node in **PYQSYS** comes into play.

Key Features of the Flow Dispatcher:
  * Dynamic Routing: The Flow Dispatcher enables dynamic routing decisions for customers leaving a queue. Instead of a fixed destination, customers can select from multiple options.
  * Transition Probabilities: Based on predefined probabilities, the Flow Dispatcher determines the next node for each customer. These probabilities guide the customer’s choice.
  * Complex Networks: By incorporating the Flow Dispatcher, we can create complex queue networks with flexible routing paths.

Let’s explore how to use the Flow Dispatcher in a practical example. We’ll take the following model to illustrate its functionality.

```mermaid
flowchart LR
        Node_0(GEN1)--> Node_1(SECTION_1)
        Node_1(SECTION_1)--> Node_2(split)
        Node_2(split)--0.5--> Node_3(QUEUE1)
        Node_3(QUEUE1)--> Node_6(SECTION_1 End)
        Node_2(split)--0.5--> Node_5(QUEUE2)
        Node_5(QUEUE2)--> Node_6(SECTION_1 End)
        Node_6(SECTION_1 End)--> End( )
```


### Step 1 -- Create the model 
* To set up this system, we begin by creating an instance of a **queue_system**.
* 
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

* Next, we create a network section.

```python
from pyqsys.node.pqs_nt_section_edge import section_edge

# Instantiate a section
section = section_edge("SECTION_1", True)
```

* Next, we create the 2 *queue* objects.

```python
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_discipline import discipline

mu_rate = 4

# Instantiate a queue 1
service_param_1 = {"scale": 1/mu_rate, "seed": 23456}
q1 = queue("QUEUE1",
            server_capacity = 1,
            service_process=distribution.M,
            distribution_param=service_param_1,
            stat_indicator= None)

# Instantiate a queue 2
service_param_2 = {"scale": 1/mu_rate, "seed": 54867}
q2 = queue("QUEUE2",
            server_capacity = 1,
            service_process=distribution.M,
            distribution_param=service_param_2,
            stat_indicator= None)

```
> Note:
> * *seed* Parameters: By setting different seeds for each queue, we ensure that the service time of each queue remains independent. This variation adds realism to the simulation, as real-world systems often exhibit diverse service times.
> * *stat_indicator*: The stat_indicator being set to None means that queue metrics will not be collected during the simulation.


* Next, we create the flow_dispatcher

```python
from pyqsys.node.pqs_flow_splitter import flow_splitter

# Instantiate a splitter     
split = flow_splitter("split",[0.5, 0.5])
```

> Note:  
> Let’s discuss the *flow_splitter* object and its parameters:
> * *name**: In this example, we’ll name it split. This identifier allows us to refer to the flow splitter within our model.
> * Transition Probability List: The list contains probabilities for routing to different nodes. Specifically, the i-th item in the list represents the probability of routing to the i-th node.
> * *seed* (optional): the seed of the routing choices, like the *seed* of generators and queues. With the same seed, a run makes the same routing choices. Without it (*None*), the routing differs from run to run.



* To finalize the setup, we must incorporate the nodes into the system. 

```python
# add the nodes to the system
qs.add_generator(source, section)
qs.add_queue(q1, section )
qs.add_queue(q2, section )
qs.add_flow_splitter(split,[q1, q2])
qs.add_section_edge(section, [split, None])
```
> Note:
> Let’s delve into the details of the *add_flow_splitter()* method and its parameters:
> * The Flow Splitter Object: We provide the *flow_splitter* object that we want to add to our model.
> * The Destination Node List: This list must contain the same number of items as the probability list provided during the instantiation of the *flow_splitter* object. Each item in this list corresponds to a destination node. The order of nodes in this list should match the order of probabilities specified earlier.


### Step 2 -- Run the simulation
With all the components in place, it’s time to execute the simulation.

```python
# Run the simulation - 50000 customers will be generated and pushed in the system
# before the simulation stops
qs.run(50000) 
```
To initiate the simulation, we invoke the *run()* method with a single parameter: the number of customers to be generated before the simulation concludes.

### Step 3 -- Exploit the simulation result 
To retrieve the simulation metrics, we can call the *get_metrics()* method of the *section_edge* node. This will provide valuable insights into the performance and behavior of the network section. 

```python
# Get the simulation data
 Shape1, Shape2 = section.get_metrics()
```

Let’s delve into the key metrics of tour system by using **matplotlib**. The graph below illustrates the relevant information.

![](./Images/flow_dispatcher_figure1.png)

## Jackson network
As defined in the [Wikipedia](`https://en.wikipedia.org/wiki/Jackson_network`)
A Jackson network consists of a number of nodes, where each node represents a queue in which the service rate can be both node-dependent (different nodes have different service rates) and state-dependent (service rates change depending on queue lengths). Jobs travel among the nodes following a fixed routing matrix. All jobs at each node belong to a single "class" and jobs follow the same service-time distribution and the same routing mechanism. Consequently, there is no notion of priority in serving the jobs: all jobs at each node are served on a first-come, first-served basis.

Let's dive into simulating a Jackson Network using PYQSYS!

```mermaid
flowchart LR
        Node_0(GEN1)--0.125--> Node_1(QUEUE1)
        Node_1(QUEUE1) --0.1--> Node_5( )
        Node_2(QUEUE2) --0.6--> Node_6( )
        Node_1(QUEUE1) --0.6--> Node_2(QUEUE2)
        Node_2(QUEUE2) --0.3--> Node_3(QUEUE3)
        Node_3(QUEUE3) --0.2--> Node_4( )
        Node_0(GEN1)--0.5  --> Node_2(QUEUE2)
        Node_0(GEN1)--0.375--> Node_3(QUEUE3)
        Node_2(QUEUE2) --0.1--> Node_1(QUEUE1)
        Node_3(QUEUE3) --0.4--> Node_2(QUEUE2)
        Node_1(QUEUE1) --0.3--> Node_3(QUEUE3 )
        Node_3(QUEUE3) --0.4--> Node_1(QUEUE1)


```


As axplained in the previos sample, PYQSYS queues only allow for a single destination. To route the outgoing flow to multiple nodes, we'll need to use a *split_flow* node. Additionally, to measure the overall network's performance, we can incorporate *section_edge* nodes.

In PYQSYS we can model this network as follow:

```mermaid
flowchart LR
        Node_0(GEN1)--> Node_1(SECTION_1)
        Node_1(SECTION_1)--> Node_2(split0)
        Node_2(split0)--0.125--> Node_3(QUEUE1)
        Node_3(QUEUE1)--> Node_4(split1)
        Node_4(split1)--0.6--> Node_5(QUEUE2)
        Node_5(QUEUE2)--> Node_6(split2)
        Node_6(split2)--0.1--> Node_3(QUEUE1)
        Node_6(split2)--0.3--> Node_8(QUEUE3)
        Node_8(QUEUE3)--> Node_9(split3)
        Node_9(split3)--0.4--> Node_3(QUEUE1)
        Node_9(split3)--0.4--> Node_5(QUEUE2)
        Node_9(split3)--0.2--> Node_17(SECTION_1 End)
        Node_6(split2)--0.6--> Node_17(SECTION_1 End)
        Node_4(split1)--0.3--> Node_8(QUEUE3)
        Node_4(split1)--0.1--> Node_17(SECTION_1 End)
        Node_2(split0)--0.5--> Node_5(QUEUE2)
        Node_2(split0)--0.375--> Node_8(QUEUE3)
        Node_17(SECTION_1 End)--> End( )
```


### Step 1 -- Create the model 

* To set up this system, we begin by creating an instance of a **queue_system**.
* 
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

* Next, we create a network section.
* 
```python
from pyqsys.node.pqs_nt_section_edge import section_edge

# Instantiate a section
section = section_edge("SECTION_1", True)
```

> Note:  
> * The Section Name: In this example, we use the name **SECTION_1** to identify a specific portion of the network.
> * The Metrics Flag: When set to True, the section_edge object collects simulation metrics for the defined section.


* Next, we create the 3 *queue* objects

```python
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_discipline import discipline

# Instantiate a queue add it to the system 
service_param1 = {"scale": 1/10, "seed": 23456}
q1 = queue("QUEUE1",
            server_capacity = 1,
            service_process=distribution.M,
            distribution_param=service_param1,
            stat_indicator= False)

# Instantiate a queue add it to the system 
service_param2 = {"scale": 1/10, "seed": 32417}
q2 = queue("QUEUE2",
            server_capacity = 2,
            service_process=distribution.M,
            distribution_param=service_param2,
            stat_indicator= False)

# Instantiate a queue add it to the system 
service_param3 = {"scale": 1/10, "seed": 65489}
q3 = queue("QUEUE3",
            server_capacity = 1,
            service_process=distribution.M,
            distribution_param=service_param3,
            stat_indicator= False)

```
> Note:
> * In the *distribution_param*, the *seed* parameter is not set. As a result, the service time of each queue remains independent, allowing for more realistic variations.
> * The *stat_indicator* is set to None, indicating that queue metrics will not be collected during the simulation.

* Next, we create the flow_splitter objects

```python
from pyqsys.node.pqs_flow_splitter import flow_splitter

# Instantiate a splitters     
split1 = flow_splitter("split1",[0.6,0.3,0.1])
split2 = flow_splitter("split2",[0.1,0.3,0.6])
split3 = flow_splitter("split3",[0.4,0.4,0.2])  
```

> Note:  
> Let’s discuss the *flow_splitter* object and its parameters:
> * *name**: In this example, we’ll name it split. This identifier allows us to refer to the flow splitter within our model.
> * Transition Probability List: The list contains probabilities for routing to different nodes. Specifically, the i-th item in the list represents the probability of routing to the i-th node.

* Also, we need to create the the spliter behand the generator.
```python
# Instantiate and add the splitter 0
split0 = flow_splitter("split0",[1/8,4/8,3/8]) 
```

* To finalize the setup, we must incorporate the nodes into the system. 

```python
# add the nodes to the system
qs.add_generator(source, section)

# Add the queues
qs.add_queue(q1,split1 )
qs.add_queue(q2,split2 )
qs.add_queue(q3,split3 )

# add the splitter 0
qs.add_flow_splitter(split0,[q1, q2, q3])

# Add a sqction
qs.add_section_edge(section, [split0, None])

# Add splitters
split1 = flow_splitter("split1",[0.6,0.3,0.1])
split2 = flow_splitter("split2",[0.1,0.3,0.6])
split3 = flow_splitter("split3",[0.4,0.4,0.2])   
```

### Step 2 -- Run the simulation
With all the components in place, it’s time to execute the simulation.

```python
# Run the simulation - 50000 customers will be generated and pushed in the system
# before the simulation stops
qs.run(50000) 
```
To initiate the simulation, we invoke the *run()* method with a single parameter: the number of customers to be generated before the simulation concludes.


### Step 3 -- Exploit the simulation result 
To retrieve the simulation metrics, we can call the *get_metrics()* method of the *section_edge* node. This will provide valuable insights into the performance and behavior of the network section.

```python
# Get the simulation data
 Shape1, Shape2 = section.get_metrics()
```

Let’s delve into the key metrics of tour system by using **matplotlib**. The graph below illustrates the relevant information.

![](./Images/jakson_qnt.png)

 
 ## Closed queue network

Closed Queueing Networks: A System with Fixed Customers

A closed queueing network, also known as a Gordon-Newell network, operates differently from a Jackson network. Unlike Jackson networks with external arrivals and departures, closed networks have a fixed number of customers that circulate within the system.

Here's what sets closed networks apart:

* **No entry or exit**: Customers neither enter nor leave the system during simulation.
* **Initial placement**: A predetermined number of customers are initially distributed randomly across the network's queues.
* **Customer movement**: Upon completing service at one queue, a customer moves to another queue based on a predefined transition probability. This probability dictates the next queue in the customer's journey.
* **Missing generator node**: Unlike Jackson networks, closed networks don't require a customer generator node.

To illustrate the simulation process for closed queueing networks using **PYQSYS**, consider this example

```mermaid
flowchart LR
        Node_0(split1)--0.6--> Node_1(QUEUE2)
        Node_1(QUEUE2)--> Node_2(split2)
        Node_2(split2)--0.4--> Node_3(QUEUE1)
        Node_3(QUEUE1)--> Node_0(split1)
        Node_2(split2)--0.6--> Node_5(QUEUE3)
        Node_5(QUEUE3)--> Node_6(split3)
        Node_6(split3)--0.5--> Node_3(QUEUE1)
        Node_6(split3)--0.5--> Node_1(QUEUE2)
        Node_0(split1)--0.4--> Node_5(QUEUE3)
```

### Step 1 -- Create the model 

* To set up this system, we begin by creating an instance of a **queue_system**.
* 
```python
from pyqsys.pqs_queue_system import queue_system

# Instantiate a queing system
qs= queue_system()
```

* Next we create the 3 *queue* objects

```python
    # Instantiate a queue 
    service_param1 = {"scale": 1/10, "seed": 23456}
    q1 = queue("QUEUE1",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param1,
               stat_indicator= True)

    # Instantiate a queue 
    service_param2 = {"scale": 1/10, "seed": 32417}
    q2 = queue("QUEUE2",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param2,
               stat_indicator= True)

    # Instantiate a queue 
    service_param3 = {"scale": 1/10, "seed": 65489}
    q3 = queue("QUEUE3",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param3,
               stat_indicator= True)
```

> Note:
> We enable metrics collection by setting *stat_indicator* to True, allowing us to gather performance metrics during the simulation.

* Next, we create the *flow_splitter* objects

```python

    # Instantiate the splitters
    split1 = flow_splitter("split1",[0.6,0.4])
    split2 = flow_splitter("split2",[0.4,0.6])
    split3 = flow_splitter("split3",[0.5,0.5])    
```

* To finalize the model creation, we must add all the nodes to the queue_system that has already been instantiated. This step ensures that the entire network is properly configured and ready for simulation.

```python
    # Add the queues
    qs.add_queue(q1,split1 )
    qs.add_queue(q2,split2 )
    qs.add_queue(q3,split3 )

    # add the spliter 
    qs.add_flow_splitter(split1,[q2, q3])
    qs.add_flow_splitter(split2,[q1, q3])
    qs.add_flow_splitter(split3,[q1, q2])
```

### Step 2 -- Run the simulation
With all the components in place, it’s time to execute the simulation.

```python
# Run the simulation - 50000 customers will be generated and pushed in the system
# before the simulation stops
qs.run(50000) 
qs.run_CQN(100, 2500.)
```
To initiate a closed queueing network simulation, we call the run_CQN() method with two arguments:
* Initial Customers: This parameter specifies the starting number of customers present within the system.
* Simulation Time: This parameter defines the duration for which the simulation will run.


### Step 3 -- Exploit the simulation result 
The primary purpose of simulating a closed queueing network is to understand the distribution of customers across the various queues after the system reaches a stable state (convergence). In PYQSYS, we can retrieve these crucial performance metrics using the *get_metrics()* method.

```python
# Get the simulation data
Shape11, Shape12 = q1.get_metrics()
Shape21, Shape22 = q2.get_metrics()
Shape31, Shape32 = q3.get_metrics()
```

Let’s delve into the key metrics of the queue network using **matplotlib**. The graph below 
![](./Images/closed_qnt.png)

 ## Sub-network

**PYQSYS** simplifies the development of intricate queuing networks. It accomplishes this by providing building blocks: standard queues that can be combined to create custom queues with specific properties. These custom queues, also known as proprietary queues, can then be effortlessly combined to construct larger and more complex networks.

Ready to get started? Let's dive into a step-by-step guide on crafting and using proprietary queues...

### Step 1 -- Create the propriety queue

* Instantiate a New Class from sub_network:  
To create a proprietary queue, start by subclassing the **sub_network** class. (Subclassing implies inheritance)

* Add the Required Methods:  
Within our new class, define two essential methods:  
  * **__init__**: This method acts as the foundation for our proprietary queue. Here, we'll construct the standard queues that will be combined to form our custom queue.

  * **get_metrics**: This method plays a vital role in retrieving performance data or relevant metrics specific to our proprietary queue.


* Implementation of the **__init__** Method:  
  In the **__init__** method, we instantiate and configure the standard queues that will form our proprietary queue. These queues should align with the desired properties we need to get.

> Note:
> Remember that we don’t need to explicitly instantiate the overall **queue_system**. The **sub_network** class will handle this for us. Our responsibility is to add the queues we have instantiated into the **sub_network.

* Implementation of **get_metrics** :
the implementation of the get_metrics method for our proprietary queue within the PQSYS framework:

  - Using Standard Queues’ get_metrics:  
Leverage the get_metrics method provided by the individual standard queues that compose our proprietary queue.  

Each standard queue will have its own set of metrics.  
Aggregate or analyze these metrics to gain insights into our proprietary queue’s performance.
  - “Section Edge” Node for Proprietary Queue Metrics:  

Alternatively, consider using a specialized node called the ** “section edge” **.  
It allows us to retrieve specific metrics related to our proprietary queue without directly accessing each metric of the internal queues.

By querying the “section edge,” we gain access to pertinent metrics related to the queue network that forms our proprietary queue.

```python
class my_station(sub_network):
    def __init__(self,name):
        super(my_station, self).__init__(name)
        mu_rate = 4

        service_param = {"scale": 1/mu_rate, "seed": 23456}
        self.q1 = queue("QUEUE1",
               server_capacity = 1,
               service_process= distribution.M,
               distribution_param=service_param,
               service_dicipline= discipline.FIFO,
               stat_indicator= True )
        
        # add a queue to th subnet
        self.add_queue(self.q1)

    def get_metrics(self):
        return self.q1.get_metrics()
```
### Step 2 -- Use the proprietary queue

To incorporate our proprietary queue into the larger queue network, use the dedicated method called **add_sub_network**.  
This method allows us to seamlessly integrate our proprietary queue with other nodes in the network.  
It takes two parameters:  
  * The queue to add: This refers to our proprietary queue.  
  * The destination node: If our proprietary queue is the last node in the network, we can omit specifying a destination.  

```python
qs= queue_system() 

lambda_rate = 2

arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
source = generator("GEN1",distribution.M,distribution_param=arrival_param)

station1 = my_station("station1")
station2 = my_station("station2")
station3 = my_station("station3")

# add a generator to the system     
qs.add_generator(source, station1)

# add the station to system
qs.add_sub_network (station1, station2 )
qs.add_sub_network (station2, station3)
qs.add_sub_network (station3)

qs.run(50000)

# Get the metrics of the 1st Station
Shape1, Shape2 = station1.get_metrics()

# Save the simulation data as a CSV file
save_csv("10b_sub_network_stations",Shape1, Shape2)


# Plot a Graphe
title = r'Sub network Sample'
plot_data (title, Shape1, Shape2)
```

### Step 3 -- Exploit the simulation result 
We can get this kind of graph by using a plotting tool.
![](./Images/sub_network.png)
