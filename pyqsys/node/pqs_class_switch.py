"""ClassSwitch: a node that changes the class of the customers going through it.

    sw = ClassSwitch("SW", {"card": {"card": 0.95, "review": 0.05}})

For each input class, the output classes and their probabilities (adding up to
1; keeping the class is one of the outputs). A customer of a class that is not
listed goes through unchanged. It takes no time and has no line.

With class networks (ClassNetwork, QueueSystem.add_routes), the switch is in
the network of each class concerned: the customer leaves it with its new class,
and the network of that class says where it goes. Without class networks, the
switch has one destination, like any node. See
Documentation/design/design_class_networks.md, section 8.
"""
from collections.abc import Hashable

from numpy import random

from pyqsys.node.pqs_queue_network_abstract_object import Node


class ClassSwitch(Node):
    def __init__(self, name, switches, seed=None, priorities=None):
        """
        Args:
            name (str): node name.
            switches (dict): {input class: {output class: probability}}; the
                probabilities of each input class add up to 1.
            seed (int, optional): seed of the draws. None means unseeded.
            priorities (dict, optional): {class: priority}: a customer whose class
                changes to one of these classes takes this priority (e.g.
                {"review": 0}); otherwise it keeps its priority.
        """
        super(ClassSwitch, self).__init__(name)
        if not isinstance(switches, dict) or not switches:
            raise ValueError("ClassSwitch '%s': switches must be a non-empty dict "
                             "{input class: {output class: probability}}" % name)
        self.switches = {}
        for cls, outputs in switches.items():
            if cls is None or not isinstance(cls, Hashable):
                raise ValueError("ClassSwitch '%s': invalid input class %r" % (name, cls))
            if not isinstance(outputs, dict) or not outputs:
                raise ValueError("ClassSwitch '%s': the outputs of class %r must be a non-empty "
                                 "dict {output class: probability}" % (name, cls))
            for out, p in outputs.items():
                if out is None or not isinstance(out, Hashable):
                    raise ValueError("ClassSwitch '%s': invalid output class %r (of class %r)"
                                     % (name, out, cls))
                if isinstance(p, bool) or not isinstance(p, (int, float)) or p < 0:
                    raise ValueError("ClassSwitch '%s': every probability must be a number >= 0, "
                                     "got %r (class %r to %r)" % (name, p, cls, out))
            total = sum(outputs.values())
            if abs(total - 1) > 1e-9:
                raise ValueError("ClassSwitch '%s': the probabilities of class %r add up to %.10g "
                                 "instead of 1" % (name, cls, total))
            self.switches[cls] = (list(outputs), [float(p) for p in outputs.values()])
        self.priorities = dict(priorities or {})
        for cls, priority in self.priorities.items():
            if isinstance(priority, bool) or not isinstance(priority, (int, float)):
                raise ValueError("ClassSwitch '%s': the priority of class %r must be a number, "
                                 "got %r" % (name, cls, priority))
        self.rng = random.default_rng(seed)
        # changes made: {(input class, output class): count}, including "kept"
        self.changes = {}

    def output_classes(self):
        """Every class a customer can have when it leaves this switch because of a draw."""
        return {out for outputs, _ in self.switches.values() for out in outputs}

    def event_enter(self, customer, time):
        customer.add_event(self, "EVENT_ENTER_QUEUE", time)
        self.schedule("EVENT_END_PROC", self, customer, time)

    def event_end(self, customer, time):
        old = customer.customer_class
        if old in self.switches:
            outputs, probabilities = self.switches[old]
            new = outputs[int(self.rng.choice(len(outputs), p=probabilities))]
            self.changes[(old, new)] = self.changes.get((old, new), 0) + 1
            if new != old:
                customer.customer_class = new
                if new in self.priorities:
                    customer.priority = self.priorities[new]
                customer.add_event(self, "EVENT_CLASS_CHANGE", time)
                customer.events[-1]["from"], customer.events[-1]["to"] = old, new
        self.send_to_next(time, self, customer)

    def summary(self):
        """{"changes": {(input, output): count}, "fractions": {(input, output): share of
        the input class}}: the draws made, to compare with the probabilities."""
        totals = {}
        for (old, _), n in self.changes.items():
            totals[old] = totals.get(old, 0) + n
        return {"changes": dict(self.changes),
                "fractions": {key: n / totals[key[0]] for key, n in self.changes.items()}}
