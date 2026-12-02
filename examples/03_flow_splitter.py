import os

from pyqsys.plot import plot_running_averages, save_csv
# for simulation
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system


from pyqsys.utilities.pqs_mermaind_diagram import draw_network

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


if __name__ == '__main__':

    # Instantiate a simulator
    qs= queue_system()

    # M/M/1 queue parameters
    lambda_rate = 2
    mu_rate = 4

    # Instantiate a section
    section = section_edge("SECTION_1", True)

    # Instantiate a generator 
    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1",distribution.M,distribution_param=arrival_param)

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

   # Instantiate a splitter     
    split = flow_splitter("split",[0.5, 0.5])

    # add the nodes to the system
    qs.add_generator(source, section)
    qs.add_queue(q1, section )
    qs.add_queue(q2, section )
    qs.add_flow_splitter(split,[q1, q2])
    qs.add_section_edge(section, [split, None])

    #Draw the network
    draw_network(qs.queue_network.queue_network)


    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)


    # Save the simulation data as a CSV file
    save_csv(section, os.path.join(DATA_DIR, "03_flow_splitter"))

    # Plot a Graphe
    title = r'A simple queue network with a splitter and two M/M/1 queues'
    plot_running_averages(section, title, show=True)

 