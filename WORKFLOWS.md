# Klin ML 1.0 · Integrated GIS workflows

## Quick start

Follow the [installation notes](README.md) and run the following from `klin-ml`. The model files are included.

```sh
make workflow-demo
make ask
```

Ask one question at a time. The default [resilience network](examples/resilience) and the [four-center trunk network](examples/trunks) are synthetic. English is primary. Serbian Latin and Cyrillic are supported.

| Network | Question | Operations |
| --- | --- | --- |
| resilience | If cable T1 breaks, which services are affected and which independent backup paths are available? | Find affected customers and services, propose disjoint fiber assignments, estimate optical margins and check the actual splices. |
| resilience | Can we reroute all affected services without sharing a trench if cable T1 fails? | Also exclude trenches used by an earlier backup in this scenario. |
| trunks | Check J20 for suspicious splices. | Read the closure inventory, summarize cable sections and review the site's splices. |
| trunks | Which fiber should K1b 500 connect to at J20? | Check the section end and predict a possible peer. |
| trunks | Analyze all transport cables between central offices CA and CD, identify suspicious splices and suggest alternative fiber routes. | Group recorded routes, review only their exact fiber pairs and report whether service backups can be verified. |

For the last three questions, start `make ask SOURCE=examples/trunks`. To inspect the data behind an answer, use a single request with JSON output.

```sh
python3 tools/assistant.py --json 'If cable T1 breaks, which services are affected and which independent backup paths are available?'
python3 tools/assistant.py --source examples/trunks --json 'Check the splices along the paths that connect CA and CB.'
python3 tools/assistant.py --lang cyrl '/oporavak T1'
```

Use `/restore T1`, `/restore TR01` or `/restore fiber 15 T1a` to simulate a single incident directly. Serbian aliases include `/oporavak` and `/spojevi`. Direct commands bypass the language classifier. Use `/reset` to clear conversational context. As with earlier versions, explicit short follow-ups such as “What about TR01?” reuse the last successful natural-language request. Workflow responses carry multiple outputs and cannot be saved as single-intent training labels or bookmarks.

## Interpreting the T1 example

The failure affects TRUNK-A and TRUNK-B. The two simulated backups have different fiber numbers. Both traverse cable B1, closure J6 and trenches TR12 and TR13, so a single additional failure could disrupt both.

| Service | Proposed path | Length | Estimated loss | Margin after reserve |
| --- | --- | ---: | ---: | ---: |
| TRUNK-A | CA → B1a#2 → J6 → B1b#11 → CB | 9,600 m | 3.68 dB | 11.32 dB |
| TRUNK-B | CA → B1a#4 → J6 → B1b#9 → CB | 9,600 m | 3.68 dB | 11.32 dB |

The [planner](tools/planning.py) applies the [existing independence constraints](OPERATIONS.md) against each primary path. It holds selected fibers in memory for the duration of the calculation. The service order in `services.csv` determines priority. The greedy algorithm does not guarantee a globally optimal assignment. For the second question in the table above, TRUNK-A gets the first available path and TRUNK-B has no verified backup under the extra trench constraint. The extra constraint recognizes a few explicit phrasings such as “without sharing a trench” and “bez zajedničkog rova”. Check `result.plan.distinct_trenches` in JSON.

Optical estimates reuse the service parameters in `optics.csv` with the proposed path length and actual join types. A negative margin is flagged and missing parameters leave the estimate unavailable. The proposals are based on recorded topology and capacity. The optical and splice checks are advisory. Verify assumptions and field records before implementation. No fiber is reserved and no connection is changed.

## Evidence and limitations

- The [workflow classifier](workflow.kln) chooses among `single`, `restore`, `inspect`, `peer` and `corridor_review`. The [assistant](tools/assistant.py) uses the [0.8 model](CONTEXT.md) for ordinary questions. Explicit workflow terms trigger the new classifier. A score below 0.70, incompatible identifiers or an ambiguous workflow can cause a refusal. A score is uncalibrated. The classifier supports fixed operations, with a 23-word normalized limit. It does not produce arbitrary plans.
- Each workflow reloads the inventory. If the topology or ID catalog changed since the session started, restart the session. Supply [GIS records](GIS.md), [services, assets and capacity](OPERATIONS.md) and optional optical parameters as needed. The four-center example lacks service data. Its 287 CA–CD paths form two physical corridors. The assistant cannot infer free capacity from that fact.
- [Route review](graph_splices.kln) verifies each supplied pair against the same recorded graph and scores each distinct traversed splice once. It counts express joins, patches, splitter branches and insufficiently supported splices separately. The same J20 record can be relevant to CA–CB and irrelevant to CA–CD. A full site review has a wider scope. Consult the [graph guide](GRAPH.md) for training, confidence thresholds and abstention behavior.
- JSON reports the selected operation, classifier, steps, entities and results. Check `incident.unknown` for uncertain impacts, `plan.unresolved` for services without backups and `plan.shared_risks` for common infrastructure. The graph candidate flag selects a locally trained splice model. The language candidate flag concerns ordinary questions only.

## GIS output

```sh
python3 tools/assistant.py --geojson '/restore T1' > build/t1.geojson
python3 tools/assistant.py --source examples/transport --geojson 'Can you flag the unusual splices inside closure J1?' > build/j1.geojson
```

Open the [included T1 layer](reports/workflow-t1.geojson) in a GIS. Style features by `role`. Affected and proposed routes have a line per section and service. Corridor reviews include grouped sections. Site and review points use the recorded site coordinates. Peer predictions remain properties and do not create new links. Sources without coordinates cannot be exported. Use `--json` for the full diagnostics. Shell redirection replaces an existing destination, so use a new file for each export.

## Reproducibility and measurements

| Command | Action |
| --- | --- |
| `make workflow-demo` | Run a cable failure, a corridor review and a missing peer query. |
| `make workflow-data` | Export the deterministic training set to `build/workflow-train.tsv`. |
| `make workflow-train` | Start from `models/language-v8.bin` and replace only `models/workflows-v10.bin`. |
| `make workflow-evaluate` | Report raw workflow classification and guarded dispatch, including declined cases. |
| `make workflow-test` | Run the integration tests, compare debug and release behavior and retrain in a temporary directory. |
| `make workflow-benchmark` | Measure five fresh CLI processes per request with GNU time. |
| `make test` | Run all twelve phases. |

The [generator](tools/workflow_data.py) uses [workflow templates](examples/language/workflows.txt) plus ordinary questions from the 0.8 corpus. Each of five categories has 140 English, 20 Serbian Latin, 20 Serbian Cyrillic and 20 mixed examples. The native trainer keeps the 0.8 tokenizer and the three-block, 24-wide Transformer architecture, resets the output weights and fine-tunes the full encoder and five active outputs. Five shuffled epochs use 625 Adam updates. The original 0.8 and 0.9 checkpoints remain separate.

The [50 evaluation questions](examples/language/workflow-test.tsv) are disjoint from training after parsing. The classifier selected 45 of 50 categories correctly. The end-to-end assistant applies wording and object checks and sends ordinary requests to the earlier classifier. On this set, 46 requests reached the expected category and four were declined. The category `single` measures handoff to an existing operation. Separate integration tests assert service IDs, fiber numbers, shared risks, optical estimates, warnings, missing records and GeoJSON features.

| Request | Expected category reached | Declined | Wrong category |
| --- | ---: | ---: | ---: |
| Ordinary question | 9 | 1 | 0 |
| Recovery | 10 | 0 | 0 |
| Closure review | 8 | 2 | 0 |
| Peer prediction | 9 | 1 | 0 |
| Corridor review | 10 | 0 | 0 |

This is a small synthetic development set. The dispatch checks were refined during development. These scores cannot establish field reliability or the correctness of every generated answer. Validate with independent networks and real operator questions before field use.

One local release fine-tuning run took 19.98 s with a peak RSS of 6,592 KiB. The stage-two compiler produced identical weights. The [CLI benchmark](tests/workflow_benchmark.py) includes Python startup, model loading, parsing, native calls and JSON output. The table reports the median time and the highest per-process RSS recorded by GNU time, not a sum of simultaneous process memory.

| Request | Median elapsed | Peak RSS |
| --- | ---: | ---: |
| T1 restoration plan | 133.9 ms | 25,304 KiB |
| J20 inspection | 138.4 ms | 25,192 KiB |
| K1b#500 peer | 111.6 ms | 25,008 KiB |
| CA–CB corridor review on trunks | 153.4 ms | 26,636 KiB |
