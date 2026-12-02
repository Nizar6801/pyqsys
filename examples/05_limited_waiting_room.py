import os
from pyqsys.node.pqs_generator import generator
from pyqsys.pqs_distribution import distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system

# for test only

from matplotlib import pyplot as plt 
from matplotlib import ticker as tik 
import  numpy as np

def plot_data (title, shape_numbers, shape_times):
    shape1_indice = 6  # index of the column "average number of customers in system"
    shape2_indice = 4  # index of the column "mean time in system"
    shape1_indice_reject = 5

    x1= np.array(shape_numbers[1:])[:,0]
    y1= np.array(shape_numbers[1:])[:,shape1_indice]  

    x2= np.array(shape_times[1:])[:,0]
    y2= np.array(shape_times[1:])[:,shape2_indice]  

    x3= np.array(shape_numbers[1:])[:,0]
    y3= np.array(shape_numbers[1:])[:,shape1_indice_reject]  

    plt.figure()
    plt.suptitle(title)
    plt.subplot(311)
    color = "tab:blue"
    plt.plot(x1,y1,  color =color)
    plt.xlim(0,)
    plt.title(Shape1[0][shape1_indice], color =color)
    plt.ylabel ("Number of customers")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplot(312)
    color = "tab:red"
    plt.plot(x2,y2,  color =color)
    plt.xlim(0,)
    plt.title(Shape2[0][shape2_indice], color =color)
    plt.ylabel ("Time (in unit of time)")
    plt.xlabel("Time (in unit of time)")
    plt.grid(True)

    plt.subplot(313)
    color = "tab:green"
    plt.plot(x3,y3,  color =color)
    plt.xlim(0,)
    plt.title(Shape1[0][shape1_indice_reject], color =color)
    plt.ylabel ("Number of customers")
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

    # M/M/1 queue parameters
    lambda_rate = 2
    mu_rate = 4
    waiting_room_capacity= 3

    # Instantiate a generator
    arrival_param = {"scale": 1/lambda_rate, "seed": 12347}
    source = generator("GEN1", distribution.M,distribution_param=arrival_param)

    # Instantiate a queue    
    service_param = {"scale": 1/mu_rate, "seed": 23456}
    q1 = queue("QUEUE1", 
               waiting_room_capacity = waiting_room_capacity,
               server_capacity = 1,
               service_process= distribution.M,
               distribution_param=service_param,
               stat_indicator= True)

    # Add the generator to the system
    qs.add_generator(source, q1)

    # Add the queue to the system    
    qs.add_queue(q1)

    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(50000)

  # Get the simulation data
    Shape1, Shape2 = q1.get_metrics()

    # Save the simulation data as a CSV file
    save_csv("05_limited_waiting_room",Shape1, Shape2)

    # Plot a Graphe
    title = r'$M/M/1\ \ queue\ \ with\ \ limited\ \ waiting\ \ room\ \ (\lambda=$'+ str(lambda_rate) + r'$,\  \mu=$' +str(mu_rate) + ')'
    plot_data (title, Shape1, Shape2)


 