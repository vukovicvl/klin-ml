# Klin ML 0.7 · Operator guide

## Start a session

Run the commands from `klin-ml` on Linux x86-64. You need GNU Make, cc, libm, Python 3.10 or later with SQLite, and the Klin compiler and standard library in `../klin`. Set `KLIN_ROOT` to change the compiler location. The trained models run offline.

```sh
make english-demo
make ask-v7
```

Enter one question per line. The default [example network](examples/resilience) is synthetic.

| Try this | What the example shows |
| --- | --- |
| How many free fibres are on B1b? | Fibers 9 and 11 are free. Fiber 10 is reserved. |
| What about E4b? | The follow-up keeps the capacity question. This section has 12 reserved and 12 blocked fibers. |
| Trace fiber 501 from CA through T1a | The path reaches CB on T1b, fiber 501, after 6,900 m. |
| And fibre 49? | The same start and section now lead to fiber 145 on T1b. |
| Which cables enter closure J1? | Three cables meet at four section ends. |
| Which routes connect CA and CB? | The network contains 900 paths grouped into six routes. |
| How many free fibers are there between CA and CB? | There are 290 free paths with continuity along the entire route. |
| Who loses service if cable T1 breaks? | Two recorded services and two customers are affected. |
| Find an alternative fiber route between CA and CB | Proposals are computed individually and may share a spare fiber. |
| What is the optical budget for PON-1? | Estimated loss is 7.40 dB. The receive power is −4.40 dBm and the margin after reserve is 17.60 dB. |

Use `/reset` to clear the active question and `/exit` to leave. A failed new question clears the previous context. If an ID has multiple meanings, provide its type, such as “section D1” or “cable D1”. Ask one short question with at most 11 words after entity extraction. Raw input is limited to 512 UTF-8 bytes. Short follow-ups work through explicit patterns.

The assistant favors English for ambiguous inputs. Both “fiber” and “fibre” work. It recognizes Serbian Latin and Cyrillic automatically. Use `--lang en`, `--lang latn` or `--lang cyrl` to force the language of an answer. This setting controls presentation independently of intent classification.

```sh
python3 tools/assistant.py --model v7 'Koji kablovi ulaze u spojnicu J1?' --lang en
python3 tools/assistant.py --model v7 'What is the optical budget for PON-1?' --lang cyrl
python3 tools/assistant.py --model v7 'Trace fiber 49 from CC via F1' --json
python3 tools/assistant.py --model v7 --source examples/transport/network.geojson '/graph J1'
```

JSON output includes the requested model, classifier used, intent, softmax score, entities and computed result. A low-confidence Serbian query can use the 0.6 classifier. The score is a model output and can be wrong even when close to one. A single failed query returns exit code 2 and writes the error to stderr. Interactive mode continues with the next question.

## Save and replay a network query

Bookmarks are opt-in. To check a recurring question, enter these lines in a session.

```text
How many free fibers are on B1b?
/remember west
/memory
/exit
```

Start `make ask-v7` again and use `/recall west`. The program reloads the network and computes an up-to-date result. A changed topology blocks replay. A change in fiber occupancy is picked up on the next recall. Use `/forget west` to remove that bookmark.

The local SQLite file `local/network-memory.sqlite3` stores a name, operation, typed object IDs, source-path hash and topology fingerprint. It does not store the answer or conversation. Moving the source to a different path creates a separate namespace. Bookmarks may contain sensitive identifiers. Keep this file local. A recalled query cannot be submitted as an operator training example.

## Review a classification

The available intent labels are `capacity`, `trace`, `closure`, `corridors`, `outage`, `backup`, `budget` and `other`. Use `/review` to inspect the exact phrase and label. A manual correction runs a new calculation after object and operation checks. An unsupported request can be labeled with `/correct other`. No GIS record is edited.

Try the following in a fresh session. The included 0.7 checkpoint rejects this wording before correction.

```text
I need a backup to keep TRUNK-A running
/correct backup
/review
```

Check the proposed 9,600 m route via J6. If the intent is correct and the displayed phrase is suitable for training, enter `/confirm` and then `/exit`. These commands also have Serbian aliases `/ispravi`, `/pregled` and `/potvrdi`. Confirmation stores the normalized words and label in `local/intent-reviews.sqlite3`. Recognized network IDs and fiber numbers are stripped. Unrecognized names can remain, so remove sensitive details before confirming a phrase.

```sh
make english-learn
make english-evaluate
make ask-v7-candidate
```

Each run starts from the standard 0.7 checkpoint and uses the local confirmed phrases, including compatible older reviews. At most 896 distinct reviews fit in one run. Duplicate reviews have no extra weight. Conflicting labels and evaluation questions are rejected. The result is `models/language-v7-candidate.bin`. The default `make ask-v7` continues to load the standard checkpoint.

## Inspect a closure and learn from field observations

Use `/graph J1` for the section ends, connected neighbors, counts of joined fibers and a list of splice pairs flagged for review. The JSON result contains both orientations of every recorded range. For example, T1a#49 leads to T1b#145. F1#49 has two outgoing branches on F2. J6 uses reverse numbering. Adjacency comes from validated link records. The splice classifier separately flags unusual pairs using local neighborhood features. A flag calls for verification.

To use an authorized, de-identified network, replace the example path with a local directory. Keep customer names and addresses out of practice datasets. The training command also works with a GeoJSON file and its companion CSV files.

```sh
make network-learn SOURCE=examples/resilience
make ask-v7 SOURCE=examples/resilience
```

The basic network uses `sites.csv`, `sections.csv` and `links.csv`. A GeoJSON file can supply the sites and sections. The operational queries also use the services, capacity, civil infrastructure and optical data in the [example directory](examples/resilience). Preserve the headers and referential relationships. Unknown fiber state does not count as free. Optical parameters are per service. Replace the example inputs with measured values before interpreting budgets.

The [observations table](examples/resilience/observations.csv) lists the site, section, fiber, verified peer, status and partition. Use disjoint sites for `train` and `test`. Pending records are skipped. The adapter sends numeric topology and labels to the existing Klin splice trainer. It writes a separate candidate under `local/networks/<topology fingerprint>/models/` using the 0.4 splice format. The `/graph` command labels the candidate when present. This only changes the diagnostic review for that network. It does not modify the language model, link records or routing decisions.

On the example network, 11 confirmed training observations at J1 and 12 evaluation observations at J2 were eligible. One pending record was skipped. The adapted reviewer flagged both known mismatches with zero false positives on those 12 observations. This small synthetic example is a pipeline check. No real customer data was used.

## Model and reproducibility

The [English question patterns](examples/language/english.txt) add US and UK terminology. The [corpus builder](tools/english_data.py) combines 240 earlier questions and 2,960 generated variations. Each of the eight intents has 280 English, 40 Serbian Latin, 40 Serbian Cyrillic and 40 mixed examples. The totals are **2,240 English, 640 Serbian and 320 mixed**. These are variations of synthetic question families. The builder checks normalized phrases against held-out questions, including forms with recognized identifiers removed.

The [Klin trainer](train_dialog.kln) learns a fresh 768-token byte-pair vocabulary and initializes new weights for 0.7. [Six shuffled epochs](language/english.kln) present all 3,200 questions once per epoch in batches of eight. Some longer examples lose one random word for training. The decoder has two blocks with two attention heads per block. Input vectors are pooled over subwords. The full intent checkpoint is 72,795 bytes.

The [separate reply decoder](language/reply.kln) is a small autoregressive Transformer. It generates six tokens for English outage counts and per-section capacity summaries. Inputs describe the topic and two count categories. All 18 combinations of zero, one and plural counts are used for training and exhaustively checked. This checks a closed grammar. It does not measure language generalization. The decoder must produce the correct quantifier, noun and stop sequence. The renderer inserts actual counts and identifiers from the calculation. Invalid output or missing reply weights trigger a deterministic fallback. Other answers use templates. The reply checkpoint is 19,540 bytes.

| Command | Action |
| --- | --- |
| `make english-data` | Export the exact training rows to `build/english-train.tsv`. |
| `make english-train` | Rebuild the two standard 0.7 checkpoints from scratch. |
| `make english-evaluate` | Compare 0.6, 0.7 and any reviewed 0.7 candidate on the same questions. |
| `make english-test` | Check isolated retraining, language support, graph, bookmarks, confirmations and corrupt weights. |
| `make english-benchmark` | Measure the native classifier using GNU `/usr/bin/time` and temporary model files. |
| `make test` | Run tests for phases 0.1 through 1.2. |
| `make ask-v6` | Start the previous session interface. |

### Results

The [new test](examples/language/english-test.tsv) has 80 questions with the same language proportions as the training set. Ten are unsupported requests. The table measures the classifier on prepared text before the assistant checks keywords, identifiers and argument types.

| Group | 0.6 | 0.7 |
| --- | ---: | ---: |
| English | 42/56 | 54/56 |
| Serbian Latin | 8/8 | 7/8 |
| Serbian Cyrillic | 8/8 | 6/8 |
| Mixed | 8/8 | 8/8 |
| All | 66/80 | 75/80 |

The end-to-end check counts the type of GIS calculation that completed. Separate regression tests check selected routes, branch directions, counts and optical margins. Interface rules for capacity, shared paths and the noun “reserve” were refined after inspecting initial rejections on this set. Treat the final interface figures as regression results. The classifier weights were unchanged during those refinements.

| Network interface | 0.6 | 0.7 |
| --- | ---: | ---: |
| Correct operation on supported questions | 51/70 | 67/70 |
| Declined supported questions | 19 | 3 |
| Blocked unsupported requests | 8/10 | 10/10 |
| Incorrect operations | 2 | 0 |

The older 64-question dialog test gives a second comparison. English improved from 10/16 to 15/16. Serbian across both scripts fell from 28/32 to 23/32. The 0.7 interface can consult 0.6 for Serbian inputs below the 0.70 threshold. It used that fallback in six successful queries on the older set and none on the new one. The reviewed candidate runs independently. Results on real networks and user phrasing remain unverified.

A local run on an Intel Core i7-6820HQ took 28.7 seconds to train the intent model, with peak resident memory of 11,896 KiB. Median processing time for a batch of 256 questions was 171.09 ms across five runs, about 1,496 classifications per second with a peak of 3,112 KiB. Each batch repeats the older 64-question test four times. Timing includes native process launch, model loading, BPE and classification. Python preparation, optional fallback, GIS operations and reply generation are excluded.
