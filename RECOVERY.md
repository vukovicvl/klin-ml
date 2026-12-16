# Klin ML 1.2 · Global recovery assignments

## Try a trench failure

Run these commands from `klin-ml` after following the [build instructions](README.md). The [allocation example](examples/allocation) contains synthetic sites, service records, optical assumptions and coordinates.

```sh
make recovery-demo
make ask SOURCE=examples/allocation
```

In the session, try one request at a time.

```text
Optimize recovery for trench TR01.
Optimize recovery if P1 and P2 fail together.
/optimize TR01 --separate-trenches
/optimize TR01 + fiber:X1a:7 --require-margin
Optimizuj oporavak za TR01.
Оптимизуј опоравак за TR01.
/optimizuj TR01 --separate-trenches --require-margin
/exit
```

The direct commands accept one to eight distinct failures joined with `+`. Use `cable:ID`, `section:ID` or another typed reference to resolve ambiguous names. Specify fiber failures as `fiber:SECTION:NUMBER`. Put flags at the end. English is primary. Serbian Latin and Cyrillic work with automatic language detection or `--lang latn` and `--lang cyrl`. Direct commands bypass classification and validate the inventory identifiers. Existing [1.1 scenarios](PLANS.md), `/restore` and `/why` retain their earlier behavior.

## What changes

Open [the interactive comparison](reports/allocation.html) in a local browser. Switch on separate trenches to inspect the two assignments. Both methods use the same failures, capacity, optical rules and trench setting.

| Service | Greedy | Global | Global with separate trenches |
| --- | --- | --- | --- |
| WEST-1 | X1a#7 → X1b#138 | Y1a#1 → Y1b#1 | Z1a#1 → Z1b#1 |
| EAST-1 | Unresolved | X1b#138 → X1a#7 | X1b#138 → X1a#7 |
| WEST-2 | Y1a#1 → Y1b#1 | Y1a#2 → Y1b#2 | Y1a#1 → Y1b#1 |

When TR01 fails, the primary paths on P1 and P2 are affected. EAST-1 cannot use Y1 or Z1 because they share TR03 and TR04 respectively with its own primary path. Only one X1 path is available. Its ends have different fiber numbers, and either direction consumes the same physical capacity.

The global plan leaves X1 to EAST-1. The two western services receive different fibers in Y1 but share trenches TR03 and TR07. Requiring separate trenches moves WEST-1 to Z1. The extra distance costs 0.50 dB on WEST-1 and would cost 0.60 dB on WEST-2. The solver chooses the lower total loss. If X1a#7 also fails, neither plan can propose a verified backup for EAST-1.

## How the solver works

The [GIS traversal](gis/traversal.kln) streams all eligible terminal-to-terminal routes in mode 12. It applies the same recorded splice, free-capacity, failure, inventory and primary-independence checks as the standalone planner. There is no shortlist of the first few routes. The [adapter](tools/optimization.py) groups parallel paths with identical section sequences and join counts. It checks exact membership by section and fiber, including reversed traversals. A group has the capacity of its distinct end-to-end paths. Each selected path is expanded into actual fibers and checked for overlap. Splitter routes remain ineligible. The solver cannot add an unrecorded splice.

The [native Klin solver](optimize.kln) seeds its search with a feasible plan in service order, using the shortest eligible option first. It explores services with fewer choices first. At each step it computes an optimistic bound by letting all remaining services independently choose their best currently available route. It prunes a branch only when that bound cannot improve on the incumbent. The selection criteria are applied in this order.

1. Maximize the number of affected services with a proposal.
2. At equal coverage, favor the earliest service in `services.csv` where the covered sets differ.
3. Minimize the number of proposals with unknown optical margin.
4. Minimize total estimated loss, rounded per path to the nearest millidecibel.
5. Minimize total route length in meters. Retain the first plan found for exact ties.

Coverage takes precedence over priority. One early service can be left unresolved if doing so allows more services to receive routes. Check service order before interpreting the result. The priority rule is per service. Customer counts are reported separately.

Known negative margins are excluded from both plans. A zero margin passes. A missing, duplicate or unusable optical record leaves the estimate unknown. By default the route can still be proposed and is marked unverified. Use `--require-margin` to require known nonnegative margins. The earlier planner treats estimates as advisory, so its results can differ from this comparison's baseline. The optional `--separate-trenches` prevents sharing a recorded trench between backups. Other infrastructure such as a closure can still be shared. Splice model warnings are advisory. Review the inventory and optical assumptions before operational use.

## Inspect the results

```sh
python3 tools/assistant.py --source examples/allocation --json '/optimize TR01'
python3 tools/assistant.py --source examples/allocation --geojson '/optimize TR01 --separate-trenches' > build/allocation.geojson
```

The [example GIS layer](reports/allocation.geojson) uses recorded coordinates. Filter on `method` (`greedy` or `global`), `role`, `scenario` or `service`. For topology-only inventories such as [the four-center example](examples/trunk-plans), use JSON. The assistant does not reserve capacity, change connections or store the comparison as a training label.

- `result.scenarios[0]` holds the greedy baseline. `result.scenarios[1]` holds the joint assignment and its changes relative to the baseline.
- `plan.decisions` distinguishes physical rejection counts, unknown or negative margins, admissible routes and conflicts with other proposals. `blocked_by` lists services occupying saturated resources. `shortest_m` concerns structural eligibility before optical checks. `selected_m` describes the assigned route.
- `incident.unknown` keeps services with uncertain civil impact separate. The search includes only confirmed affected services. Inspect `plan.shared_risks`, `summary.unknown_margin` and `graph.warnings`.
- `result.search.status` is `optimal` when the search proves the objective for the supplied candidates. At the default limit of 1,000,000 availability probes, `limited` returns the best feasible plan found, including the baseline if no improvement was found. The proof covers only the recorded network and modeled constraints.

A request supports up to 512 affected services, 250,000 grouped options, 500,000 resource IDs and 2,000,000 option-to-resource references. The native protocol uses positive signed 32-bit path lengths in meters and 64-bit cost totals. The existing [GIS limits](GIS.md) apply to each enumeration. Excess input produces an error. The workload can grow exponentially for many competing corridors.

## Language evaluation

The [Klin Transformer](workflow.kln) reuses the 0.8 vocabulary and three-block encoder. Training resets the output head and fine-tunes six classes for five epochs, 750 Adam updates with eight examples per batch. The corpus retains the original 1,000 questions and adds 200 [optimization examples](examples/language/recovery.txt). It contains 840 English, 120 Serbian Latin, 120 Serbian Cyrillic and 120 mixed questions. The model file has 136,988 bytes.

Optimization wording invokes the six-class checkpoint. The assistant requires a matching prediction with score at least 0.70 and compatible identifiers. Other questions use the earlier classifiers. The model recognizes a bounded set of requests. Routing accuracy measures selection of an operation, independent of how many services are recovered.

| Synthetic evaluation | Raw classifier correct | Assistant correctly routed | Declined | Wrong operation |
| --- | ---: | ---: | ---: | ---: |
| 50 previous questions and 10 new development questions | 55/60 | 57/60 | 3 | 0 |
| 20 additional optimization questions | 19/20 | 19/20 | 1 | 0 |
| Total | 74/80 | 76/80 | 4 | 0 |

The assistant routed 28 of 30 optimization requests. Two simultaneous-failure questions and two optimization requests were declined. The [previous set](examples/language/plan-test.tsv) and [development questions](examples/language/recovery-test.tsv) informed template selection. The [additional questions](examples/language/recovery-extra.tsv) were written after training. A dispatch rule was then corrected to allow the noun “assignments” while still blocking the instruction “assign”. These are development measurements. The dataset builder checks normalized disjointness from training. Further validation on independently collected operator queries and networks is needed.

## Reproduce the tests

| Command | Purpose |
| --- | --- |
| `make recovery-data` | Export the 1,200 training rows into `build/recovery-train.tsv`. |
| `make recovery-train` | Rebuild `models/recovery-v12.bin` from `models/language-v8.bin`. |
| `make recovery-evaluate` | Evaluate the six-class model and assistant separately. |
| `make recovery-test` | Compare the solver with exhaustive enumeration, check full GIS requests and reproduce the checkpoint in temporary storage. |
| `make recovery-benchmark` | Run five fresh CLI processes per example with GNU time. |
| `make recovery-report` | Generate `build/allocation.html` for offline use. |
| `make test` | Run all twelve phases. |

The [solver tests](tests/recovery_test.py) compare solutions with exhaustive enumeration on 200 seeded small problems in both release and debug builds. The [larger benchmark](tests/recovery_benchmark.py) generates a temporary copy of the inventory. Sixty-four services have two available corridors and 64 depend on X1 alone. Each corridor has 64 free paths. The benchmark validates exact fiber uniqueness after expansion. These synthetic cases deliberately expose a weakness in greedy allocation. Improvements on a different network depend on its topology and constraints.

| Synthetic services | Greedy | Global | Eligible service/path combinations | Probes | Median ms | Peak RSS KiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 2 | 3 | 9 | 35 | 149.8 | 25,904 |
| 128 | 64 | 128 | 12,288 | 28,864 | 267.6 | 28,536 |

Measurements on an Intel Core i7-6820HQ under Linux x86-64 include process launch, language classification, route enumeration, both assignments, optical checks, splice review and JSON output. Peak RSS is the highest measurement across five runs. A separate native training run on prepared data took 30.77 s with peak RSS of 7,060 KiB. The checkpoint SHA-256 is `7d5b2369e2e13a1ad5cc45f8d56b7cf2f176133d13c085e4d53a3b6647eb9402`.
