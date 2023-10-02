from pqs_generator import generator
from pqs_queue import queue
from pqs_queue_system import queue_system

# for test only

from matplotlib import pyplot as plt 
from matplotlib import ticker as tik 
import  numpy as np

if __name__ == '__main__':
    qs= queue_system()

    #section = section_edge("SECTION_1")

    lambda_rate = 4
    mu_rate = 2

    arrival_param = {"scale": 1/mu_rate, "seed": 12347}
    source = generator("GEN1","M",distribution_param=arrival_param)

    service_param = {"scale": 1/lambda_rate, "seed": 23456}
    q1 = queue("QUEUE1",serverCapacity = 1,serviceProcess="M",distribution_param=service_param,stat_indicator= True)


    qs.add_generator(source, q1)
    qs.add_queue(q1,None)

    qs.run(500)

    Shape1, Shape2 = q1.get_stat()

    x1= np.array(Shape1[1:])[:,0]
    y1= np.array(Shape1[1:])[:,3]

    x2= np.array(Shape1[1:])[:,0]
    y2= np.array(Shape1[1:])[:,4]

    fig, ax = plt.subplots(figsize=(3,2), constrained_layout=True)

    color = "tab:red"
    ax.step(x1,y1, where='post', color =color)
    ax.set_xlabel("Time")
    ax.set_ylabel(Shape1[0][3], color =color)
    
    # color = "tab:blue"
    # ax.step(x1,y2, where='post', color =color)

    # color = "tab:blue"
    # ax2 = ax.twinx()
    # ax2.plot(x2,y2,  color =color)
    # ax2.set_ylabel(Shape1[0][4], color =color)

    ax.set_title("M/M/1 queue (l="+ str(lambda_rate) +", m="+str(mu_rate) + ")")
    ax.legend()
    plt.show()

 