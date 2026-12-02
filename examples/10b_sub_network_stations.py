import os

from pyqsys.plot import plot_running_averages, save_csv
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system
from pyqsys.node.pqs_sub_queue_network import sub_network
from pyqsys.pqs_discipline import discipline

# for test only


# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")


class my_station(sub_network):
    def __init__(self,name):
        super(my_station, self).__init__(name)

        service_param = {"scale": 1/mu_rate, "seed": 23456}
        self.q1 = queue("QUEUE1",
               server_capacity = 1,
               service_process= distribution.M,
               distribution_param=service_param,
               service_dicipline= discipline.FIFO,   #BIFS
               stat_indicator= True )
        
        # add a queue to th subnet
        self.add_queue(self.q1)

    def get_metrics(self):
        return self.q1.get_metrics()


if __name__ == '__main__':

    qs= queue_system() 

    lambda_rate = 2
    mu_rate = 4

    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1",distribution.M,distribution_param=arrival_param)

    station1 = my_station("station1")
    station2 = my_station("station2")
    station3 = my_station("station3")

    # add a generator to the system     
    qs.add_generator(source, station1)

    # add the station to system
    qs.add_sub_network (station1, station2 )
    qs.add_sub_network (station2, station3)
    qs.add_sub_network (station3)

    qs.run(50000)


    # Save the simulation data as a CSV file
    save_csv(station1.q1, os.path.join(DATA_DIR, "10b_sub_network_stations"))


    # Plot a Graphe
    title = r'Sub network Sample'
    plot_running_averages(station1.q1, title, show=True)


 