from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.node.pqs_flow_splitter import flow_splitter
from pyqsys.node.pqs_nt_section_edge import section_edge
from pyqsys.pqs_queue_system import queue_system


from pyqsys.utilities.pqs_mermaind_diagram import draw_network2

from pyqsys.plot import plot_compare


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
    
    # Plot the average number of customers in each queue
    title = r'Closed Queue Network'
    plot_compare([q1, q2, q3], title, labels=["Queue 1", "Queue 2", "Queue 3"], show=True)
