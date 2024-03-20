# PYQSYS Overview
- [PYQSYS Overview](#pyqsys-overview)
  - [PYQSYS Components](#pyqsys-components)
    - [Core components](#core-components)
    - [Node components](#node-components)
    - [Tools and extentions](#tools-and-extentions)
    - [Samples](#samples)
  - [PYQSYS Events management](#pyqsys-events-management)
    - [General case](#general-case)
    - [Special case of Sub\_network](#special-case-of-sub_network)
    - [Event structure](#event-structure)

## PYQSYS Components
As depicted in the figure below, **PYQSYS** offers a variety of components that are categorized into four distinct groups.

![PYQSYS Architecture](./Images/PYQSYS_components.png)

### Core components 

These components serve as the execution environment for any queueing system. Some of these components are not directly invoked in standard use.

* **scheduler**: Manages pending events and offers methods to add events and retrieve the next event for handling.
  
* **queue_network**: Responsible for maintaining a list of nodes within the network and managing their interactions. It provides methods to add nodes to the network and directs customers to the next node (or system exit) after leaving the current node.
  
* **queue_system**: The main class for usage. It combines calls to both the scheduler and queue network. Additionally, it provides methods to execute simulations and obtain results.
  
* **discipline**: Represents the supported disciplines in PYQSYS as an enum type.
  
* **distribution**: Offers random number generators for various distributions. It also includes an enum of the supported distribution types.






### Node components 
These components serve as the building blocks for constructing a queueing network. All of them inherit from the abstract class qn_abstract_object.

  * **generator**: Creates customers or jobs based on a specified distribution and injects them into the network. Multiple generators can be configured within the same network.

  > *Exception*:  
  > In a closed queueing network, where the number of customers remains constant throughout the > simulation, there is no need for a generator.

  * **queue**: Represents an elementary queue and can be customized with parameters such as waiting room size, number of servers, service discipline, and service distribution.
  
  > *Exception*:  
   The Processor Sharing discipline is not managed by this type of queue. **PYQSYS** provides a dedicated queue for Processor Sharing.

  * **ps_queue**: Specifically represents a *Processor Sharing* queue. It allows customization of waiting room size, number of servers, and service distribution.

  * **flow_splitter**: Distributes incoming customers to different nodes. The **flow_splitter** randomly selects a destination node (according to a uniform distribution). Transition probabilities from the **flow_splitter** to the destination nodes must be defined beforehand.
  
  * **section_edge**: Analyzes the performance of a specific part or section of the queue network, delimited by a starting and ending node. Metrics associated with this **section_edge** primarily include the number of customers and the time spent in the sections.
  
  * **sub_network** : Enables users to build a proprietary queue network and use it as a queue within another network.


### Tools and extentions

* **Mermaind graph** : **PYQSYS** generates a graph that represents the queue network. This can be called once all the nodes have been added to the network. The generated string can then be added to a Markdown (.md) file, as shown below:

```
:::mermaid  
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
:::
```

![PYQSYS Architecture](./Images/mermaind_graph.png)

* **pqs_lang** offers a declarative mode for constructing a network. With PYQSYS, you can load the string or a file containing the model description, and then build and execute the corresponding network.

*pqs model sample* :
```python
<My_section@section_edge>:
    id: 0
    name: "SECTION_1"
    stat_indicator: True

<My_generator@Generator>:
    id: 1
    name: "source"
    generation_process: "M"
    distribution_param: { "scale": 1/2, "seed" :12347} 

<My_queue@Queue>:
    id: 2
    name: "QUEUE1"
    server_capacity:1
    service_process: "M"
    distribution_param: { "scale": 1/4, "seed":23456}
    service_dicipline: "FIFO"
    stat_indicator: True

<Network>:
    My_generator:
        destination:0
    My_queue:
        destination:0
    My_section:
        destination: 2, None
```

*Equivalent python code*

```python
    lambda_rate = 2
    mu_rate = 4

    # Instantiate a section
    section = section_edge("SECTION_1", True)
   
   # Instantiate a generator   
    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1",distribution.M ,distribution_param=arrival_param)
    
    # Instantiate a queue
    service_param = {"scale": 1/mu_rate, "seed": 23456}
    q1 = queue("QUEUE1",
               server_capacity = 1, 
               service_process=distribution.M,
               distribution_param=service_param,
               stat_indicator= True)
    
    # Add the generator to the system 
    qs.add_generator(source, section) 

    # Add the queue to the system  
    qs.add_queue(q1,section )

    # Add the section to the system 
    qs.add_section_edge(section, [q1, None])
```
### Samples

## PYQSYS Events management

**PYQSYS** operates on a discrete-event simulation model, where event management plays a crucial role. 

While event handling is typically abstracted away for standard usage of PYQSYS, it becomes essential when adding new queues or components.

> Note:  
> When discussing events, we cannot overlook the **scheduler**. It’s crucial to recognize that there is only one **scheduler** within the entire system.




### General case

The diagram below illustrates the interaction between the **queue_system** and the network nodes.

![PYQSYS event management](./Images/PYQSYS%20event%20management.png)

* The **queue_system** raises the **EVENT_ENTER_QUEUE** event when a customer enters a node.

* During the customer’s journey within the node, additional events may be scheduled by the queue. These include:
  - **EVENT_START_PROC**: Triggered when the customer begins service.
  - **EVENT_END_PROC**: Occurs when the customer completes service.
  - **EVENT_REJECT_ENTER**: Raised if there is no available space in the waiting room.
  - **EVENT_QUANTUM_END**: Signifies the end of the service quantum allocated to the customer.

* Whenever an event is raised, the **queue_system** invokes the appropriate method of the corresponding node.

* The **send_to_next** function acts as a callback. It is invoked by the node when a customer leaves the current node and needs to be redirected to another node. Upon invocation, the queue system raises the **EVENT_ENTER_QUEUE** event for the next node in the sequence.


### Special case of Sub_network

The graph below illustrates how events are managed when a sub_network is utilized:

![PYQSYS event management](./Images/PYQSYS%20events%20management%20sub_queue.png)

* The **queue_system** treats the sub_network queue as a regular node.
* When an event occurs in the **sub_network** queue, it forwards the event to the nodes within the sub-network.

* The **sub_network** manages two types of events:
  - **EVENT_ENTER_QUEUE**: Raised when a customer enters the sub_network.
  - **EVENT_DISPATCH_SUB_NT**: Encapsulates all events raised by nodes within the **sub-network**.

* To schedule an event, internal nodes invoke the **schedule_event** method of the **sub_network**. The **sub_network** then wraps the event in an **EVENT_DISPATCH_SUB_NT** and sends it to the **queue_system**.
  
* The **sub_network**’s responsibility is to route the customer to the appropriate node within its domain.

* When a node needs to transfer the customer to another node, it calls the **send_to_next** method of the **sub_network**. The next node is determined based on the configuration of the **sub_network**’s internal queue_network.

* Finally, the **sub_network** invokes the **send_to_next** callback function of the **queue_system** to move the customer outside the **sub_network**.

### Event structure

An event consists of five elements, depicted in the figure below:

![PYQSYS event management](./Images/PYQSYS%20event%20std.png)
  - **Time**: Refers to the simulation time when the event is scheduled to occur.
  - **Type**: Represents the specific event type. The table below outlines the events handled by each node.
| Node Type | GENERATE | ENTER | START | QUANTUM | DISPATCH | END | REJECT |
| ------- | :------: | :-------: | :-------: | :------: |  :------: |:------: | :------: |
| generator | X | | | | | | |
| queue | |X |X | | |X |X | |
| section_edge | |X | | | | | |
| flow_spliter | |X | | | | | |
| ps_queue | |X |X |X | |X |  |
| sub_network | |X | | |X | | |

  - **Customer**: Indicates the customer associated with the event.
  - **Queue**: Specifies the destination queue for the event.
  - **Additional Data**: This element carries supplementary information. In the case of the sub_network, it stores details such as the original event type and the original queue.

The figure below illustrates how the event is transformed as it passes through the sub_queue network:

![PYQSYS event management](./Images/PYQSYS%20event%20SubNet.png)