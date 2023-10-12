# Overview of the system
## Node types

| Node Type |Description |
| ------- | ------ |
| generator | |
| queue| |
| section_edge | |
| flow_spliter ||
| ps_queue ||
| sub_network||



## Node interconnection
The table below shows how the different kind of node are linked to eachother.

| Node Type | Destination | Rejection destination |
| ------- | ------ | ------ |
| generator | One node| | |
| queue | One node or None|One node or None |
| section_edge | List of 2 nodes, the second could be None| |
| flow_spliter |List of 2 or more nodes | |
| ps_queue |One node or None ||
| sub_network |One node or None |One node or None|

## Events
This table provides the list of events handled by each node.

| Node Type | GENERATE | ENTER | START | DELTA_T | DISPATCH | END | REJECT |
| ------- | :------: | :-------: | :-------: | :------: |  :------: |:------: | :------: |
| generator | X | | | | | | |
| queue | |X |X | | |X |X | |
| section_edge | |X | | | | | |
| flow_spliter | |X | | | | | |
| ps_queue | |X |X |X | |X |O |
| sub_network | |X | | |X | |O |
