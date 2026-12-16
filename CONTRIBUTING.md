# Contribute to Klin ML

You can help with one fiber question, a network diagram expressed as synthetic CSV records, a failing test or a training experiment. Knowledge of [Klin Lang](https://github.com/vukovicvl/klin-lang) is optional for data contributions. English is the primary language. Serbian Latin, Cyrillic and mixed questions are welcome.

## Pick a first contribution

| What you can offer | What to send |
| --- | --- |
| A GIS question the assistant misunderstood | An issue with one synthetic question, the source folder, expected operation and actual response |
| A training example | A small UTF-8 file in `community/` and a comparison from the training experiment below |
| Fiber planning experience | A synthetic counterexample with exact section IDs, expected fiber assignments and a regression test |
| A code or speed improvement | A focused patch and the tests or measurements that demonstrate the change |

Use invented records. Keep real coordinates, customer details, production exports, local reviews, credentials and logs out of issues and pull requests. Removing names from a real route can still leave an identifiable network. Include the source and permission for any third-party material.

## Set up a fork

1. Fork the project on GitHub. Follow the [GitHub pull request workflow](https://docs.github.com/en/get-started/exploring-projects-on-github/contributing-to-a-project) if this is your first contribution.
2. In an empty parent directory on Linux x86-64, replace `YOUR_ACCOUNT` with the owner of your fork. See the [build requirements](README.md).

```sh
git clone https://github.com/vukovicvl/klin-lang.git klin
git clone https://github.com/YOUR_ACCOUNT/klin-ml.git
cd klin-ml
git -C ../klin checkout --detach "$(cat klin-compiler.rev)"
git switch -c data/backup-questions
make recovery-demo
```

## Train a candidate without editing code

Add a file such as `community/backup-questions.tsv`. Each line contains a label, language group, example folder name and original question separated by **one tab**. Use the [included example](community/recovery.tsv) as a format reference. The following command creates a new sample file in a fresh fork.

```sh
printf 'optimize\ten\tallocation\tCan we optimize recovery for the whole network after a cut in trench TR01?\n' > community/backup-questions.tsv
make community-check
make community-train
```

| Field | Accepted values |
| --- | --- |
| Label | `ordinary` for an earlier operation, `compare` for separate failures, `combined` for simultaneous failures, `policy` for trench rules, `explain` for a decision, `optimize` for a joint assignment |
| Language | `en`, `latn`, `cyrl`, `mixed` |
| Network | `allocation`, `resilience`, `trunk-plans` |
| Question | A natural question using an ID from that network, up to 23 normalized words and 256 normalized bytes |

Keep evaluation questions out of training. The checker removes network identifiers before looking for repeats. Replacing T1 with B1 alone produces the same training phrase. A reviewer still needs to check the label, language and meaning.

**What the experiment does.** The v1.2 trainer uses 200 examples per class. For each class there are 140 English, 20 Serbian Latin, 20 Serbian Cyrillic and 20 mixed slots. Files are processed in filename order, then line order. Each proposal replaces one slot from the end of the corresponding group in a temporary 1,200-row dataset. Excess rows fail validation. This preserves the training budget. Every trial starts from the same v0.8 encoder and trains the six-class recovery classifier. Only explicit optimization requests consult that classifier during normal use. Earlier operations continue to use their existing models.

The run writes `build/community/recovery-v12-candidate.bin` and `build/community/comparison.json`. Compare `correct` for the raw classifier with `routed`, `declined`, `wrong` and `optimize_routed` for the whole assistant. Use the same evaluation questions for both runs. Report any regression, even if the aggregate improves. A trial with unchanged scores can still provide useful evidence. Do not commit the binary or the build directory.

**Other local learning.** For everyday intents, use `make ask`, ask a question, inspect it with `/review`, optionally correct it with `/correct capacity` or another valid intent, then enter `/confirm` and `/exit`. Run `make context-learn` followed by `make ask-candidate`. This personal model is separate from the recovery experiment. The [graph guide](GRAPH.md) describes network-specific splice learning. No local feedback is uploaded automatically.

## Send a pull request

Run `make test` locally if possible. For an example-only contribution you can also run just `make community-check` and let the repository checks train the candidate. If you have no development environment, use the question issue template.

```sh
git add -- community/backup-questions.tsv
git diff --cached
git commit -m "Add a synthetic trench recovery question"
git push -u origin data/backup-questions
```

Open a pull request from that branch to `vukovicvl/klin-ml` on `main`. Include the expected operation, changes in the comparison and the candidate hash if you ran training. A maintainer may need to [approve a fork workflow](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/approve-runs-from-forks).

## How contributions reach a release

1. Review the diff for data provenance, duplicates, mislabeled questions, test contamination and changes to build or evaluation code.
2. Run the tests and train the combined proposals against the same baseline. Check new failures by language and operation. A green build alone does not establish a better model.
3. Merge approved source examples, tests and code. A merged TSV enters subsequent community experiments. Personal checkpoints remain local.
4. For a model release, freeze the selected examples in a versioned training recipe and record the input hash. Move approved examples out of the proposal pool when they enter the official corpus. Rebuild the checkpoint from source, run clean reproduction tests, review changed metrics and update the model card and checksums in a separate release pull request.

Git combines reviewed text changes. It cannot determine how to combine independently trained parameters. Klin ML has no automatic weight averaging, federated learning or automatic deployment. Only the maintainers select an official checkpoint.
