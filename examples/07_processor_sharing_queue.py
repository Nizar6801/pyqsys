import os

from pyqsys.plot import plot_running_averages, save_csv
# for simulation
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_timeshare_queue import ps_queue
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


if __name__ == '__main__':

    # Instantiate a simulator
    qs= queue_system()

    # M/M/1 queue parameters
    lambda_rate = 2
    mu_rate = 4

   # Instantiate a generator  
    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1",distribution.M,distribution_param=arrival_param)

    # Instantiate a queue
    service_param = {"scale": 1/mu_rate, "seed": 23456}
    q1 = ps_queue ("QUEUE1",
                   server_capacity = 1,
                   service_process=distribution.M,
                   distribution_param=service_param,
                   quantum = 1/10,
                   stat_indicator= True)

    # Add the generator to the system 
    qs.add_generator(source, q1)

    # Add the queue to the system 
    qs.add_ps_queue(q1)

    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)


      # Save the simulation data as a CSV file
    save_csv(q1, os.path.join(DATA_DIR, "07_processor_sharing_queue"))

    # Plot a Graphe
    title = r'M/M/1 queue with timeshare service'
    plot_running_averages(q1, title, show=True)

 