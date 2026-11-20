# The two deliberate mismatches

During the first GPU runs, two specs were run that should be refused before
any question is sent: one declaring the wrong weights hash, one the wrong
prompt hash (each set to 64 zeros). Both were refused, by `hermeval run`,
with the fix to apply.

The two specs were made on the pod for the test and not kept, so they are
not here. What hermeval printed for each, copied unchanged from the pod's
log (also in the `gpu-pod-logs.tar.zst` asset of the
[v0.2.0 release](https://github.com/bharatsikka/hermeval/releases/tag/v0.2.0),
), is:

| File | Refused because |
|---|---|
| [mismatch-weights.log](mismatch-weights.log) | the engine loaded weights with `weights_sha256` `28f5b919…` (the 1.5B fp16 weights), the spec declared 64 zeros |
| [mismatch-prompt.log](mismatch-prompt.log) | the rendered prompts hash to `5251c0c1…` (the `text_sha256` every engine received), the spec declared 64 zeros |

In the run's log both lines are followed by `exit 1 (expected 1)`. Their
`hermeval check --json` output was not recorded. New tests of this kind
were part of the [next GPU experiments](../../review-gpu/README.md) (E7),
which keep their specs and checklists ([results](../../review-gpu/RESULTS.md#e7-misconfigurations-caught)).
