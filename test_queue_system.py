import importlib
# from pyqsys.pqs_discipline import discipline
# from pyqsys.pqs_distribution import distribution
from pyqsys.pqs_queue_system import queue_system 
# from pyqsys.lang.parse_pqs_2 import builder, Parser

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
    distribution_param: { "scale": 1/4, "seed":24444}  # sees can be put to None
    service_dicipline: "FIFO"
    stat_indicator: True

<Network>:
    My_generator:
        destination:2
    My_queue:
        destination:None
'''  
    qs = queue_system()
    qs.load_string(content_string= kv)

    # my_parser = Parser( content= kv)
    # my_builder = builder(my_parser, qs)
    # my_builder.build()
    
    
    # Run the simulation - 50000 customers will be generated
    # before the simulation stops
    qs.run(500)


    print("hello")