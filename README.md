# Klin ML 1.2 · Global Fiber Recovery

**Technical preview** · Built with Klin Lang · Model card · Contribute

Recovery guide and measurements · Interactive comparison · GIS layer · Example network

A single trench failure can leave several services competing for one free fiber. Klin compares a shortest-first plan with a joint assignment across all affected services. The local Transformer recognizes requests in English and Serbian. Native Klin code traces the splices and selects paths. The simulation leaves the inventory unchanged.

Klin Lang powers model training and inference, GIS traversal, and the assignment solver. Python handles the command line, GIS imports, and reports. The trained weights are included.

## Join the Project

We welcome fiber planners, GIS engineers, and language contributors. Start with **one synthetic question**, a difficult splice case, or a regression test. Train a candidate locally with `make community-train`. Open a pull request with the examples and results. Keep personal checkpoints and private network records local.

## Build and Run

On Linux x86-64, install Git, GNU Make, a C11 compiler with libc and libm, and Python 3.10+ with SQLite. Benchmarks also use GNU time. Start in an empty parent directory. Clone the compiler into the sibling folder named `klin`.

```sh
git clone https://github.com/vukovicvl/klin-lang.git klin
git clone https://github.com/vukovicvl/klin-ml.git
cd klin-ml
git -C ../klin checkout --detach "$(cat klin-compiler.rev)"
sha256sum -c models/SHA256SUMS
```

Make builds the compiler if needed. If you already have the matching compiler and standard library elsewhere, use `make KLIN_ROOT=/path/to/klin recovery-demo`. From the `klin-ml` directory, run the demo or start an interactive session.

```sh
make recovery-demo
make ask SOURCE=examples/allocation
```

Try these requests. The example has three services on two transport cables with 864 and 576 fibers.

```text
Optimize recovery for trench TR01.
/optimize TR01 --separate-trenches --require-margin
/optimize TR01 + fiber:X1a:7
/exit
```

On this synthetic network, the first service can use four paths and the second can use just one. The greedy plan proposes two backups. The global plan finds three, including the reverse splice from X1b#138 to X1a#7. Open the comparison HTML locally to see how the assignments and optical margins change when separate trenches are required.

**Serbian language support.** Run `make ask SOURCE=examples/allocation`, then enter `Optimizuj oporavak za TR01` (Optimize recovery for TR01). The command `/optimizuj TR01 --separate-trenches` requires separate trenches for backup routes. Add `--require-margin` to exclude routes without a known optical margin.

# Klin ML 1.1 · Optical Network Planning

Planning guide and measurements · Interactive four-center report · GIS layer · Test questions

Compare outages, combine simultaneous failures, and ask why a particular fiber was selected. Klin computes routes on the local inventory. The new synthetic example has four central offices and two main cables with 864 and 576 fibers. Five backup proposals can all depend on one trench. Open the HTML report locally to inspect the exact primary and backup fibers for each service.

```sh
make plans-demo
make ask
```

Try these requests on the default example.

```text
Compare outages on cable T1 and trench TR01.
What happens if T1 and B1 fail together?
Compare recovery for T1 with and without separate trenches.
Why was section E1a rejected as a backup for TRUNK-A?
/run How many free fibers are on B1b? | What is the optical budget for TRUNK-A?
/exit
```

**Serbian language support.** For the four-central-office network, run `make ask SOURCE=examples/trunk-plans`. Compare outages using `/uporedi K1 vs TR20 vs K1+R1`. Then try `/politika TR20` and `/zasto AD-1 R3a 48`. The simulation does not modify the network or reserve fibers.

# Klin ML 1.0 · Fiber Network Assistant

Workflow guide and evaluation · Example GIS layer · Test questions

Ask about a cable failure, plan backup paths, and check the splices along those paths in one request. The Klin Transformer selects the operation, the GIS engine computes connectivity, and the graph neural network flags suspicious records. All calculations run locally and leave the inventory unchanged.

```sh
make workflow-demo
make ask
```

Try these questions on the synthetic inventory. The first two requests illustrate how the result changes when backups must use separate trenches.

```text
If cable T1 breaks, which services are affected and which independent backup paths are available?
Can we reroute all affected services without sharing a trench if cable T1 fails?
Check J1 for suspicious splices.
/restore TR01
/exit
```

**Serbian language support.** Try `Ako pukne kabl T1, koji korisnici ostaju bez veze i koje su rezervne trase?` (If cable T1 breaks, which customers lose connectivity and what backup routes are available?) or the command `/oporavak T1`. To inspect fiber splices, use `/spojevi J1`.

# Klin ML 0.9 · Splice Review

Splice review guide and measurements · Four-center example · English and Serbian questions

The 0.9 graph neural network reviews fiber splices, flags unusual records, and proposes peers for individual ends. The 0.8 Transformer still handles language. Both models run locally. The graph model reads the recorded topology and leaves it unchanged.

```sh
make graph-demo
make ask SOURCE=examples/trunks
```

Try these lines in the session. J20 has six sections on four cables. The example contains an intentional swap and a missing connection.

```text
Which cables enter closure J20?
/splices J20
/splices J20 K1b 500
Trace fiber 500 from CA through K1a
```

The model proposes K2c#77. The trace still stops at J20 because the record is missing. Run `make graph-evaluate` for the synthetic comparison, `make graph-test` for the 0.9 tests, and `make graph-benchmark` for CPU and memory measurements.

**Serbian language support.** During an interactive session, use `/spojevi J20` to inspect the splice closure or `/spojevi J20 K1b 500` to request a specific splice suggestion. Verify all suggestions against field records.

# Klin ML 0.8 · Longer Questions

**English guide and evaluation** · Sample network · Test questions

Ask about fiber capacity, outage impact, backup routes, individual strands, corridors, splice closures, and optical budgets. The model runs locally. English is the primary language, with Serbian Latin and Cyrillic support.

Use the default synthetic network to explore capacity and service impact.

```sh
make context-demo
make ask
```

Enter one question per line. Use `/help` for commands and `/exit` to finish.

```text
I need to know how many fibers are still free on section B1b according to our current records.
What about E4b?
Trace fiber 501 from CA through T1a
And fibre 49?
/graph J1
```

For a single query with structured output, run the following from the same directory.

```sh
python3 tools/assistant.py --json 'Which cables enter closure J1?'
make context-evaluate
make ndff-test
make context-test
```

The 0.8 Transformer accepts up to 23 normalized words. It classified **77 of 80** short questions and **35 of 40** longer questions correctly. Both sets are synthetic. A separate topology test checks three published route lengths on the UK National Dark Fibre Facility. Use `make ask-v7` for the 0.7 assistant.

**Serbian language support.** Run `make ask` and enter a question using either Serbian Latin or Cyrillic script. To force responses in Serbian, use `python3 tools/assistant.py --lang latn` or `python3 tools/assistant.py --lang cyrl`. The commands `/pregled`, `/ispravi`, and `/potvrdi` remain available.

# Klin ML 0.6 · Optical Network Dialogue and Operator Confirmations

**Dialogue, training, and benchmark guide** · New test · Example network

Run the following commands from the `klin-ml` directory. Model 0.6 has already been trained and runs locally.

```sh
make dialog-demo
make ask-v6
```

Enter questions one at a time. Try changing only the fiber number or network section.

```text
Prati vlakno 501 iz CA preko T1a
А влакно 49?
Koliko ima slobodnih vlakana na B1b?
A na E4b?
/reset
/exit
```

The example questions mean: Trace fiber 501 from CA through T1a; And fiber 49?; How many free fibers are available on B1b?; What about E4b?

Klin remembers the last successful query within the current session. The `/pregled` command displays the information that would be included in training. After verification, `/potvrdi` saves the query wording and intent label in the local database. The command `make dialog-learn` trains a separate model using confirmed examples. To run that model, use `make ask-v6-candidate`.

The training dataset contains **3,200 synthetic questions**. On 64 new question formulations, Transformer 0.6 correctly identified 52 intents, while Transformer 0.5 correctly identified 46. Run `make dialog-evaluate` to compare the models and `make dialog-test` to verify dialogue handling and reproducible training.

# Klin ML 0.5 · Optical Network Questions

**Guide, tests, and benchmarks** · Example questions · Sample network data

A small Transformer implemented in Klin recognizes seven types of questions in Serbian and English. The program maps recognized labels to objects in the local GIS and calculates answers using recorded network data. It supports Latin script, Cyrillic script, and mixed-language queries. The model is already trained.

From the `klin-ml` directory, run the demonstration or enter your own question. Use `/exit` to end the interactive session.

```sh
make lang-demo
make ask-v5
```

Try `Koji kablovi ulaze u spojnicu J1?` (Which cables enter splice closure J1?) or `Колико је слободних влакана на B1b?` (How many free fibers are available on B1b?). For a single query and model evaluation, you can also run:

```sh
python3 tools/ask.py 'Prati vlakno 501 iz CA preko T1a' --json
make lang-evaluate
make lang-test
```

On 32 new synthetic questions, the classifier correctly identified 25 intents. The program executed the appropriate calculation for 25 of the 28 supported questions. The network data and optical budget parameters are synthetic. Questions do not modify the network or trigger additional training.

# Klin ML 0.4 · Outage Simulation and Backup Routes

**Open the interactive overview of 99 scenarios** · Guide and limitations · Example service table

In the synthetic network, a failure of cable T1 affects two services. A failure of trench TR01 affects four services because the same trench also carries a cable serving two splitter branches. Klin proposes two available backup paths through J6. For the remaining two services, no suitable backup routes are recorded in the inventory.

A web browser is sufficient to view the HTML report. To execute commands from the `klin-ml` directory, Linux x86-64, GNU Make, a C compiler (`cc`), the Python 3.10+ standard library, and Klin installed in `../klin` are required.

```sh
make ops-demo
python3 tools/ops.py examples/resilience restore trench:TR01 fiber:B1b:11
python3 tools/ops.py examples/resilience backup TRUNK-A --json
make ops-evaluate
```

| Command | Description |
| --- | --- |
| `make ops-demo` | Checks trench outages, backup availability, fiber occupancy, and confirmed findings. Writes two GeoJSON layers to `build/`. |
| `make ops-map` | Rebuilds the interactive diagram of the synthetic network. |
| `make ops-train` | Creates a 0.4 candidate from model 0.3 and replaces only `models/splices-v4.bin`. |
| `make ops-evaluate` | Compares models using held-out confirmations and an older synthetic test. |
| `make ops-benchmark` | Benchmarks the core engine on 1,152,000 section–fiber pairs using GNU `/usr/bin/time`. |
| `make ops-test` | Tests simulation, capacities, and isolated training in debug and release modes. |

Model 0.4 is a candidate for splice review. Its suggestions do not modify the network. Route availability and independence are determined only from recorded fibers and shared physical infrastructure. For the earlier network and tools, see the following sections.

# Klin ML 0.3 · Transport Fiber-Optic Network

Klin traces fibers between central offices through multi-cable splice closures, splitters, and optical distribution frames (ODFs). Calculations use recorded splice connections. A separate Transformer identifies suspicious fiber pairs for review. These commands continue to use model 0.3.

**Open the local interactive network diagram** · Data and algorithms · GIS example

## Getting Started

Linux x86-64, GNU Make, a C compiler (`cc`), libc, libm, and Klin with its standard library are required. The default Klin path is `../klin`. To specify another location, use `make KLIN_ROOT=/path/to/klin gis-demo`. If the `klinc` executable is missing, Make builds it from the Klin source code.

Commands must be executed from the `klin-ml` directory. The GIS adapter and tests require Python 3.10+ with its standard library. All models are already trained. A web browser is sufficient to view the generated HTML network diagram.

```sh
make gis-demo
python3 tools/gis.py examples/transport corridors CA CB
python3 tools/gis.py examples/transport trace CC T2a 49
make gis-review
```

In the synthetic network, all 672 paths between CA and CB pass through splice closure J1. Grouping paths by network sections reveals five distinct routes. To explore branching, open `reports/transport.html` and select **Splitter 1:2**. The diagram uses local Klin results for the synthetic network.

| Command | Description |
| --- | --- |
| `make gis` | Builds the core engine and two ML 0.3 programs. |
| `make gis-demo` | Displays the network overview, splice closure J1, route groups, and examples. Writes `build/branches.geojson`. |
| `make gis-map` | Rebuilds the example diagram in `reports/transport.html`. |
| `make gis-review` | Displays ML warnings for ordinary splice connections in J1. |
| `make gis-train` | Trains a new model and replaces only `models/splices-v3.bin`. |
| `make gis-evaluate` | Measures missed swaps and false warnings on synthetic examples. |
| `make gis-test` | Tests the network, data formats, both execution modes, and training in a temporary directory. |
| `make gis-benchmark` | Benchmarks the Klin core engine on two long chains. Requires GNU `/usr/bin/time`. |
| `make test` | Tests all twelve versions while preserving existing models. |

# Klin ML 0.2 · Routing Through Two to Eight Splice Closures

```sh
make routes-demo
printf '1 31845672 53278146\n' | ./build/trace
```

The first number represents the input fiber. Each subsequent group of eight characters describes one splice closure. The character position identifies the input, while the character value identifies the output.

| Step | Record | Interpretation | Result |
| --- | --- | --- | --- |
| First splice closure | `31845672` | Position 1 contains the number 3 | 1 → 3 |
| Second splice closure | `53278146` | Position 3 contains the number 2 | 3 → 2 |

```text
model=1 -> 3 -> 2
verified=yes status=connected output=2
```

For a fiber without a continuation, enter `-` at the corresponding position. The following query terminates at the second splice closure.

```sh
printf '1 31845672 53-78146\n' | ./build/trace
```

```text
model=1 -> 3 -> -
verified=yes status=open splice=2
```

The program also independently traces the entered connections. The `verified=yes` indicator confirms only that the model output matches the provided input. The accuracy of field records must be verified separately.

| Command | Description |
| --- | --- |
| `make routes-demo` | Runs three examples using the model stored in `models/routes-v2.bin`. |
| `make routes-evaluate` | Evaluates complete routes on 3,072 held-out queries. |
| `make routes-train` | Trains from scratch and replaces only the 0.2 model weights if validation accuracy reaches 95%. |
| `make routes-test` | Tests gradients, topology, CLI functionality, and 0.2 training in a temporary directory. |
| `make routes-benchmark` | Measures training time, routes per second, and peak RSS using GNU `/usr/bin/time`. |
| `make test` | Tests all twelve versions without modifying saved models. |

## Training Method, Limitations, and Measurements for Model 0.2

# Klin ML 0.1 · Finding the Port of an Individual Fiber

The trained weights are stored in `models/ports-v1.bin` and remain separate from the routing model weights.

```sh
make demo
printf 'A 3 B 1 C 4 D 2 izlaz C\n' | ./build/predict
make evaluate
```

The first query requests the port associated with fiber B and expects `port=1`. The second requests the port associated with fiber C and expects `port=4`. The `softmax` value represents the probability assigned by the model to the selected token. It is not calibrated for operational decisions in the field.

Enter four pairs in the order A, B, C, D. Assign each fiber a different number from 1 to 8. At the end, add the word `port` or `izlaz`, followed by the letter of the requested fiber. The program reads one query from standard input until the end of the input stream. Do not enter the answer.

| Command | Description |
| --- | --- |
| `make` | Compiles the model training, prediction, and testing programs. |
| `make ports-test` | Tests mathematical operations in debug and release modes, then trains and tests the model in an isolated directory. |
| `make train` | Starts a new training run and replaces `models/ports-v1.bin` after successful saving. |
| `make evaluate` | Loads saved weights and evaluates predictions on the test dataset. |
| `make benchmark` | Measures training and evaluation performance using a temporary model copy. Requires GNU `/usr/bin/time`. |
| `make clean` | Removes `build/` while preserving the model. |

## How We Train Model 0.1

- **ml** contains matrix operations, RMSNorm, tanh, stable softmax, cross-entropy, causal attention, and Adam with gradient norm clipping.
- **transformer/model.kln** defines two Transformer blocks, each with two attention heads, a model width of 16, a feed-forward layer width of 32, and a context length of 12 tokens. The model has 4,880 `f32` parameters. Both token embeddings and positional embeddings are learned.
- **ports/data.kln** splits synthetic data, generates examples, and validates queries. The vocabulary contains 8 numbers, 4 fiber labels, 2 query words, and 2 boundary tokens.
- **ports/task.kln** calculates next-token loss across all 12 positions. The correct answer has a weight of 1, while the remaining 11 positions have a combined weight of 0.25. During evaluation, the model receives only 11 input tokens, ending with the question. It selects the answer from all 16 tokens.
- **train.kln** performs 600 Adam steps, each using 8 examples sampled with replacement. The learning rate is 0.003 for the first 500 steps and 0.001 for the remaining 100 steps. The initial random seeds are 20261214 for parameters and 91671 for examples.
- **ports/checkpoint.kln** stores 19,520 bytes of model weights in little-endian format, including a version header and an FNV-1a checksum. The file is intended for inference. Optimizer state is not saved.

## Dataset Split

There are 70 sets, each containing four distinct ports. Each set produces 24 assignments to fibers. All 24 assignments from the same set belong to the same dataset split. For each assignment, there are four questions and two ways to formulate each question.

| Dataset | Port Groups | Assignments | Possible Queries |
| --- | ---: | ---: | ---: |
| Training | 54 | 1,296 | 10,368 |
| Validation | 8 | 192 | 1,536 |
| Test | 8 | 192 | 1,536 |

Training uses 4,800 randomly selected examples. Validation and testing evaluate all queries in their respective datasets. The number of correct answers is balanced across all ports. Randomly selecting one of eight numbers produces an average accuracy of 12.5%, while selecting one of the four listed numbers produces an average accuracy of 25%. Directly reading the value associated with the specified letter solves this strictly defined task with 100% accuracy.

## What This Experiment Demonstrates

The results and evaluation methodology show that the implementation learns to retrieve the requested value from previously unseen combinations. The fiber order and question format remain unchanged. The model does not yet process unrestricted natural language, GIS geometries, or real network topologies. Predictions do not trigger automatic training.

Evaluation using real-world data should rely on anonymized GIS topology. When working with real data, entire routes or locations should be held out for testing. Corrections confirmed by a domain expert can be incorporated into the next version of the training dataset. Each new model version should be compared with its predecessor using the same held-out examples.

# License

See licensing and attribution for code, models, examples, and documentation.
