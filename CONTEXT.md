# Klin ML 0.8 · Longer questions about fiber networks

## Run locally

The trained model is included. Use Linux x86-64, GNU Make, cc, libm, Python 3.10+ with SQLite, and the Klin compiler and standard library in `../klin`. From `klin-ml`, run the demo and start a session.

```sh
make context-demo
make ask
```

Try the following lines on the [sample network](examples/resilience).

```text
I need to know how many fibers are still free on section B1b according to our current records.
What about E4b?
Can you tell me how many customers will lose service if the main cable T1 breaks?
Trace fiber 501 from CA through T1a
And fibre 49?
Koji kablovi ulaze u spojnicu J1?
/graph J1
/exit
```

The first question finds fibers 9 and 11 free. E4b has no free fibers. A cut on T1 affects two customers. The trace from fiber 501 ends at CB. Changing the starting fiber to 49 leads to fiber 145 on T1b.

Use `make ask SOURCE=/path/to/network` to load a local inventory. See [GIS input](GIS.md) and [operations data](OPERATIONS.md). The [NDFF example](examples/ndff) supports route checks without coordinates. Start with `make ndff-test`.

```sh
python3 tools/assistant.py --json 'Which cables enter closure J1?'
python3 tools/assistant.py --lang en 'Koliko je slobodnih vlakana na B1b?'
python3 tools/assistant.py --source examples/ndff 'Which routes connect N1 and N2?'
```

English is the default when detection is ambiguous. Force replies with `--lang en`, `--lang latn` or `--lang cyrl`. The assistant accepts one question at a time, up to 512 UTF-8 bytes before parsing and 23 words or 256 bytes after removing inventory IDs and fiber numbers. Longer inputs are rejected. Short follow-ups can reuse the last successful question. Use `/reset` to clear it. [Bookmarks and graph inspection](ENGLISH.md) continue to work.

## What the model learns

The [Klin Transformer](language/context.kln) selects one of seven read-only operations or an unsupported category. It can select outage impact, fiber capacity, backup routes, tracing, route corridors, splice inspection or optical budgets. The local GIS engine computes the actual values. Replies use templates and the existing [constrained English decoder](language/reply.kln) for selected counts. This is an intent classifier with limited conversational context. It cannot generate arbitrary answers or update the network inventory.

| Component | 0.7 | 0.8 |
| --- | ---: | ---: |
| Causal blocks | 2 | 3 |
| Attention heads per block | 2 | 3 |
| Width | 16 | 24 |
| Feed-forward width | 32 | 48 |
| Question words plus final readout | 11 + 1 | 23 + 1 |
| Stored floating-point parameters | 17,168 | 33,216 |
| Checkpoint including vocabulary and checksum | 72,795 B | 136,987 B |

Both sizes share [attention blocks and backpropagation](transformer/block.kln). The [trainer](train_context.kln) starts from a fixed seed, learns a fresh 768-token byte-pair vocabulary and averages subword vectors per word. The last position feeds an eight-class linear layer. Training takes four shuffled epochs, 3,200 Adam updates in batches of eight. The learning rate starts at 0.0018 and drops to 0.00045 for the final quarter. Some questions lose a random word during training.

The [generator](tools/context_data.py) retains the 3,200 questions from 0.7 and adds 3,200 examples. Each class has 560 English questions, 80 Serbian Latin, 80 Serbian Cyrillic and 80 mixed. This gives **4,480 English, 1,280 Serbian and 640 mixed**. Of the 6,400 normalized questions, 1,313 exceed 11 words. English additions come from [operational templates](examples/language/context.txt). The other groups add variations to existing questions. These are synthetic data with shared phrasing. Distinct normalized forms do not establish independent coverage of real operators' language.

## Evaluation

`make context-evaluate` reports raw top-choice accuracy and the outcome after parsing and checks separately. The language columns refer to the raw model. The two older sets fit both models. All 40 [new questions](examples/language/context-test.tsv) have 13–16 normalized words. They were written after training. The assistant rules were refined during evaluation, so these results are development measurements.

| Test | Model | English | Serbian Latin | Serbian Cyrillic | Mixed | Overall |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [Dialog](examples/language/dialog-test.tsv) | 0.7 | 15/16 | 10/16 | 13/16 | 15/16 | 53/64 |
| Dialog | 0.8 | 15/16 | 12/16 | 14/16 | 13/16 | 54/64 |
| [English-first](examples/language/english-test.tsv) | 0.7 | 54/56 | 7/8 | 6/8 | 8/8 | 75/80 |
| English-first | 0.8 | 54/56 | 8/8 | 7/8 | 8/8 | 77/80 |
| Long | 0.8 | 25/28 | 4/4 | 3/4 | 3/4 | 35/40 |

| Test | Model | Correct operation | Declined valid | Wrong operation | Blocked unsupported | Successful fallbacks |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Dialog | 0.7 | 53 | 3 | 0 | 8 | 6 |
| Dialog | 0.8 | 54 | 2 | 0 | 8 | 6 |
| English-first | 0.7 | 67 | 3 | 0 | 10 | 0 |
| English-first | 0.8 | 69 | 1 | 0 | 10 | 1 |
| Long | 0.8 | 31 | 4 | 0 | 5 | 0 |

The assistant checks the score, wording, object types and required inventory before a calculation. For a short input detected as Serbian, 0.6 can resolve a score below 0.70. A confident disagreement can be decided by 0.6 and 0.7 if both score at least 0.70 and the wording supports their choice. JSON identifies this case as `v6+v7` with the smaller score. The reviewed candidate runs on its own. Scores are uncalibrated. A correct operation measures dispatch only. Individual results require independent checks of the input facts and algorithms.

## Local review

No automatic training runs during a chat. To contribute a phrase, inspect the normalized text with `/review`. Use `/correct capacity` or another intent to correct the label if needed. Only use `/confirm` after checking the text for sensitive details. Names in free text can remain after ID removal. A confirmed phrase and intent go into `local/intent-reviews-v8.sqlite3`. The previous review database stays separate. The assistant rejects conflicting labels and evaluation phrases.

```sh
make context-learn
make context-evaluate
make ask-candidate
```

Training starts from the standard 0.8 weights and frozen vocabulary. Each batch combines six base examples with two confirmed examples. Up to 896 distinct reviews are accepted. The candidate is written to `models/language-v8-candidate.bin`. Repeating the command rebuilds it from the full set of confirmations. The default session continues to use `models/language-v8.bin`. Use `make ask-v7` or `make ask-v7-candidate` for the [previous version](ENGLISH.md).

## Reproduce the measurements

| Command | Action |
| --- | --- |
| `make context-data` | Export 6,400 questions to `build/context-train.tsv`. |
| `make context-test` | Run debug and release gradient checks, GIS reference checks, integration tests and temporary candidate training. |
| `make test` | Run all twelve phases together. |
| `make context-benchmark` | Compare native classification using existing weights. Requires GNU time at `/usr/bin/time`. |
| `make context-reproduce` | Train in a temporary directory, measure time and memory, then compare every byte with the supplied model. Requires GNU time. |
| `make context-train` | Replace the standard 0.8 checkpoint by training from scratch. |

Local CPU measurements include process launch, model loading and native output. Each row uses the median time and highest peak resident memory over five batches. The questions repeat within a batch. These figures exclude Python, GIS calculations, language detection, fallbacks and answer rendering.

| Model and batch | Median | Questions/s | Peak RSS |
| --- | ---: | ---: | ---: |
| 0.7, 256 dialog questions | 208.35 ms | 1,228.7 | 3,220 KiB |
| 0.8, same 256 questions | 429.64 ms | 595.8 | 3,860 KiB |
| 0.8, 160 long questions | 729.66 ms | 219.3 | 3,860 KiB |

A separate release training run took 140.25 s with peak RSS of 18,608 KiB. The stage-two Klin compiler produced an identical checkpoint after 140.74 s of training. The SHA-256 of the supplied model is `5fa174742ce180d72613690e11dcebb21652b520f2e0b86100c7f1bd867d3b8f`. Performance depends on the machine and load.
