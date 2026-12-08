import os

from pyqsys.plot import plot_running_averages, save_csv
# for simulation
from pyqsys.node.pqs_generator import Generator, Distribution
from pyqsys.node.pqs_queue import Queue
from pyqsys.pqs_queue_system import QueueSystem
from pyqsys.pqs_discipline import Discipline

from pyqsys.utilities.pqs_mermaind_diagram import draw_network


# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


if __name__ == '__main__':

    # Instantiate a simulator
    qs= QueueSystem()

    lambda_rate = 2
    mu_rate = 4

    # Instantiate a generator
    #arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = Generator("GEN1",Distribution.M ,distribution_param=arrival_param)

    # Instantiate a queue
    service_param = {"scale": 1/mu_rate, "seed": 23456}
    q1 = Queue("QUEUE1",
                server_capacity = 1,
                waiting_room_capacity=  3,
                service_process = Distribution.M,
                distribution_param = service_param,
                service_discipline= Discipline.FIFO,
                stat_indicator= True )

    # Add the generator to the system
    qs.add_generator(source, q1)

    # Add the queue to the system
    qs.add_queue(q1)

    # Draw the system diagram
    # draw_network(qs.queue_network.queue_network)

    # Run the simulation - 50000 customers will be generated
    # before the simulation stopsact
    qs.run(50000)

    # Get the simulation data


    # Save the simulation data as a CSV file - 
    save_csv(q1, os.path.join(DATA_DIR, "01b_mm1k_queue"))

    # Plot a Graphe
    title = r'$M/M/1/4\ \ queue\ \ (\lambda=$'+ str(lambda_rate) + r'$,\  \mu=$' +str(mu_rate) + ')'
    plot_running_averages(q1, title, show=True)