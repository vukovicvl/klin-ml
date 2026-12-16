# Klin ML 1.2 preview · Model card

**Purpose.** Help fiber planners explore recorded networks. The system classifies questions, computes routes, compares alternative assignments and flags splice records for human review. Answers are constrained to supported operations. The system runs locally on Linux x86-64.

**Implementation.** [Klin Lang](https://github.com/vukovicvl/klin-lang) implements the Transformer, training routines, graph model, GIS traversal and global assignment solver. Python provides inventory adapters, validation, dispatch, the CLI and report generation. The [compiler revision](klin-compiler.rev) and [model checksums](models/SHA256SUMS) identify the build inputs.

**Training.** The recovery checkpoint uses a three-block Transformer, three heads per block, width 24 and a 768-token vocabulary. The [training recipe](tools/recovery_data.py) uses 1,200 synthetic examples in six classes, including 840 English, 120 Serbian Latin, 120 Serbian Cyrillic and 120 mixed questions. The model starts from the 0.8 encoder. Older requests use the corresponding [language](CONTEXT.md), [workflow](WORKFLOWS.md) and [scenario](PLANS.md) models. The [splice model](GRAPH.md) is separate.

**Evaluation.** The recovery classifier selected the expected class on 74/80 development questions. The full assistant routed 76/80 correctly and declined four. These scores measure intent selection. They do not measure field accuracy. Some questions informed model or rule selection. See the [evaluation breakdown and limitations](RECOVERY.md#language-evaluation). The [NDFF example](examples/ndff/README.md) checks three published distances separately.

**Limits.** Errors in identifiers, occupancy, splices or optical parameters affect conclusions. Missing records can leave impact uncertain. Confirm the proposed routes and margins against current inventory and field measurements before use. Inspect `result.search.status` for the proof status of the global assignment. The solver can stop at its search limit. It never provisions connections or reserves fibers.

**Data and feedback.** Reviews require explicit confirmation. Keep local candidate models and private network records on your machine. Share only synthetic, reproducible examples through the [contribution process](CONTRIBUTING.md). Community training runs in a separate workspace and does not replace the shipped model.

**Reproduce.** Follow [setup](README.md), then run `make recovery-evaluate`, `make recovery-test` and `sha256sum -c models/SHA256SUMS`. Full source and artifact reuse terms should be checked in the license distributed with the release. The NDFF example carries [separate attribution](examples/ndff/README.md).
