"""The network of one customer class (Kelly networks).

The nodes of a model are created once and added to the QueueSystem. The
network of each class is then written on them with a ClassNetwork, as if that
class were alone in the system, and added with QueueSystem.add_routes():

    card = ClassNetwork("card")
    card.add_generator(gen_cards, fraud)
    card.add_queue(fraud, ledger)
    card.add_queue(ledger, None)          # None: the customer leaves
    qs.add_routes(card)

A ClassNetwork only records the links of its class: it creates nothing. The
system then routes a customer of that class by these links, whatever the nodes'
own destinations; customers of other classes are not affected. See
Documentation/design/design_class_networks.md.
"""
from collections.abc import Hashable

from pyqsys.node.pqs_queue_network_abstract_object import Node


class ClassNetwork():
    """The links of one customer class.

    Its methods are the ones of QueueSystem that place a node in a network,
    with the same destinations and rejection destinations. A node (or a
    destination) can be given as the node itself or by its name in the system.
    """

    def __init__(self, customer_class):
        if customer_class is None:
            raise ValueError("a class network needs a class (customers without a class use "
                             "the nodes' own destinations)")
        if not isinstance(customer_class, Hashable):
            raise TypeError("the class must be hashable (e.g. a string or a number), got %s"
                            % type(customer_class).__name__)
        self.customer_class = customer_class
        # (kind, node, destinations, rejection destination), in the order added
        self.entries = []

    # --- recording the links ---------------------------------------------------------

    def _add(self, kind, node, destinations, rejection_destination=None):
        if not isinstance(node, (Node, str)):
            raise TypeError("class network %r: expected a node or a node name, got %s"
                            % (self.customer_class, type(node).__name__))
        for value in list(destinations) + [rejection_destination]:
            if value is not None and not isinstance(value, (Node, str)):
                raise TypeError("class network %r: a destination must be a node, a node name "
                                "or None, got %s" % (self.customer_class, type(value).__name__))
        if any(entry[1] is node or entry[1] == node for entry in self.entries):
            raise ValueError("class network %r: node %r is added twice"
                             % (self.customer_class, _name(node)))
        self.entries.append((kind, node, list(destinations), rejection_destination))

    def add_generator(self, node, destination):
        """The generator of this class, and the first node of its customers."""
        if destination is None:
            raise ValueError("class network %r: a generator needs a destination node"
                             % (self.customer_class,))
        self._add("GENERATOR", node, [destination])

    def add_queue(self, node, destination=None, rejection_destination=None):
        """A Queue: where this class goes after its service (None: it leaves), and
        where its rejected customers go (None: they are lost)."""
        self._add("QUEUE", node, [destination], rejection_destination)

    def add_ps_queue(self, node, destination=None, rejection_destination=None):
        """A PSQueue, as add_queue."""
        self._add("PSQUEUE", node, [destination], rejection_destination)

    def add_multi_queue(self, node, destination=None, rejection_destination=None):
        """A MultiQueue, as add_queue."""
        self._add("MULTIQUEUE", node, [destination], rejection_destination)

    def add_sub_network(self, node, destination=None, rejection_destination=None):
        """A SubNetwork, as one node: inside it, its own links apply."""
        self._add("SUBNET", node, [destination], rejection_destination)

    def add_flow_splitter(self, node, destination_list):
        """A FlowSplitter and its destinations, one per probability of the node."""
        if not isinstance(destination_list, list) or not destination_list:
            raise ValueError("class network %r: a flow splitter needs a non-empty list of "
                             "destinations" % (self.customer_class,))
        self._add("SPLITTER", node, destination_list)

    def add_router(self, node, destination_list):
        """A Router and the nodes it chooses from, for this class."""
        if not isinstance(destination_list, list) or not destination_list:
            raise ValueError("class network %r: a router needs a non-empty list of destinations"
                             % (self.customer_class,))
        self._add("ROUTER", node, destination_list)

    def add_section_edge(self, node, destination_list):
        """A SectionEdge: [first node inside the section, first node after it or None]."""
        if not isinstance(destination_list, list) or len(destination_list) != 2 \
                or destination_list[0] is None:
            raise ValueError("class network %r: a section needs [first node inside it, first "
                             "node after it or None]" % (self.customer_class,))
        self._add("SECTION", node, destination_list)

    def add_class_switch(self, node, destination=None):
        """A ClassSwitch, and where this class goes after it. A customer that
        leaves it with another class follows the network of that class, in which
        the switch must also be."""
        self._add("SWITCH", node, [destination])

    def nodes(self):
        """The nodes of this class network, in the order they were added."""
        return [entry[1] for entry in self.entries]

    def __repr__(self):
        return "ClassNetwork(%r, %d nodes)" % (self.customer_class, len(self.entries))


def _name(node):
    return node if isinstance(node, str) else node.get_queue_name()
