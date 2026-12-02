import os

from pyqsys.plot import plot_running_averages, save_csv
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_generator import generator
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system

from pyqsys.utilities.pqs_mermaind_diagram import draw_network

# for simulation

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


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


    # Save the simulation data as a CSV file
    save_csv(section, os.path.join(DATA_DIR, "04_tandem_queues"))

    # Plot a Graphe
    title = str(queue_number)+' M/M/1 queues configured in tandem'
    plot_running_averages(section, title, show=True)


 