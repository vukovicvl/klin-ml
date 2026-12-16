# Klin ML 0.9 · Reviewing fiber splices with a graph neural network

The new [Klin model](gis/gnn.kln) scores existing splices and ranks possible peers. The [GIS engine](GIS.md) continues to trace only recorded connectivity. The [0.8 language model](CONTEXT.md) remains the default classifier for natural-language questions. Graph commands work directly with site IDs, section IDs and fiber numbers.

## Start with four central offices

Use the [installation requirements](README.md) and run these commands from `klin-ml`. Both trained models are included.

```sh
make graph-demo
make ask SOURCE=examples/trunks
```

The [trunk example](examples/trunks) is synthetic. Two trunks of 864 and 576 fibers pass through J10, J20 and J30. Two 144-fiber sections also meet at J20. The stored direction of K2b and K2c is reversed. Ranges can continue straight through, switch cables or run in descending order. The example has no coordinates or subscriber records.

| In the session | Expected behavior |
| --- | --- |
| `Which cables enter closure J20?` | Lists the four cable IDs and six section ends. |
| `/splices J20` | Counts direct joins by section pair and remote center. Reviews 1,295 splices and flags two records. |
| `/splices J20 K1b 300` | Finds K1c#301 in the inventory. The predicted K1c#300 is already occupied by K1b#301. |
| `/splices J20 K1b 500` | Proposes the open end K2c#77 in a descending range. |
| `/splices J20 K2c 77` | Recovers the same pair from the opposite side. |
| `Trace fiber 500 from CA through K1a` | Stops at the missing join at J20 after 8,200 m. |
| `/graph J20` | Runs the earlier section adjacency and Transformer review. |

Use `/spojevi` for Serbian Latin or start the assistant with `--lang cyrl` for Serbian Cyrillic. For structured output or a standalone review, run the following.

```sh
python3 tools/assistant.py --source examples/trunks --json '/splices J20 K1b 500'
python3 tools/splice_graph.py review examples/transport J1
python3 tools/splice_graph.py review examples/resilience J1 T1a 300 --json
```

## Reading a result

Each row in the center summary counts recorded one-to-one joins at the selected site, including express and patch connections. It does not measure available capacity or the number of customers. The engine follows both directions out of the site, up to 128 sections per side. A question mark means no unique remote center was found. Open paths, splitters, returns to the site, non-center terminals and the traversal limit can all produce this result. Splitter branches and open ends at the site have their own counts.

Only splice records get a mismatch score. A score of at least 0.90 triggers a review. The scores are uncalibrated. Unusual intentional designs can trigger a warning, and an open end can be intentional. Review the evidence and check the actual port assignment before using any suggestion. No function in this workflow changes joins, reserves capacity or updates a route.

The [native reviewer](graph_splices.kln) uses these steps.

1. Consider up to four neighboring fiber numbers in either direction on each section. Exclude every recorded join touching the proposed pair. At least three neighboring splice observations on each side are required to score a pair.
2. For each observed neighbor, pass a learned six-value message across its recorded splice. The ten inputs describe distance, section and cable relationships, numbering direction and alignment, remote-center agreement, capacity agreement and a constant. No raw inventory IDs enter the weights.
3. Aggregate messages along same-section neighbor edges. Update both endpoints with the same learned layer. Average their embeddings and score a match or mismatch. Reversing the two endpoints leaves the score unchanged.
4. For an individual probe or warning, project increasing and decreasing number sequences from the source neighbors. Rank at most 16 candidates. The winner needs three supporting neighbors, a match score of at least 0.85 and an advantage of at least 0.15 over the next scored candidate. A missing record additionally requires an open peer and a reciprocal prediction. On a recorded splice, any conflicting occupant is displayed. One-to-many connections, express and patch ends are excluded from prediction.

A probe examines one possible connection at a time. Several suggestions can compete for the same occupied end. There is no global rewiring plan. The center lookup cache holds up to 4,096 entries during one native command and checks the endpoint key on every hit.

## Supervised adaptation

Use a [network directory or GeoJSON file](GIS.md) with an adjacent `observations.csv` following the [field review format](OPERATIONS.md). The synthetic [resilience example](examples/resilience/observations.csv) includes separate training and test sites.

```sh
make graph-learn SOURCE=examples/resilience
make graph-evaluate SOURCE=examples/resilience
make ask-graph-candidate SOURCE=examples/resilience
```

In the last session, try `/splices J2`. The normal `make ask` session continues to use the supplied graph model. A standalone review can select the candidate with `--candidate`. In the assistant the equivalent option is `--graph-candidate`, separate from language adaptation.

The field reader ignores pending records, rejects duplicate observations and keeps a site in a single partition. Observations must pass the existing field eligibility checks. The graph trainer also requires enough neighboring information on both ends, with both matches and mismatches in the training sites. The label indicates whether the confirmed peer disagrees with the record. A confirmed label teaches the scoring function. It never writes an observed peer into the inventory.

Each run starts from `models/graph-v9.bin`. The candidate is installed atomically under `local/networks/<topology hash>/models/graph-v9-candidate.bin`. A changed inventory has a different hash. Changes to observations alone require running the learning command again. On the sample, nine matches and two mismatches train the candidate. One pending row is ignored. Both models detect the two mismatches in 12 eligible observations at J2 with no false alarms. This small example demonstrates the workflow. It cannot establish an improvement on operator data.

## Reproduction and measurements

| Command | Action |
| --- | --- |
| `make graph-train` | Rebuild and replace the standard 484-byte graph checkpoint. |
| `make graph-evaluate` | Compare the old and new reviewers on the same eligible synthetic records. Check field test rows if available. |
| `make graph-test` | Check all 116 gradients, repeat training in a temporary directory, test input validation, both compiled modes, language choices, isolation and predictions. |
| `make graph-benchmark` | Measure native process time and peak resident memory using GNU time. |
| `make test` | Run all twelve phases. |

The [generator](tools/graph_data.py) builds 18 training sites and six separate evaluation sites with different random seeds and fiber group lengths. It saves the intended map in memory before withholding rows and swapping peers. Records include reversed blocks, transitions between cables and short intentional exceptions. Only recorded pairs and their binary labels enter training. Adam uses 800 balanced batches of 16, sampling from 4,293 matches and 502 mismatches. Rebuilding with the stage-two Klin compiler produced the same checkpoint byte for byte.

### Detecting swapped records

There are 1,979 recorded splices on the evaluation sites. Both models can score 1,974. The table uses those shared records at the same 0.90 threshold. The earlier reviewer is the [0.3 splice Transformer](gis/patterns.kln).

| Reviewer | Detected swaps | Missed swaps | False alarms | Correctly unflagged | Precision | Recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.3 | 130 | 76 | 69 | 1,699 | 65.3% | 63.1% |
| 0.9 | 197 | 9 | 32 | 1,736 | 86.0% | 95.6% |

### Predicting a peer

The [evaluation script](tools/evaluate_graph.py) requests a prediction for every swapped input in the common set and every withheld input, including cases that did not trigger an alarm.

| Input | Correct peer | Wrong peer | No prediction | Total |
| --- | ---: | ---: | ---: | ---: |
| Swapped record | 181 | 3 | 22 | 206 |
| Withheld record | 70 | 0 | 15 | 85 |

These measurements are synthetic. Both partitions come from the same generator. Performance on irregular, sparse or incompletely surveyed field networks remains unverified.

### CPU and memory

Each [benchmark](tests/graph_benchmark.py) loads a complete synthetic inventory and reviews one hub with 576 fibers per arm. Timings include native startup, input parsing, scoring and output. The 0.9 run also resolves remote centers. Each row uses the median elapsed time and highest peak RSS of three runs. The benchmark uses regular connections, so it does not measure a heavy warning workload.

| Centers | Sections | Fiber sections | Hub splices | Model | Median | Peak RSS |
| ---: | ---: | ---: | ---: | --- | ---: | ---: |
| 6 | 12 | 6,912 | 1,728 | 0.3 | 1,105.1 ms | 2,668 KiB |
| 6 | 12 | 6,912 | 1,728 | 0.9 | 35.3 ms | 2,720 KiB |
| 20 | 2,000 | 1,152,000 | 5,760 | 0.3 | 4,611.2 ms | 34,248 KiB |
| 20 | 2,000 | 1,152,000 | 5,760 | 0.9 | 451.1 ms | 34,220 KiB |
