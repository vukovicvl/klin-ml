# Klin ML 1.1 · Compare recovery plans

## Start locally

Use the [build requirements](README.md) and run these commands from `klin-ml`. The models are included. The examples use synthetic records.

```sh
make plans-demo
make ask SOURCE=examples/trunk-plans
```

In the session, compare the first three cases, then check how the trench rule changes the second case.

```text
/compare K1 vs TR20 vs K1+R1
/policy TR20
/why AD-1 R3a 48
/exit
```

Open [the interactive report](reports/trunk-plans.html) in a local browser. Select a scenario and then a service to see the primary and proposed fibers, optical margin and rejection counts. The report works offline. Its schematic uses the [four-center topology](examples/trunk-plans) with illustrative positions. This network extends the [splice example](examples/trunks) with two closures, secondary routes, civil infrastructure, capacity, service records and optical parameters.

| Failure | Customers | Services | Proposals | Unresolved |
| --- | ---: | ---: | ---: | ---: |
| Cable K1 | 3 | 4 | 4 | 0 |
| Trench TR20 | 4 | 5 | 5 | 0 |
| Cables K1 and R1 together | 3 | 4 | 1 | 3 |
| TR20 with separate backup trenches | 4 | 5 | 1 | 4 |

K1 has 864 fibers and K2 has 576. They share TR20 on the approach to J20. A trench failure affects CD-1 in addition to the services affected by K1. Every proposed backup traverses TR40, even those using different cables and different closures. With trench separation, AB-1 takes priority and the other four services have no verified proposal. The splice review flags the deliberately swapped K1b#300 to K1c#301 record at J20. Verify the original record before acting on a prediction.

## Ask a question

Start `make ask` without a source to use [the default inventory](examples/resilience). English is primary. Serbian Latin and Cyrillic are supported. Force a reply language using `--lang en`, `--lang latn` or `--lang cyrl`.

| Question on the default network | Direct command |
| --- | --- |
| Compare outages on cable T1 and trench TR01. | `/compare T1 vs TR01` |
| What happens if T1 and B1 fail together? | `/simulate T1+B1` |
| Compare recovery for T1 with and without separate trenches. | `/policy T1` |
| Why was section E1a rejected as a backup for TRUNK-A? | `/why TRUNK-A E1a` |
| Why was fiber 4 on B1a not selected for TRUNK-A? | `/why TRUNK-A B1a 4` |

- `/compare` accepts two to eight distinct cases separated by `vs`. Use `+` to combine up to eight distinct failures in one case. Every case starts with the same inventory. A proposal in one case leaves all other cases unchanged.
- `/simulate` combines two to eight failures. Use `/restore T1` for a single failure. `/policy` compares one failure or one group of failures under the standard and separate-trench rules.
- Use typed names to resolve overlapping IDs, for example `/compare cable:D1 vs section:D1`. Use explicit groups for fiber failures. In `/compare T1 vs T1+fiber:B1b:11`, removing B1b#11 shifts TRUNK-A to B1a#4 and leaves TRUNK-B without a proposal.
- Natural comparisons treat each asset as a separate failure. Natural policy questions take one asset. For combined groups or ambiguous wording, use the direct commands. They bypass the plan classifier while retaining inventory and type checks.
- Run two to six independent questions with `/run` and a vertical bar or use “and then” between full questions. Each question starts with empty context. A command, incomplete follow-up or failed operation prevents a combined response. A batch cannot save a label or a bookmark. Use individual questions for [review and learning](CONTEXT.md).

```text
/run How many free fibers are on B1b? | What is the optical budget for TRUNK-A? | Check J1 for suspicious splices.
Uporedi prekide na T1 i B1.
Шта ако истовремено пукну T1 и B1?
/uporedi T1 vs TR01 vs T1+B1
/simuliraj T1+B1
/politika T1
/zasto TRUNK-A B1a 4
/pokreni Koliko je slobodnih vlakana na B1b? | What is the optical budget for PON-1?
```

## Read a decision

`/why SERVICE [SECTION [FIBER]]` or `/why SERVICE CABLE` runs a standalone backup search without outages or earlier assignments. The [Klin search](gis/resilience.kln) chooses the shortest eligible path across the whole network. A section, cable or fiber restricts only the evidence shown. Ties retain the first eligible route visited. In the example, E1a shares trench TR01 with the primary route, disqualifying all 144 paths through it. B1a#3 leads to reserved B1b#10. B1a#4 is eligible and ties the selected B1a#2 route at 9,600 m.

The evidence counts complete paths between the endpoints. One path can fail multiple checks. Each nonzero reason includes an example section and fiber, possibly on the far side of a splice. Missing primary inventory, no matching path, rejected paths, a longer eligible path and a tie have different outcomes. For the actual outage decisions, use `result.scenarios[].plan.decisions` in JSON. This includes failures and temporary assignments in service order.

```sh
python3 tools/assistant.py --json '/why TRUNK-A B1a 3'
python3 tools/assistant.py --json '/policy T1'
python3 tools/assistant.py --geojson '/compare T1 vs TR01 vs T1+B1' > build/comparison.geojson
```

Open the [example GeoJSON](reports/compare-t1-tr01.geojson) in a GIS. Filter by `scenario` and `role`. Features contain recorded geometry, failure IDs and the trench setting. The collection also includes summaries, unresolved services and uncertain impacts for cases with no features. Sources without coordinates support JSON and the terminal. The four-center example has no geographical coordinates.

Changes are relative to the first case. A lost proposal refers to a service that remains affected and now lacks a route. Unknown impacts are tracked separately. The [planner](tools/planning.py) processes services in CSV order, temporarily excluding occupied fibers and optionally trenches used by previous proposals. This greedy search can miss a better global assignment. Distinct trenches can still share other risks. A proposed path can have missing or negative optical margin. Inspect `summary.unknown_margin`, `summary.negative_margin`, `plan.shared_risks`, `incident.unknown` and `graph.warnings` before drawing conclusions. [Optical estimates and splice predictions](WORKFLOWS.md) are advisory. No route is activated or reserved.

## Model and measurements

The [Klin trainer](workflow.kln) starts from the [0.8 Transformer](CONTEXT.md) with three blocks, three attention heads per block and a fixed 768-token vocabulary. It resets the readout and fine-tunes five classes for five epochs, using 625 Adam updates in batches of eight. The [1,000 questions](examples/language/plans.txt) include 200 per class. Each class has 140 English, 20 Serbian Latin, 20 Serbian Cyrillic and 20 mixed examples. Ordinary examples come from the earlier workflow corpus. The loader rejects normalized overlaps with the evaluation data.

Natural questions with planning cues require agreement between the classifier, wording and typed identifiers, with a minimum score of 0.70. Scores are uncalibrated. The limit per question is 512 UTF-8 bytes, then 23 words and 256 bytes after normalization. Other questions follow the previous dispatch. Batches use explicit separators. The assistant supports fixed local operations. It cannot generate arbitrary procedures or learn automatically from production traffic.

| Class | Test questions | Correctly routed | Declined | Misrouted |
| --- | ---: | ---: | ---: | ---: |
| Ordinary | 10 | 10 | 0 | 0 |
| Compare | 10 | 10 | 0 | 0 |
| Simultaneous | 10 | 8 | 2 | 0 |
| Trench policy | 10 | 10 | 0 | 0 |
| Explanation | 10 | 10 | 0 | 0 |

The raw classifier chose the intended class on 47 of 50 [held-out questions](examples/language/plan-test.tsv), including 32 of 35 English questions and all 15 other questions. An ordinary route question bypassed the new classifier in the assistant. Two simultaneous-failure questions were declined. The resulting 48 of 50 measures operation selection. It does not establish field accuracy, route feasibility or behavior on unseen networks. These are small development measurements. Synthetic integration tests separately check exact fibers, shared risks and missing records.

Local Linux x86-64 measurements used an Intel Core i7-6820HQ. Times include starting the CLI, loading models, GIS operations, applicable splice checks and writing JSON. Each row shows the median time and highest peak RSS from five fresh processes.

| Example and request | Median ms | Peak RSS KiB |
| --- | ---: | ---: |
| Default, compare T1 and TR01 | 142.6 | 25,580 |
| Default, simultaneous T1 and B1 | 128.9 | 25,580 |
| Default, compare trench rules | 132.2 | 25,628 |
| Default, explain E1a | 118.2 | 25,568 |
| Four centers, compare trench rules for TR20 | 169.2 | 25,472 |

Native training on prepared inputs took 21.11 s with peak RSS of 6,592 KiB. The stage-two Klin compiler produced identical assembly for both changed programs and an identical checkpoint. The 136,985-byte [plan model](models/plans-v11.bin) has SHA-256 `a1f7e8a92b7339adb1872e332767f068f7d9158b9a40b2c5ded3b0887ac7819a`.

| Command | Purpose |
| --- | --- |
| `make plans-data` | Export training rows to `build/plans-train.tsv`. |
| `make plans-train` | Rebuild `models/plans-v11.bin` from `models/language-v8.bin`. |
| `make plans-evaluate` | Measure raw classification and guarded routing. |
| `make plans-test` | Test GIS decisions, isolation, debug bounds and training in a temporary directory. |
| `make plans-benchmark` | Time the full CLI with GNU time. |
| `make plans-report` | Recreate the offline example in `build/trunk-plans.html`. |
| `make test` | Run all twelve phases. |
