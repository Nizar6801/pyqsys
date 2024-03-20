from pyqsys.node.pqs_generator import generator, distribution
from pyqsys.node.pqs_queue import queue
from pyqsys.pqs_queue_system import queue_system
from pyqsys.node.pqs_sub_queue_network import sub_network
from pyqsys.pqs_discipline import discipline
# program to create class dynamically 
  
# # constructor 
# def constructor(self, arg): 
#     self.constructor_arg = arg 
  
# # method 
# def displayMethod(self, arg): 
#     print(arg) 
  
# # class method 
# @classmethod
# def classMethod(cls, arg): 
#     print(arg) 
  
# # creating class dynamically 
# Geeks = type("Geeks", (object, ), { 
#     # constructor 
#     "__init__": constructor, 
      
#     # data members 
#     "string_attribute": "Geeks 4 geeks !", 
#     "int_attribute": 1706256, 
      
#     # member functions 
#     "func_arg": displayMethod, 
#     "class_func": classMethod
# }) 
  
# # creating objects 
# obj = Geeks("constructor argument") 
# print(obj.constructor_arg) 
# print(obj.string_attribute) 
# print(obj.int_attribute) 
# obj.func_arg("Geeks for Geeks") 
# Geeks.class_func("Class Dynamically Created !") 
import importlib

modules = {
     "queue":"pyqsys.node.pqs_queue"
}

def instantiate(class_name, arguments):
    try:
        module = importlib.import_module(modules[class_name.lower()])
        class_ = getattr(module, class_name.lower())
        instance = class_(**arguments) 
        return instance or None 
    except KeyError:
        raise KeyError
    except TypeError:
        raise TypeError     

# constructor 
def constructorFactory(): 
    arguments_q1= {"name":"QUEUE1","server_capacity":1,"service_process":distribution.M,"distribution_param":{"scale": 1/4, "seed": 23456},"service_dicipline":discipline.FIFO,"stat_indicator":True}
    arguments_q2= {"name":"QUEUE2","server_capacity":1,"service_process":distribution.M,"distribution_param":{"scale": 1/4, "seed": 23456},"service_dicipline":discipline.FIFO,"stat_indicator":True}

    str_arguments_q1 = str(arguments_q1)
    str_arguments_q2 = str(arguments_q2)

    # constructer_string = 'def my_print(name):\n print(str(name))\n print(name["a"])\n'
    constructer_string = 'def constructor(self, name):\n'
    constructer_string = constructer_string + ' super(my_station, self).__init__(name)\n'
    constructer_string = constructer_string +' instance_q1= instantiate("queue",' +str(arguments_q1) + ')\n'
    constructer_string = constructer_string +' instance_q2= instantiate("queue",' +str(arguments_q2 )+ ')\n'
    constructer_string = constructer_string +' self.add_queue(instance_q1,instance_q2)\n'
    constructer_string = constructer_string +' self.add_queue(instance_q2)\n'

    return constructer_string


# My_new_function = compile(constructorFactory(),' ', 'exec')
constractur_string = constructorFactory()
exec(constractur_string)


# exec(the_code)
# my_print({"a":1,"b":2})

# method 
def get_metrics(self,name): 
    return self.get_queue_by_name(name).get_metrics() 

globals()["my_station"] = type("my_station", (sub_network,),{
    "__init__": constructor,
     "get_metrics"  :   get_metrics
})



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
print(globals())

station1 = my_station("station1")
# station2 = my_station("station2")
# station3 = my_station("station3")

# add a generator to the system     
qs.add_generator(source, station1)

# add the station to system
qs.add_sub_network (station1)
# , station2 )
# qs.add_sub_net (station2, station3)
# qs.add_sub_net (station3)

qs.run(50000)

s1,s2 = qs.get_queue_by_name("station1").get_queue_by_name("QUEUE1").get_metrics()
pass