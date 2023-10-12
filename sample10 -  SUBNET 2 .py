from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system
from pyqsys.node.pqs_sub_queue_network import sub_network
from pyqsys.pqs_discipline import discipline

# for test only

from matplotlib import pyplot as plt 
from matplotlib import ticker as tik 
import  numpy as np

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

    #   < Generateur >-----< queue1 >----
    #   lambda = 2 , mui = 4  --> Ws = 1 (4-2) =0.5  , Ls = 2 /(4-2) = 1

    qs= queue_system() 

    lambda_rate = 2
    mu_rate = 4

    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1",distribution.M,distribution_param=arrival_param)

    # service_param = {"scale": 1/lambda_rate, "seed": 23456}
    # q1 = queue("QUEUE1",
    #            server_capacity = 1,
    #            service_process="M",
    #            distribution_param=service_param,
    #            service_dicipline= "FIFO",   #BIFS
    #            stat_indicator= True )

    station1 = my_station("station1")
    station2 = my_station("station2")
    station3 = my_station("station3")

    # add a generator to the system     
    qs.add_generator(source, station1)

    # add the station to system
    qs.add_sub_net (station1, station2 )
    qs.add_sub_net (station2, station3)
    qs.add_sub_net (station3)

    qs.run(50000)

    Shape1, Shape2 = station1.get_metrics()

    np.savetxt('MM1_metrics.csv', Shape1[1:], fmt='%f', delimiter=',')
    np.savetxt('MM1_metrics_time.csv', Shape2[1:], fmt='%f', delimiter=',')

    x1= np.array(Shape1[1:])[:,0]
    y1= np.array(Shape1[1:])[:,6]  

    x2= np.array(Shape2[1:])[:,0]
    y2= np.array(Shape2[1:])[:,4]  

    fig, ax = plt.subplots(figsize=(3,2), constrained_layout=True)

    color = "tab:red"
    ax.plot(x1,y1,  color =color)

    ax.set_xlabel("Time")
    ax.set_ylabel("Average customers number", color =color)

    color = "tab:blue"
    ax2 = ax.twinx()
    ax2.plot(x2,y2,  color =color)
    ax2.set_ylabel("Mean time in system", color =color)

    ax.set_title("M/M/1 queue (l="+ str(lambda_rate) +", m="+str(mu_rate) + ")")
    ax.legend()
    plt.show()

 