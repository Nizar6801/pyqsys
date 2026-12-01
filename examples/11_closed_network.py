import os

from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system


from pyqsys.utilities.pqs_mermaind_diagram import draw_network2

# for test only

from matplotlib import pyplot as plt 

from matplotlib import ticker as tik 
import  numpy as np

def plot_data (title, shape_numbers, shape_times):
    shape1_indice = 6  # index of the column "average number of customers in system"
    shape2_indice = 2  # index of the column "mean time in system"

    x1= np.array(shape_numbers[1:])[:,0]
    y1= np.array(shape_numbers[1:])[:,shape1_indice]  

    x2= np.array(shape_times[1:])[:,0]
    y2= np.array(shape_times[1:])[:,shape2_indice]  

    plt.figure()
    plt.suptitle(title)
    plt.subplot(211)
    color = "tab:blue"
    plt.plot(x1,y1,  color =color)
    plt.xlim(0,)
    plt.title(shape_numbers[0][shape1_indice], color =color)
    plt.ylabel ("Number of customers")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplot(212)
    color = "tab:red"
    plt.plot(x2,y2,  color =color)
    plt.xlim(0,)
    plt.title(shape_times[0][shape2_indice], color =color)
    plt.ylabel ("Time (in unit of time)")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplots_adjust(top=0.9, bottom=0.08, left=0.10, right=0.95, hspace=0.40)

    plt.show()        

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")

def save_csv(name,shape_numbers, shape_times):
    np.savetxt(DATA_DIR+name+'_metrics.csv', shape_numbers[1:], fmt='%f', delimiter=',')
    np.savetxt(DATA_DIR+name+'_metrics_time.csv', shape_times[1:], fmt='%f', delimiter=',')


def plot_data_2 (title, shape1, shape2, shape3):
    shape1_indice = 6  # index of the column "average number of customers in system"
    shape2_indice = 2  # index of the column "mean time in system"

    x1= np.array(shape1[1:])[:,0]
    y1= np.array(shape1[1:])[:,shape1_indice]  

    x2= np.array(shape2[1:])[:,0]
    y2= np.array(shape2[1:])[:,shape1_indice]  

    x3= np.array(shape3[1:])[:,0]
    y3= np.array(shape3[1:])[:,shape1_indice]          

    # plt.figure()
    # plt.suptitle(title)
    # plt.subplot(311)
    # color = "tab:blue"
    # plt.plot(x1,y1, color =color , label = "Queue 1")
    # plt.plot(x2,y2,  color="tab:red", label = "Queue 2")
    # plt.plot(x3,y3,  color="tab:green",  label = "Queue 3")
    # plt.xlim(0,)
    # # plt.title("Queue 1", color =color)
    # plt.ylabel ("Number of customers")
    # plt.xlabel("Time (in unit of time)")
    # plt.grid(True)

    # plt.subplot(312)
    # color = "tab:red"
    # plt.plot(x2,y2,  color =color)
    # plt.xlim(0,)
    # plt.title("Queue 2", color =color)
    # plt.ylabel ("Number of customers")
    # plt.xlabel("Time (in unit of time)")
    # plt.grid(True)


    # plt.subplot(313)
    # color = "tab:green"
    # plt.plot(x3,y3,  color =color)
    # plt.xlim(0,)
    # plt.title("Queue 3", color =color)
    # plt.ylabel ("Number of customers")
    # plt.xlabel("Time (in unit of time)")
    # plt.grid(True)

    # plt.subplots_adjust(top=0.9, bottom=0.08, left=0.10, right=0.95, hspace=0.40)
    fig, ax = plt.subplots()
    plt.suptitle(title)
    line1, =ax.plot(x1,y1, color ="tab:blue" , label = "Queue 1")
    line2, =ax.plot(x2,y2,  color="tab:red", label = "Queue 2")
    line3, =ax.plot(x3,y3,  color="tab:green",  label = "Queue 3")
    ax.legend()
    plt.grid(True)
    plt.show()        


if __name__ == '__main__':

    #   < Generateur >----< Section start >----< Queue >----< Section end >----

    # Instantiate a simulator
    qs= queue_system()


    # Instantiate a queue 
    service_param1 = {"scale": 1/10, "seed": 23456}
    q1 = queue("QUEUE1",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param1,
               stat_indicator= True)

    # Instantiate a queue 
    service_param2 = {"scale": 1/10, "seed": 32417}
    q2 = queue("QUEUE2",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param2,
               stat_indicator= True)

    # Instantiate a queue 
    service_param3 = {"scale": 1/10, "seed": 65489}
    q3 = queue("QUEUE3",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param3,
               stat_indicator= True)

    # Instantiate the splitters
    split1 = flow_splitter("split1",[0.6,0.4])
    split2 = flow_splitter("split2",[0.4,0.6])
    split3 = flow_splitter("split3",[0.5,0.5])    
    
    # Add the queues
    qs.add_queue(q1,split1 )
    qs.add_queue(q2,split2 )
    qs.add_queue(q3,split3 )
 
    # # Instantiate and add the splitter 0
    # split0 = flow_splitter("split0",[1/8,4/8,3/8])
    # qs.add_flow_splitter(split0,[q1, q2, q3])

    # # Add a sqction
    # qs.add_section_edge(section, [split0, None])

    # add the spliter 
    qs.add_flow_splitter(split1,[q2, q3])
    qs.add_flow_splitter(split2,[q1, q3])
    qs.add_flow_splitter(split3,[q1, q2])

    # Draw the system diagram
    draw_network2(qs.queue_network.queue_network,1)

    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run_CQN(100, 2500.)
    
    # Get the simulation data
    Shape11, Shape12 = q1.get_metrics()
    Shape21, Shape22 = q2.get_metrics()
    Shape31, Shape32 = q3.get_metrics()

    # Plot a Graphe
    title = r'Closed Queue Network'
    # plot_data (title, Shape11, Shape12)
    # plot_data (title, Shape21, Shape22)
    # plot_data (title, Shape31, Shape32)

    plot_data_2 (title, Shape11, Shape21, Shape31)

    pass


 