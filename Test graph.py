
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system

from pyqsys.utilities.pqs_mermaind_diagram import draw_network

# for test only

from matplotlib import pyplot as plt 

from matplotlib import ticker as tik 
import  numpy as np

def plot_data (title, shape_numbers, shape_times):
    shape1_indice = 3  # index of the column "average number of customers in system"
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
    plt.title(Shape1[0][shape1_indice], color =color)
    plt.ylabel ("Number of customers")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplot(212)
    color = "tab:red"
    plt.plot(x2,y2,  color =color)
    plt.xlim(0,)
    plt.title(Shape2[0][shape2_indice], color =color)
    plt.ylabel ("Time (in unit of time)")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplots_adjust(top=0.9, bottom=0.08, left=0.10, right=0.95, hspace=0.40)

    plt.show()        

def save_csv(name,shape_numbers, shape_times):
    np.savetxt("./Data/"+name+'_metrics.csv', shape_numbers[1:], fmt='%f', delimiter=',')
    np.savetxt("./Data/"+name+'_metrics_time.csv', shape_times[1:], fmt='%f', delimiter=',')



if __name__ == '__main__':

    #   < Generateur >----< Section start >----< Queue >----< Section end >----

    # Instantiate a simulator
    qs= queue_system()

    # Instantiate a section
    section1 = section_edge("SECTION_1", True)

    # Instantiate a section
    section2 = section_edge("SECTION_2", True)

    # Instantiate a section
    section3 = section_edge("SECTION_3", True)

   # Instantiate a generator and add it to the system
    arrival_param1 = {"scale": 1/8, "seed": 12347}
    source1 = generator("GEN1",
                        distribution.M,
                        distribution_param=arrival_param1 )

    # Instantiate a queue add it to the system 
    service_param1 = {"scale": 1/10, "seed": 23456}
    q1 = queue("QUEUE1",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param1,
               stat_indicator= False)

    # Instantiate a queue add it to the system 
    service_param2 = {"scale": 1/10, "seed": 32417}
    q2 = queue("QUEUE2",
               server_capacity = 2,
               service_process=distribution.M,
               distribution_param=service_param2,
               stat_indicator= False)

    # Instantiate a queue add it to the system 
    service_param3 = {"scale": 1/10, "seed": 65489}
    q3 = queue("QUEUE3",
               server_capacity = 1,
               service_process=distribution.M,
               distribution_param=service_param3,
               stat_indicator= False)
    
    qs.add_generator(source1,section1)
    qs.add_queue(q1, section2)
    qs.add_queue(q2, section1)
    qs.add_queue(q3,section3)
    qs.add_section_edge(section2, [q1,q2])
    qs.add_section_edge (section3, [q3,None])
    qs.add_section_edge(section1,[section2, section3])



        # Draw the system diagram
    draw_network(qs.queue_network.queue_network)
    pass




 