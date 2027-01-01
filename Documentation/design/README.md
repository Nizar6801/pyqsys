# Design documents

How the larger features of pyqsys were designed before they were built: the choices and why,
the questions that were open and how they were decided, the implementation phases, and the
results from queueing theory used to validate them. They are kept as written, with notes on
what the implementation refined. The user guide is the documentation chapters, not these files.

- [MultiQueue: several lines served by a pool of servers](design_multi_queue.md) (version 0.6.0)
- [Interruption policies and the resumption cost](design_interruptions.md) (version 0.7.0)
- [One network per customer class (Kelly networks)](design_class_networks.md) (proposed)
- [The loss register, and the Rejection node](design_loss_register.md) (proposed)

These files are not part of the website.
