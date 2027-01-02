"""PyQSys: a discrete-event simulator for queueing systems and queueing networks.

    from pyqsys import QueueSystem, Queue, Generator, Distribution

    qs = QueueSystem()
    q1 = Queue("QUEUE1", distribution_param={"scale": 1/4, "seed": 1}, stat_indicator=True)
    qs.add_queue(q1)
    qs.add_generator(Generator("GEN1", Distribution.M, {"scale": 1/2, "seed": 2}), q1)
    qs.run(until=2000)
    print(qs.summary(warmup=100)["QUEUE1"])
"""
__version__ = "0.8.0"

from pyqsys.pqs_discipline import Discipline
from pyqsys.pqs_distribution import Distribution, RandomGenerator
from pyqsys.pqs_customer import Customer
from pyqsys.pqs_scheduler import Scheduler
from pyqsys.node.pqs_queue_network_abstract_object import Node
from pyqsys.node.pqs_generator import Generator
from pyqsys.node.pqs_queue import Queue
from pyqsys.node.pqs_timeshare_queue import PSQueue
from pyqsys.node.pqs_multi_queue import MultiQueue
from pyqsys.node.pqs_flow_splitter import FlowSplitter
from pyqsys.node.pqs_router import Router
from pyqsys.node.pqs_nt_section_edge import SectionEdge
from pyqsys.node.pqs_sub_queue_network import SubNetwork
from pyqsys.node.pqs_class_switch import ClassSwitch
from pyqsys.pqs_queue_network import QueueNetwork
from pyqsys.pqs_class_network import ClassNetwork
from pyqsys.pqs_queue_system import QueueSystem, SimulationEvent
from pyqsys.lang.pqs import ParserException
from pyqsys.statistics import (Estimate, Seeds, batch_means, compare, confidence_interval,
                               cost_rate, profile, replicate, replicate_to_precision,
                               suggest_warmup, to_dataframe, to_rows)

__all__ = [
    # simulation
    "QueueSystem", "Queue", "PSQueue", "MultiQueue", "Generator", "FlowSplitter", "Router", "SectionEdge",
    "SubNetwork", "ClassNetwork", "ClassSwitch", "Distribution", "Discipline", "SimulationEvent",
    # building blocks
    "Node", "Customer", "Scheduler", "QueueNetwork", "RandomGenerator",
    # statistics
    "replicate", "replicate_to_precision", "compare", "profile", "batch_means",
    "suggest_warmup", "cost_rate", "to_rows", "to_dataframe",
    "confidence_interval", "Estimate", "Seeds",
    # .pqs models
    "ParserException",
]
