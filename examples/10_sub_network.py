import os

from pyqsys.plot import plot_running_averages, save_csv
# for simulation
from pyqsys.node.pqs_generator import Generator, Distribution
from pyqsys.pqs_discipline import Discipline
from pyqsys.node.pqs_queue import Queue
from pyqsys.pqs_queue_system import QueueSystem
from pyqsys.node.pqs_sub_queue_network import SubNetwork

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


if __name__ == '__main__':

    # Instantiate a simulator
    qs= QueueSystem() 

    # create de subnet 
    station  = SubNetwork("STATION 1")

    # M/M/1 queue parameters
    lambda_rate = 4
    mu_rate = 2

    # Instantiate a generator
    arrival_param = {"scale": 1/mu_rate, "seed": 12347}
    source = Generator("GEN1",Distribution.M,distribution_param=arrival_param)

    # Instantiate a queue
    service_param = {"scale": 1/lambda_rate, "seed": 23456}
    q1 = Queue("QUEUE1",
               server_capacity = 1,
               service_process= Distribution.M,
               distribution_param=service_param,
               service_discipline= Discipline.FIFO, 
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