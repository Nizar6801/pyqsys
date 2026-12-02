import os

from pyqsys.plot import plot_running_averages, save_csv
# for simulation
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.pqs_discipline import discipline
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system
from pyqsys.node.pqs_sub_queue_network import sub_network

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


if __name__ == '__main__':

    # Instantiate a simulator
    qs= queue_system() 

    # create de subnet 
    station  = sub_network("STATION 1")

    # M/M/1 queue parameters
    lambda_rate = 4
    mu_rate = 2

    # Instantiate a generator
    arrival_param = {"scale": 1/mu_rate, "seed": 12347}
    source = generator("GEN1",distribution.M,distribution_param=arrival_param)

    # Instantiate a queue
    service_param = {"scale": 1/lambda_rate, "seed": 23456}
    q1 = queue("QUEUE1",
               server_capacity = 1,
               service_process= distribution.M,
               distribution_param=service_param,
               service_dicipline= discipline.FIFO, 
               stat_indicator= True )


    # add a generator to the system
    qs.add_generator(source, station)

    # add a queue to th subnet
    station.add_queue(q1)

    # add the station to system
    qs.add_sub_network(station)


    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)


    # Save the simulation data as a CSV file
    save_csv(q1, os.path.join(DATA_DIR, "10_sub_network"))

    # Plot a Graphe
    title = r'Sample of sub network usage'
    plot_running_averages(q1, title, show=True)