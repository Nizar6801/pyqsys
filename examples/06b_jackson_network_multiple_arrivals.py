import os
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system

# for test only

from matplotlib import pyplot as plt 

from matplotlib import ticker as tik 
import  numpy as np

def plot_data (title, shape_numbers, shape_times):
    # section metrics: column 3 = average number of customers in the section,
    # column 2 = mean time in the section
    shape1_indice = 3
    shape2_indice = 2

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

# CSV files go to the Data/ folder of the repository, wherever the script is run from
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "Data", "")

def save_csv(name,shape_numbers, shape_times):
    np.savetxt(DATA_DIR+name+'_metrics.csv', shape_numbers[1:], fmt='%f', delimiter=',')
    np.savetxt(DATA_DIR+name+'_metrics_time.csv', shape_times[1:], fmt='%f', delimiter=',')


if __name__ == '__main__':

    #   < Generateur >----< Section start >----< Queue >----< Section end >----
    
    # Instantiate a simulator
    qs= queue_system()

    # Instantiate a section
    section = section_edge("SECTION_1", True)

    # Instantiate and add Generator 1
    arrival_param1 = {"scale": 1/8, "seed": 12347}
    source1 = generator("GEN1",
                        distribution.M, 
                        distribution_param=arrival_param1 )
    qs.add_generator(source1, section)

    # Instantiate and add Generator 1
    arrival_param2 = {"scale": 1/8, "seed": 12347}
    source2 = generator("GEN2",
                        distribution.M, 
                        distribution_param=arrival_param2 )
    qs.add_generator(source2, section)

    # Instantiate and add Generator 1    
    arrival_param3 = {"scale": 1/8, "seed": 12347}
    source3 = generator("GEN3",
                        distribution.M, 
                        distribution_param=arrival_param3 ) 
    qs.add_generator(source3, section)

    # Instantiate queue 1
    service_param1 = {"scale": 1/10, "seed": 23456}
    q1 = queue("QUEUE1",server_capacity = 1,service_process="M",distribution_param=service_param1,stat_indicator= False)

    # Instantiate queue 2
    service_param2 = {"scale": 1/10, "seed": 32417}
    q2 = queue("QUEUE2",server_capacity = 2,service_process="M",distribution_param=service_param2,stat_indicator= False)

    # Instantiate queue 3
    service_param3 = {"scale": 1/10, "seed": 65489}
    q3 = queue("QUEUE3",server_capacity = 1,service_process="M",distribution_param=service_param3,stat_indicator= False)

    # Instantiate the spliters
    split1 = flow_splitter("split1",[0.6,0.3,0.1])
    split2 = flow_splitter("split2",[0.1,0.3,0.6])
    split3 = flow_splitter("split3",[0.4,0.4,0.2])    

    # Add the queues    
    qs.add_queue(q1,split1 )
    qs.add_queue(q2,split2 )
    qs.add_queue(q3,split3 )

    # Add a spliter 0
    split0 = flow_splitter("split0",[1/8,4/8,3/8])
    qs.add_flow_splitter(split0,[q1, q2, q3])

    # add the sections
    qs.add_section_edge(section, [q1, None])
    qs.add_section_edge(section, [q2, None])
    qs.add_section_edge(section, [q3, None])
  

    # add the queues   
    qs.add_flow_splitter(split1,[q2, q3,section])
    qs.add_flow_splitter(split2,[q1, q3,section])
    qs.add_flow_splitter(split3,[q1, q2,section])


    qs.run(5000)

    Shape1, Shape2 = section.get_metrics()

    # Save the simulation data as a CSV file
    save_csv("06b_jackson_network_multiple_arrivals",Shape1, Shape2)

    # Plot a Graphe
    title = 'Jackson network with three arrival streams'
    plot_data (title, Shape1, Shape2)

    # x1= np.array(Shape1[1:])[:,0]
    # y1= np.array(Shape1[1:])[:,1]

    # x2= np.array(Shape2[1:])[:,0]
    # y2= np.array(Shape2[1:])[:,1]



    # fig, ax = plt.subplots(figsize=(3,2), constrained_layout=True)
    
    # color = "tab:red"
    # ax.plot(x1,y1,  color =color)
    # ax.set_xlabel("Time")
    # ax.set_ylabel("Average customer Number", color =color)

    # color = "tab:blue"
    # ax2 = ax.twinx()
    # ax2.plot(x2,y2,  color =color)
    # ax2.set_ylabel("Mean time Network", color =color)

    # ax.set_title("Queue Network")
    # #ax.legend()
    # plt.show()

 