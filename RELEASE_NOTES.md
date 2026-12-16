# Klin ML v1.2.0-preview

Klin ML is a local assistant for optical network GIS. Its Transformer and route planner are built with [Klin Lang](https://github.com/vukovicvl/klin-lang). Python handles data integration and the command line.

- Compare recovery after a cable cut, a trench failure or simultaneous outages.
- Inspect proposed fiber numbers, shared risks, optical margins and reasons for rejecting a path.
- Try global assignment with separate backup trenches on a synthetic network.
- Add a synthetic question and train a local candidate without changing the released weights.

Start with `make recovery-demo`. The targeted three-service example finds three proposals with global assignment and two with greedy assignment. Results on other networks depend on inventory and topology. This preview requires human review and has no provisioning functionality.

**Contributors welcome.** Fiber planners, GIS engineers and language contributors can start with a single synthetic example. See `CONTRIBUTING.md`, `MODEL_CARD.md` and `RECOVERY.md` in the release. Keep real infrastructure and customer records private.
