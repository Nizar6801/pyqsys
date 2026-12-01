import os
# for plotting
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system

from pyqsys.utilities.pqs_mermaind_diagram import draw_network

# for simulation
from matplotlib import pyplot as plt 
from matplotlib import ticker as tik 
import  numpy as np

def plot_data (title, shape_numbers, shape_times):
    shape1_indice = 3  # index of the column "average number of customers in system"
    shape2_indice = 2  # index of the column "mean time in system"

    x1= np.array(shape_numbers[1:])[:,0]
    y1= np.array(shape_numbers[1:])[:,shape1_indice]  

    x2= np.array(shape_times[1:])[:,0]
    y2= np.array(shape_times[1:])[:,shape2_indice]  

    plt.figure()
    plt.suptitle(title)
    plt.subplot(211)
    color = "tab:blue"
    plt.plot(x1,y1,  color =color)
    plt.xlim(0,)
    plt.title(Shape1[0][shape1_indice], color =color)
    plt.ylabel ("Number of customers")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplot(212)
    color = "tab:red"
    plt.plot(x2,y2,  color =color)
    plt.xlim(0,)
    plt.title(Shape2[0][shape2_indice], color =color)
    plt.ylabel ("Time (in unit of time)")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplots_adjust(top=0.9, bottom=0.08, left=0.10, right=0.95, hspace=0.40)

    plt.show()        

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")

def save_csv(name,shape_numbers, shape_times):
    np.savetxt(DATA_DIR+name+'_metrics.csv', shape_numbers[1:], fmt='%f', delimiter=',')
    np.savetxt(DATA_DIR+name+'_metrics_time.csv', shape_times[1:], fmt='%f', delimiter=',')



if __name__ == '__main__':

    # Instantiate a simulator
    qs= queue_system()

    # M/M/1 queue parameters
    lambda_rate = 3
    mu_rate = 4

    queue_number = 5

    # Instantiate a section
    section = section_edge("SECTION_1", True)

   # Instantiate a generator   
    arrival_param = {"scale": 1/2, "seed": 12347}
    source = generator("GEN1",distribution.M,distribution_param=arrival_param)

    # Instantiate 100 queues
    queues= [None] * queue_number
    service_param = [None] * queue_number
    for i in range(0, len(queues)):
        # service_param[i] = {"scale": 1/lambda_rate}
        queues[i] = queue("QUEUE_"+str(i),
                          server_capacity = 1, 
                          service_process=distribution.M ,
                          distribution_param = {"scale": 1/lambda_rate},
                          stat_indicator= None)
    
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

    #Draw the network
    draw_network(qs.queue_network.queue_network)

    # Run the simulation - 5000 customers will be generated
    # before the simulation stops
    qs.run(50000)

    Shape1, Shape2 = section.get_metrics()

    # Save the simulation data as a CSV file
    save_csv("04_tandem_queues",Shape1, Shape2)

    # Plot a Graphe
    title = str(queue_number)+' M/M/1 queues configured in tandem'
    plot_data (title, Shape1, Shape2)


 