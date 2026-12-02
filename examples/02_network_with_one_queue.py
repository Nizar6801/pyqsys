import os

from pyqsys.plot import plot_running_averages, save_csv
# for simulation
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system


# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


if __name__ == '__main__':

    #   < Generateur >----< Section start >----< Queue >----< Section end >----
    #   lambda = 2 , mui = 4  --> Ws = 1 (4-2) =0.5  , Ls = 2 /(4-2) = 1

    # Instantiate a simulator
    qs= queue_system()
    
    # M/M/1 queue parameters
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

    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)

    # Save the simulation data as a CSV file
    save_csv(section, os.path.join(DATA_DIR, "02_network_with_one_queue"))

    # Plot a Graphe
    title = r'A simple queue network with only one M/M/1 queue'
    plot_running_averages(section, title, show=True)


 