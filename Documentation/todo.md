
[] Add a preemptive queue management  

[+] Add a declarative method to create a network  
    [*] 1st Version  
        [*] Model described ad a string  
        [*] Only Generator and Queue are used   
        [*] No metrics   
    [*] 2nd Version  
        [*] test Nodes FlowSplitter, SectionEdge, PSQueue  
        [*] load model from file  
    [] 3rd Version  
        [] Metrics managements  
    [*] 4th Version  
        [*] SubNetwork  

[] Domumentation of the project   

[] Create a project version that can be shared and installed by PIP

[+] Add closed network management  
    [*] first version   
        [*] Genarator and Queue usage  
        [*] No global metrics  
        [ ] The SubNetwork is not handled

[*] provide a tool to draw the network queue using mermaind

[] Add callback functions to be able to followup the simulation.

[LANG_00001][*] : DECLARATIVE MODE: Management of multiple destinations

[] Customer.being_served: only PSQueue maintains it, and there it means "holds the current
   time slice" (every customer in the round is being served). A customer in service at a
   Queue or MultiQueue keeps being_served == False, which misleads a live callback.
   Two options (decision pending):
    [] Option 1 (small, no change in behaviour): rename it in PSQueue to a private, accurate
       name (e.g. _ps_has_slice), keep get_service_state() / update_service_state() for
       compatibility, and document that it is PSQueue's internal state.
    [] Option 2 (larger): a real "in service" attribute kept by every node: Queue and
       MultiQueue set it at the start of a service and clear it at the end, an interruption
       and a departure; PSQueue keeps its slice flag under its own name. One test per node.

[] Rejections and losses: make them visible and studiable after the run. Today losses are only
   counts (rejected / balked / abandoned per node and class, lost and loss_probability for the
   network); the lost customers themselves are not kept, and nothing warns that a model loses
   customers (e.g. a forgotten rejection_destination).
    [] Loss register, always on, at the network level: one record per rejection (customer id,
       class, priority, node and sub-network, cause: waiting_room_full / line_full / node_full /
       balked / reneged, time created, time rejected, time in the network, outcome: lost or
       "sent to X"). The cause comes from the customer's last event. qs.losses(),
       qs.loss_summary() (node x cause x class), CSV export, intervals in replicate(), a
       "losses" line in summary() / network_summary(). Compact records; option to keep the
       full history of lost customers.
    [] Rejection node (optional): a sink to use as a rejection_destination, collecting one
       area's rejections with their causes; shown in the drawing and in .pqs files.
    [] Then: a strict mode for ClassSwitch (Kelly networks step 2) that rejects classes it does
       not accept, with the cause "class_not_accepted", recorded instead of silent.
