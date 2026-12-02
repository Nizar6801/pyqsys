# The `.pqs` model format

A `.pqs` file describes a queueing network as text: the nodes, their parameters, and the links between them. It is the declarative alternative to building the network in Python.

```python no-run
from pyqsys import QueueSystem

qs = QueueSystem()
qs.load_file("model.pqs")        # or qs.load_string(text)
qs.run(until=2000)
```

This chapter is the reference for the format. The example files are in [`Test_pqs_files/`](../Test_pqs_files).

## 1. A first example

```
# An M/M/1 queue
<My_generator@Generator>:
    id: 1
    name: "source"
    generation_process: "M"
    distribution_param: { "scale": 1/2, "seed": 12347 }

<My_queue@Queue>:
    id: 2
    name: "queue1"
    service_process: "M"
    distribution_param: { "scale": 1/4, "seed": 23456 }
    stat_indicator: True

<Network>:
    My_generator:
        destination: 2
    My_queue:
        destination: None
```

The file has three **rules**, each starting with a header in angle brackets:

- `<My_generator@Generator>` and `<My_queue@Queue>` **declare nodes**: a node named `My_generator` of type `Generator`, and so on. The indented lines below set its parameters.
- `<Network>` **links the nodes**: customers created by `My_generator` go to the node whose `id` is 2 (`My_queue`), and customers leaving `My_queue` leave the system (`None`).

## 2. Lines, comments and indentation

- A line whose first non-blank character is `#` is a comment. A comment can also end a line: `id: 2  # the queue`.
- Blank lines are ignored.
- Structure comes from **indentation**, as in Python. The first indented line sets the indentation unit (4 spaces in all the examples). Every indentation must be a multiple of it. A tab counts as 4 spaces.
- Level 0 (no indentation) holds only rule headers. The levels below depend on the kind of rule.

## 3. Rules

| Header | Kind | Contents |
|---|---|---|
| `<Name@Type>:` | **node declaration** | parameters of the node (level 1) |
| `<Name@@SubNetwork>:` | **sub-network class** | member nodes and their links (levels 1 and 2) |
| `<Network>:` | **links** | the nodes of the network and their destinations (levels 1 and 2) |

- The `:` after the header is optional. Only a comment may follow it.
- `Name` is an identifier: letters, digits and `_`, not starting with a digit. Every rule name must be unique in the file.
- Rules can appear in any order, except that a sub-network class must be declared before a node that uses it as its type.

### 3.1 Node declarations: `<Name@Type>`

`Type` is one of the node types below, or a sub-network class declared in the file. Type names ignore case and underscores, so the old and new spellings both work: `PSQueue`, `ps_queue` and `Ps_queue` are the same type.

Each level-1 line is a parameter, `key: value`. A value that is empty on the key's line, or has an unclosed bracket, continues on the following, more indented lines. Those lines may be indented freely, and they are joined with spaces:

```
    distribution_param:
        { "scale": 1/4,
          "seed": 23456 }
```

Two keys are reserved:

- `id`: how `<Network>` and classes refer to this node. Any number or string, unique in the file. A node without an `id` cannot be a destination.
- `name`: the node's name (required). It is what `get_queue_by_name()`, `summary()` and the plots show.

All other keys are passed to the node's constructor as keyword arguments:

| Type | Parameters (see the Python API for their meaning) |
|---|---|
| `Generator` | `generation_process`, `distribution_param`, `customer_class`, `priority`, `rate_schedule`, `schedule_period`, `batch_size` |
| `Queue` | `server_capacity`, `waiting_room_capacity`, `service_discipline` (or `service_dicipline`), `service_process`, `distribution_param`, `stat_indicator`, `balking` (a list), `patience_process`, `patience_param`, `block_senders`, `breakdown_process`, `breakdown_param`, `repair_process`, `repair_param`, `interrupted`, `vacation_process`, `vacation_param` |
| `PSQueue` | the same as `Queue` (the discipline must be `"PS"`), plus `quantum` |
| `FlowSplitter` | `probability_list`, `seed`, `class_probabilities` |
| `Router` | `policy` (`"shortest_queue"` or `"round_robin"`), `seed` |
| `SectionEdge` | `stat_indicator` |
| a sub-network class | none besides `id` and `name` |

`generation_process`, `service_process` and the other `*_process` parameters take a distribution name: `"M"`, `"Ek"`, `"G"`, `"D"`, `"U"`, `"H2"` or `"Empirical"`. Its parameters go in `distribution_param`, see the table in section 3.4. `service_discipline` takes a discipline name (`"FIFO"`, `"FILO"`, `"SIRO"`, `"SPT"`, `"BIFS"`, `"PRIO"`, `"PRIO_PREEMPTIVE"`, `"PS"`). An unknown key is an error.

### 3.4 Distributions and their parameters

| Name | Law | `distribution_param` keys |
|---|---|---|
| `M` | exponential | `scale` (the mean) |
| `Ek` | Erlang-k | `scale`, `shape` (k); mean = shape × scale |
| `G` | gamma with a given mean and variance | `mean`, `variance` |
| `D` | deterministic | `value` |
| `U` | uniform | `low`, `high` |
| `H2` | hyper-exponential, two phases with balanced means | `mean`, `scv` (squared coefficient of variation, ≥ 1) |
| `Empirical` | one of the observed values, each equally likely | `values` (a list) |

Every law also takes `seed`.

### 3.2 Links: `<Network>`

Each level-1 line names a declared node, `Name:`, and adds it to the network. Its level-2 lines give its destinations:

| Key | Value | Used by |
|---|---|---|
| `destination` | where customers go next | all nodes |
| `rejection_destination` | where customers rejected by a full waiting room go | `Queue`, `PSQueue`, sub-networks |

A destination is written as the `id` of a node, or `None` (the customer leaves the system). Some nodes take a list, written with commas:

- `Generator`, `Queue`, `PSQueue`, sub-network: one destination (`destination: 2`).
- `FlowSplitter`: one destination per probability, in the same order (`destination: "q1", "q2", "q3"`). A single destination is allowed. The probabilities must be numbers ≥ 0 that add up to 1, and there must be exactly as many destinations as probabilities; otherwise loading the model fails with the line concerned.
- `Router`: the nodes it chooses from (`destination: 1, 2, 3`). With `"shortest_queue"`, they must be queues.
- `SectionEdge`: two destinations: the first node inside the section, then the first node after it, or `None` (`destination: 4, None`).

Nodes are added in the order they are listed. A flow splitter or a section must come **after** its destinations (the network checks it). A node can be listed only once. Several links rules are allowed; they are applied in file order. Their names don't matter, but `<Network>` is the convention.

<a id="sub-network-classes"></a>

### 3.3 Sub-network classes: `<Name@@SubNetwork>`

A class describes a reusable sub-network (a "station"). Its level-1 lines list the **member nodes** (declared elsewhere with `<Member@Type>`), and their level-2 lines give the destinations **inside** the class, by `id`, exactly like `<Network>`:

```
<Station@@SubNetwork>:
    My_queue_1:
        destination: 11        # the id of My_queue_2
    My_queue_2:
        destination: None      # leave the station

<S1@Station>:
    id: 1
    name: "S1"
```

- The **first member listed** is the entry point: a customer entering the station goes to it.
- `destination: None` means "leave the station". The customer then follows the station's own destination in `<Network>`.
- Each node of the class's type (`<S1@Station>`, `<S2@Station>`, ...) gets **its own copies** of the members, built from the members' declarations. The copies share those parameters, including the seeds.
- A destination inside a class must be a member of that class.
- Only `SubNetwork` (also spelled `Sub_network`) can be extended.

## 4. Values

Values are Python literals:

- numbers: `3`, `0.25`, `-1`
- strings: `"queue1"`, `'M'`
- `True`, `False`, `None`
- tuples (`0.6, 0.4`), lists (`[1, 2]`) and dictionaries (`{ "scale": 1/4, "seed": 2 }`)

Arithmetic with `+ - * /` on numbers is allowed: `1/2`, `4/8`. Nothing else is evaluated. Names, function calls, attributes and comprehensions are errors, so **a `.pqs` file cannot run code**.

## 5. Errors

Any problem raises `pyqsys.ParserException`, a subclass of `ValueError`, with the line number and the line. For example:

```
line 14: unknown node type 'Queu' (known: Generator, Queue, PSQueue, FlowSplitter, SectionEdge, Router, SubNetwork, Station)
    <My_queue@Queu>:
```

Typical errors: bad indentation, a rule header that is not `<...>`, a duplicate name or id, an unknown type or parameter, a value that is not a literal, a destination id that does not exist, and a node listed twice in the links.

## 6. Differences with the previous parser

The format above describes the example files. The previous parser (`pyqsys/lang/parse_pqs_2.py`, replaced by `pyqsys/lang/pqs.py`) accepted it with a few quirks, which the current parser handles differently. The example files build exactly the same networks with both, apart from the first row:

| Situation | Previous parser | Now |
|---|---|---|
| The members of a `@@` class | also added to the **main** network, as extra idle nodes | only inside the class |
| A `PSQueue` member in a class | failed (no `add_ps_queue` on sub-networks) | works |
| A flow splitter with one destination (`destination: 2`) | failed | works |
| What a level-1 line under a rule is | a node if its name started with an uppercase letter, otherwise a parameter | decided by the kind of rule (§3) |
| A string parameter such as `name: "PS"` | turned into the discipline `PS` (any value matching a distribution or discipline name was converted) | only `generation_process`, `service_process` and `service_discipline` are converted |
| Duplicate `id`, duplicate rule name, a node listed twice in the links | the first one silently won | error |
| An unknown parameter on a class instance | ignored | error |
| A line at level 0 without `<...>` | accepted as a "root object", then never used | error |
| A destination inside a class that is not a member | crashed with `AttributeError` | clear error |

`Sample6- jackson network.pqs` listed `Split_0` twice in `<Network>`. The duplicate line was removed: the network is the same.
