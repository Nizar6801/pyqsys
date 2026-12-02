import os

from pyqsys.plot import plot_running_averages, save_csv
from pyqsys.node.pqs_generator import generator
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system

# for test only


# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


if __name__ == '__main__':

    # Instantiate a simulator
    qs= queue_system()

    # M/M/1 queue parameters
    lambda_rate = 2
    mu_rate = 4
    waiting_room_capacity= 3

    # Instantiate a generator
    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1", distribution.M,distribution_param=arrival_param)

    # Instantiate a queue    
    service_param = {"scale": 1/mu_rate, "seed": 23456}
    q1 = queue("QUEUE1", 
               waiting_room_capacity = waiting_room_capacity,
               server_capacity = 1,
               service_process= distribution.M,
               distribution_param=service_param,
               stat_indicator= True)

    # Add the generator to the system
    qs.add_generator(source, q1)

    # Add the queue to the system    
    qs.add_queue(q1)

    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)

  # Get the simulation data

    # Save the simulation data as a CSV file
    save_csv(q1, os.path.join(DATA_DIR, "05_limited_waiting_room"))

    # Plot a Graphe
    title = r'$M/M/1\ \ queue\ \ with\ \ limited\ \ waiting\ \ room\ \ (\lambda=$'+ str(lambda_rate) + r'$,\  \mu=$' +str(mu_rate) + ')'
    plot_running_averages(q1, title, show=True)


 