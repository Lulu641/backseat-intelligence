# Roadmap and evaluation

## Release gates

Close the [device and privacy checks](verification.md) before tagging the first release. Improve live synchronization and cancellable processing, especially during local transcription. Add explicit retention limits and an OS-encrypted archive option. Review eligibility and approval for official in-app ChatGPT sign-in before building a credential lifecycle.

## Follow-up work

1. Add OS-native window selection and an opt-in browser integration with an explicit tab grant. Avoid requesting broad history access.
2. Evaluate contiguous timestamped audio blocks, batched transcription and local acoustic-event classifiers. Benchmark full-text search before adding embeddings.
3. Offer an evidence review step for model-suggested concepts and contradicted predictions. Keep decisions reversible and distinguish statements supplied by the user.
4. Package signed distributions after platform testing. Keep the data format exportable independently of provider choice.

## Does experiential memory help?

Create a consented corpus of original synthetic sequences with known timestamps, delayed callbacks, changed rules and held-out scenes. Publish the generator seed, event IDs, answer key and question schedule. Keep future events unavailable during evaluation.

Run the same model, task order permutations, prompt and token budget in three conditions. Give one baseline only the current observation and recent context. Give the second retrieved observations. Give the third retrieved observations plus earlier evidence-linked reflections. Reset all state between runs. Log model identifier, transport, hardware and cache state. Repeat each condition across seeds and report paired differences with bootstrap confidence intervals.

| Outcome | Measurement |
| --- | --- |
| Delayed recall | Correct answers by elapsed time and scene distance |
| Predictions | Timestamped pre-outcome Brier score, coverage and abstentions |
| Context | Blinded rubric for causal or temporal links across scenes |
| Grounding | Fraction of claims supported by cited evidence and citation accuracy |
| Spoilers | Mentions of unseen ground truth per question, with a first-viewing ablation |
| Transfer | Accuracy on a new scene governed by a previously learned rule |
| Cost | Median and p95 time to first result, model calls, CPU time, peak memory and retained bytes per hour |

Separate media decode, retrieval and model latency. Record failures and missing evidence. No advantage over a baseline has been established.
