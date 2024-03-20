import importlib
# for plotting
from matplotlib import pyplot as plt 
from matplotlib import ticker as tik 
import  numpy as np

from pyqsys.pqs_queue_system import queue_system 

def plot_data (title, shape_numbers, shape_times, col_1 = None, col_2 = None):
    if col_1 == None:  
        shape1_indice = 6  # index of the column "average number of customers in system"
    else:
        shape1_indice = col_1
    
    if col_2 == None:      
        shape2_indice = 4  # index of the column "mean time in system"
    else:
        shape2_indice = col_2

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
    kv = '''
<My_generator@Generator>:
    id: 1
    name: "source"
    generation_process: "M"
    distribution_param: { "scale": 1/2, "seed" :12345} 
<My_queue@Queue>:
    id: 2
    name: "queue1"
    server_capacity:1
    service_process: "M"
    distribution_param: { "scale": 1/4, "seed":24444}  # the seed attributes can be set to None
    service_dicipline: "FIFO"
    stat_indicator: True

<Network>:
    My_generator:
        destination:2
    My_queue:
        destination:None
'''  

    qs = queue_system()
    # qs.load_string(content_string= kv)

    #qs.load_file("./Test_pqs_files/Sample_MM1_Queue.pqs")
    # qs.load_file("./Test_pqs_files/Sample2 - network with 1 queue.pqs")
    #qs.load_file("./Test_pqs_files/Sample3- network with flow splitter.pqs")
    # qs.load_file("./Test_pqs_files/Sample5_MM1_Queue with limited waiting room.pqs")
    #qs.load_file("./Test_pqs_files/Sample6- jackson network.pqs")
    #qs.load_file("./Test_pqs_files/Sample11- closed queue network.pqs")
    qs.load_file("./Test_pqs_files/Sample100_MM1_Queue subnetwork.pqs")


    # my_parser = Parser( content= kv)
    # my_builder = builder(my_parser, qs)
    # my_builder.build()
    
    
    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)

    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    #qs.run_CQN(100, 2500.)

    ref_queue = qs.get_queue_by_name("S1").get_queue_by_name("queue1")
    
    Shape1, Shape2 = ref_queue.get_metrics()


    # Save the simulation data as a CSV file
    save_csv("Sample_1",Shape1, Shape2)

    # Plot a Graphe
    title = r'test declarative network'
    plot_data (title, Shape1, Shape2) # , 3, 2)

    print("hello")