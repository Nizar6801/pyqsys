# Overview of the system
## Objects



## Parameters
| Node Type | Destination | Rejection destination |
| ------- | ------ | ------ |
| generator | One node| | |
| queue | One node or None|One node or None |
| section_edge | List of 2 nodes, the second could be None| |
| flow_spliter |List of 2 or more nodes | |
| ps_queue |One node or None |

## Events

| Node Type | GENERATE | ENTER | START | DELTA_T | END | REJECT |
| ------- | :------: | :-------: | :-------: | :------: | :------: | :------: |
| generator | X | | | | | |
| queue | |X |X | |X |X |
| section_edge | |X | | | | |
| flow_spliter | |X | | | | |
| ps_queue | |X |X |X |X |O |
