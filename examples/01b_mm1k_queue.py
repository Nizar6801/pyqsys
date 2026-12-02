import os
# for plotting
from matplotlib import pyplot as plt 
from matplotlib import ticker as tik 

# for saving in CSV
import  numpy as np

# for simulation
from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system
from pyqsys.pqs_discipline import discipline

from pyqsys.utilities.pqs_mermaind_diagram import draw_network



def plot_data (title, shape_numbers, shape_times):
    shape1_indice = 6 # 6  # index of the column "average number of customers in system"
    shape2_indice = 4 # 4  # index of the column "mean time in system"

    # Original
    x1= np.array(shape_numbers[1:])[:,0]
    y1= np.array(shape_numbers[1:])[:,shape1_indice]  

    # x1= np.array(shape_times[1:])[:,0]
    # y1= np.array(shape_times[1:])[:,shape1_indice]  

    # Original
    x2= np.array(shape_times[1:])[:,0]
    y2= np.array(shape_times[1:])[:,shape2_indice]  

    # x2= np.array(shape_numbers[1:])[:,0]
    # y2= np.array(shape_numbers[1:])[:,shape2_indice]      

    plt.figure()
    plt.suptitle(title)
    plt.subplot(211)
    color = "tab:blue"
    plt.plot(x1,y1,  color =color)
    #plt.step(x1,y1, where='post', color =color)
    plt.xlim(0,)

    # plt.title("Mean Time in queue", color =color)
    # plt.ylabel ("Time in queue")

    plt.title("Mean Time in queue", color =color)
    plt.ylabel ("Time in queue")

    plt.title("Average customer number in system", color =color)
    plt.ylabel ("Number of customers")

    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplot(212)
    color = "tab:red"
    plt.plot(x2,y2,  color =color)
    #plt.step(x2,y2, where='post', color =color)    
    plt.xlim(0,)
    # plt.title(shape_times[0][shape2_indice], color =color)
    # plt.ylabel (shape_times[0][shape2_indice])
    
    # plt.title("Mean waiting time", color =color)
    # plt.ylabel ("Waiting time")

    # plt.title("Mean waiting time", color =color)
    # plt.ylabel ("Time (in unit of time)")

    plt.title("Mean time in system", color =color)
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

    # Instantiate a simulator
    qs= queue_system()

    lambda_rate = 2
    mu_rate = 4

    # Instantiate a generator
    #arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1",distribution.M ,distribution_param=arrival_param)

    # Instantiate a queue
    service_param = {"scale": 1/mu_rate, "seed": 23456}
    q1 = queue("QUEUE1",
                server_capacity = 1,
                waiting_room_capacity=  3,
                service_process = distribution.M,
                distribution_param = service_param,
                service_dicipline= discipline.FIFO,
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
    Shape1, Shape2 = q1.get_metrics() 


    # Save the simulation data as a CSV file - 
    save_csv("01b_mm1k_queue",Shape1, Shape2)

    # Plot a Graphe
    title = r'$M/M/1/4\ \ queue\ \ (\lambda=$'+ str(lambda_rate) + r'$,\  \mu=$' +str(mu_rate) + ')'
    plot_data (title, Shape1, Shape2)