# pyqsys Samples

## M/M/1 queue

:::mermaid
flowchart LR
    A(Generator) --> B(MM1 Queue)
    B --> C( )
:::


```python
from pqs_generator import generator
from pqs_queue import queue
from pqs_queue_system import queue_system

if __name__ == '__main__':

    # Create a simulator
    qs= queue_system()

    # M/M/1 queue parameters
    lambda_rate = 4
    mu_rate = 2

    # Create a generator
    arrival_param = {"scale": 1/mu_rate, "seed": 12347}
    source = generator("GEN1","M",distribution_param=arrival_param)

    # Create a queue
    service_param = {"scale": 1/lambda_rate, "seed": 23456}
    q1 = queue("QUEUE1",
               server_capacity = 1,
               service_process="M",
               distribution_param=service_param,
               service_dicipline= "FIFO",
               stat_indicator= True )

    # Add the generator to the system
    qs.add_generator(source, q1)

    # Add the queue to the system
    qs.add_queue(q1)

    # Run the simulation - 50000 customers will be generator
    # before the simulation stops
    qs.run(50000)

    # Get the simulation data
    Shape1, Shape2 = q1.get_metrics()
```

To exploit the data recovered we can for example plot the average number of customers and the mean time spent by the customer.

```python

from matplotlib import pyplot as plt 
from matplotlib import ticker as tik 
import  numpy as np

...

   np.savetxt('MM1_metrics.csv', Shape1[1:], fmt='%f', delimiter=',')
    np.savetxt('MM1_metrics_time.csv', Shape2[1:], fmt='%f', delimiter=',')

    shape1_indice = 6
    shape2_indice = 4

    x1= np.array(Shape1[1:])[:,0]
    y1= np.array(Shape1[1:])[:,shape1_indice]  

    x2= np.array(Shape2[1:])[:,0]
    y2= np.array(Shape2[1:])[:,shape2_indice]  

    fig, ax = plt.subplots(figsize=(3,2), constrained_layout=True)

    color = "tab:red"
    ax.plot(x1,y1,  color =color)

    ax.set_xlabel("Time")
    ax.set_ylabel(Shape1[0][shape1_indice], color =color)

    color = "tab:blue"
    ax2 = ax.twinx()
    ax2.plot(x2,y2,  color =color)
    ax2.set_ylabel(Shape2[0][shape2_indice], color =color)

    ax.set_title("M/M/1 queue (l="+ str(lambda_rate) +", m="+str(mu_rate) + ")")
    plt.show()


```

![](/Documentation/Images/sample1.png)