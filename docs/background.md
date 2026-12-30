# Background: the research, what is verified, and related tools

The studies hermeval builds on, what our own runs found, which inputs hermeval verifies and which it only records, how it maps to the published recommendations, and how it relates to other evaluation tools. Back to the [README](../README.md).

## What the studies and our runs found

| Finding | Source |
|---|---|
| With weights, decoding settings and hardware fixed, the choice among five engines moved scores by up to 16.6 points (DeepSeek-R1-Distill-Qwen-7B on GSM8K). Almost all of it was Ollama's defaults: the other engines were within 0.2 points of each other, except LMDeploy, which added its own start token | [1] Table 1, §6.1 |
| Setting Ollama's repetition penalty to 1.0 recovered 11.7 points on that model (1.7 on Llama 3.1 8B); removing the start token Ollama adds even in raw mode recovered 7–8 points | [1] §6.1 |
| In bf16 under greedy decoding, batch size and the number and type of GPUs changed DeepSeek-R1-Distill-Qwen-7B's accuracy by up to 9% on AIME 2024 (30 questions, so a small-sample maximum); fp16 varied less, fp32 least. The authors propose LayerCast, which keeps weights in 16 bits and computes in fp32 | [2] |
| In a study of three ~1B models on one GPU, the variance between engines under deterministic decoding was roughly 39% of the variance seen with each engine's own defaults; the authors call this an approximation, not a causal decomposition | [3] §4.2 |
| Among 2,257 papers that ran models and released no code, 820 (36%) named the inference engine | [1] §7 |
| With 32 questions in flight, vLLM and SGLang changed 78–91% of answers and 6–20% of verdicts between repeats of the same run; their deterministic modes made ten repeats byte-identical, and gave the same answers at 1, 8 and 32 in flight (0 of 500 differed) | ours, GPU; review E4 |
| With one question at a time, only reused work (llama.cpp's prompt cache, vLLM's prefix cache at 1.5B, an Ollama model kept loaded) made answers change between repeats; turning it off made every answer repeat | ours, GPU |
| Ollama's default repetition penalty changed a third of its answers and a fifth of its verdicts against llama.cpp on the same weights (score −3.0 points, not significant on 500 questions; [1] found 11.7 on a reasoning model); set to 1.0 and reloaded per question, Ollama gave llama.cpp's answers byte for byte | ours, GPU |
| Across engines and precisions, no score difference was distinguishable on 500 questions after correction for several comparisons (paired 95% intervals up to −6.6 to +1.4 points; a difference needed about 4 points to be significant here, and about 6 to be found reliably), while 2–21% of verdicts differed; the upper end is vLLM with the hidden repetition penalty found in the second round (below), and without it vLLM differed from llama.cpp on 13.0%. The first runs used bf16 on vLLM and SGLang and fp16 on llama.cpp; with precision matched (review E1), llama.cpp in fp16 still differed from every other setup, its own bf16 included, on 12.6–13.0% of verdicts, while among vLLM, SGLang and the reference precision explained the differences (fp16 against fp32 0.4–1.2%, bf16 5.6–5.8%) | ours, GPU; review E1, E2 |
| The same chat template, applied by hermeval, gave the same 46,328 prompt tokens on all four engines | ours, GPU |
| Run again on a second RTX 4090 (another data center, driver and CPU) from the 0.3.0 tag, five of six setups gave byte-identical answers (13,500 answers); batching without a deterministic mode reproduced its disagreement rate (91%), not its answers | ours, GPU |
| On an A40 (Ampere) against an RTX 4090 (Ada), the transformers reference engine and vLLM's and SGLang's deterministic modes gave byte-identical answers; llama.cpp, Ollama and vLLM in fp16 differed on 0.4–1.4% of verdicts, vLLM in bf16 on 2.2–7.4%, every score equivalent within ±5 points (the margin is explained below). vLLM in bf16 also differed on 2.4% of verdicts between two A40 machines, where only its KV cache size differed | review E6 |
| vLLM applied the repetition penalty in Qwen2.5's `generation_config.json` (1.1 at 1.5B, 1.05 at 7B) unless started with `--generation-config vllm`, which cost 0.6–4.2 points; nothing but its log said so | review |
| llama.cpp and Ollama added a second start token to Mistral's and DeepSeek's prompts when given finished text; removing it moved the scores +3.8 and +2.7 points (not significant after correction) | review E3 |
| With a cache reusing work between requests, the order of the questions changed 17% of vLLM's answers (1.4% of llama.cpp's), but so did running the same order twice (60% for vLLM); with reuse off, order changed nothing | review E5 |
| On one engine, changing the prompt's format changed 17.4–21.6% of verdicts, and dropping "step by step" cost 5.0 and 8.4 points (significant); changing the engine on one format changed 12.6–13.0% | review E8 |
| Of five misconfigurations (wrong weights, short context, changed dataset, Ollama's default penalty, vLLM's prefix cache), `hermeval check` stopped or warned on each. lm-evaluation-harness, run against the same OpenAI-compatible server (`local-completions`, a mode in which it cannot see the weights), reported a score for each without a warning. Its `hf` and `vllm` modes load the weights themselves and record the model's revision; hermeval's check adds most in server modes | review E7 |
| On 378 MMLU questions against the same vLLM server, hermeval and lm-evaluation-harness picked the same choice on every one | review E9 |
| `hermeval suite core` against lm-evaluation-harness 0.4.13 on every question of GSM8K (1,319), ARC-Challenge (1,172) and MMLU (14,042), Qwen2.5-0.5B on the transformers reference engine (CPU): the same verdict and pick on every question (ARC by acc and acc_norm), identical log-likelihoods for all 60,855 choices, the same text for every GSM8K answer, so the same scores; all 59 runs *hermetic* | parity |

Our findings come from two GPU rounds and a CPU parity run. The first: 30
runs on one RTX 4090 and
six repeated on a second, Qwen2.5 1.5B and 7B, 500 GSM8K questions scored
zero-shot by the last number, with llama.cpp, Ollama, vLLM and SGLang (the
[GPU results](../experiments/feasibility/GPU-RESULTS.md)). The second,
which a review asked for ("review" above; see [About the
reviews](#about-the-reviews)): 57 specs on RTX
4090s and A40s, adding a reasoning model (DeepSeek-R1-Distill-Qwen-7B) and
a model whose template writes a start token (Mistral-7B-Instruct-v0.3),
the transformers reference engine, matched precisions and MMLU (the
[review's GPU results](../experiments/review-gpu/RESULTS.md), whose plan
stated each hypothesis before the runs). They show the tool working on
real engines; with two GPU types, three model families and two benchmarks,
they are still not general findings. The parity run ("parity" above) put
`hermeval suite core` and lm-evaluation-harness 0.4.13 through every
question of GSM8K, ARC-Challenge and MMLU on one CPU machine, with
Qwen2.5-0.5B on the reference engine (the
[parity results](../experiments/parity-core/RESULTS.md), whose hypotheses
were set before the run). See also the earlier [CPU
feasibility runs](../experiments/feasibility/README.md).

### About the reviews

"Review" and "review N" (in these pages and the changelog) are reviews of
hermeval written by an AI model, Claude, in sessions separate from the one
developing it. Each was asked to read hermeval as an evaluation
practitioner or a researcher would, against the literature and other
tools; some ran engines themselves, on the maintainer's computer or on
rented GPUs, and the parity run was checked by one against the raw files
with code of its own. hermeval itself was developed with the help of AI
models of the same kind, so the reviews can share its blind spots: they
do not replace review by people, and are not peer review. What they asked
for is meant to stand on its own: hypotheses written down before each run,
the raw answers and logs archived, and scripts that remake every table.

**"Equivalent" means within ±5 points, and that margin is wide.** The
second round's plan chose ±5 points because, with 500 questions and the
disagreement seen between engines, a paired test can reliably detect a
difference of about 6 points; a narrower margin could not have been met.
It was chosen for what the sample could show, not because 5 points is
negligible: on GSM8K most effects worth arguing about are smaller, [1]
found llama.cpp, SGLang and vLLM within 0.1 points of each other, and here
the doubled start token (+3.8) and llama.cpp's fp16 against bf16 at 7B
(+2.2, interval 0.2 to 4.4) would both count as "equivalent". Read every
"equivalent" in these results as "no difference detected; differences up
to about 5 points could not be ruled out". Showing equivalence within ±2
points would take all 1,319 GSM8K questions and more than one benchmark.

**[1]'s largest effects are on a reasoning model with long answers**,
where a repetition penalty and an extra start token compound over
thousands of tokens. Our runs use short GSM8K answers from small instruct
models (and one reasoning model), so smaller effects than [1]'s (the
DeepSeek penalty cost 3.7 points here against 11.7 there) are expected,
not a contradiction.

### What is verified and what is only declared

*Verified* means hermeval compares the spec with what the engine or the
file reports, and stops or warns on a difference. *Declared* means the
spec states it and the manifest records it, but nothing checks it.
*Recorded* means hermeval observes it and stores it, without a spec value
to compare with. *Not covered* means neither.

| Input | Status | How |
|---|---|---|
| Dataset | verified | the file's hash |
| Weights, llama.cpp and Ollama | verified | the file (llama.cpp `/props`) or blob (Ollama `/api/show`) the engine reports, hashed on this machine when the path is absolute and the engine is local; an order-independent GGUF hash, so llama.cpp and Ollama match on the same weights; what the engine says of its model (parameters, vocabulary, width, trained context) must agree with the file, or the run is refused |
| Weights, vLLM and SGLang | verified | the directory the engine reports (`/v1/models`, `/get_model_info`), hashed on this machine when the path is absolute and the engine is local |
| Weights, hosted services | not covered | the service does not expose them |
| What the engine does to the weights when loading (dtype conversion, quantisation on load, adapters, context overrides) | declared | `engine.flags`; options the engine reports are compared, and a contradiction stops the run |
| Engine on another machine | not covered | its files cannot be read from here, so its weights are not verified (a warning) |
| Chat template | verified | read from the model file and hashed; `prompt.chat_template_sha256` |
| Rendered prompt | verified | as tokens where the engine reports them (llama.cpp, vLLM); as finished text with `render = "hermeval"` on every engine; prompt token counts compared between runs |
| Engine version | verified | against the version the engine reports about itself |
| Engine build | verified when the engine runs on this machine | the executable of the process on the endpoint's port: in hermeval's shell, that shell's own Nix build of llama.cpp or Ollama (any Nix store path outside it); the environment installed from hermeval's uv lock file (vLLM, SGLang, the reference engine), with its installed packages compared with the lock; or the image of the container publishing the port, by digest (`engine.image`, read with docker or podman) |
| Sampling settings | sent | every request sends the declared settings and the neutral value of every other sampling setting the engine takes, so it has no default left to apply; a hosted service gets only the declared ones (see [the settings](outputs.md)) |
| Engine defaults | recorded | what the engine would apply; Ollama's repetition penalty is checked, and vLLM's sampling defaults (`--generation-config` on its command line, the model's `generation_config.json`) |
| Start token | verified on llama.cpp and vLLM, measured on SGLang, Ollama and hosted services | a prompt whose first two tokens are the same, then sent as tokens with one; on the others, the prompt token counts of short probes, and the text sent without the template's start token when the engine adds its own |
| Context length, slots, prefix cache | verified where reported | llama.cpp `/props`, vLLM `/v1/models` and `/metrics`, SGLang `/server_info` |
| SGLang's deterministic mode | verified | `enable_deterministic_inference` in its `/server_info` |
| vLLM's batch-invariant mode | verified on Linux, else declared | `VLLM_BATCH_INVARIANT` in the engine process's environment when hermeval can read it (same machine and user); otherwise `engine.flags` |
| Weights' precision | verified | read from the model file (`local.model_path`): GGUF tensor types, safetensors dtypes |
| Compute precision | verified for SGLang, else declared | SGLang's `dtype`; vLLM's `--dtype` in `engine.flags`; llama.cpp and Ollama compute in the weights' types |
| Attention kernels, CUDA graphs | verified where reported, else not covered | SGLang's `/server_info`; `VLLM_ATTENTION_BACKEND` in vLLM's process environment |
| Hardware: GPU, driver, processor, instruction sets | verified with `[hardware]`, else recorded | `[hardware]` against `nvidia-smi` (GPU names matched by their last words) and the processor's name and instruction sets (`cpu_features`, from `/proc/cpuinfo` or `sysctl`; on Arm Linux, which has no name there, its implementer and part codes); a different machine stops the run. Without a GPU, *hermetic* needs the processor named |
| Memory, the model's storage | recorded | they change timing (with Ollama reloaded before each question, an answer took 20.9 s on one machine and 4.4 s on another), not answers |
| Order of the questions, questions in flight | declared and recorded | `determinism.order` (file order, or shuffled with a seed) and `batching.concurrency`; the manifest records the order's hash |
| hermeval and its environment | verified for *hermetic* | version and commit recorded; pinned only when hermeval runs from the Nix store in its flake's shell at a clean commit, not from the environment variable alone |

### How hermeval maps to the recommendations

| Recommendation | Source | In hermeval |
|---|---|---|
| Report engine and version, model artefact and precision, hardware, decoding, template handling, optimisation settings, environment | [1] §8.1; [3] | The spec declares them; the manifest records what was observed; [the table above](#what-is-verified-and-what-is-only-declared) says which are checked |
| Release pinned environments | [1] §8.1 | A Nix shell at one nixpkgs commit; hash-locked installs for vLLM and SGLang; the commit in every manifest |
| Say how templates are handled ([1] applies the chat template outside the engine in its experiments, §4.2) | [1] | `render = "hermeval"` applies the model's own template and sends finished text; the rendered prompt is hashed (text and tokens) and can be pinned |
| Report the model artefact | [1] §8.1 | The weights file the engine reports is hashed; for GGUF, in a way that holds across llama.cpp's and Ollama's file layouts. bf16 safetensors and fp16 GGUF of the same model have different hashes |
| Report per-sample scores, for paired tests | [1] §8.1 | Every raw response is stored; the report gives paired comparisons |
| Report variance within an engine separately from differences between engines | [1] §8.1 | Repeats per spec; answers changed across repeats are reported |
| Report optimisation settings (caching, batching) | [1] §8.1 | `cache_prompt`, `cold_start` and `batching.concurrency` are spec inputs; vLLM's prefix cache is read from the engine and warned about |
| Disclose the full generation configuration; align hidden defaults | [1] §6.1, [3] | The engine's own defaults are recorded; unexplained prompt tokens are reported; a check warns about Ollama's repetition penalty, vLLM's sampling defaults from `generation_config.json`, and a doubled start token |
| Use deterministic decoding for comparisons between engines | [3] | The checklist warns when temperature is above 0 |
| Quantify backend sensitivity against a reference engine | [1] §8.1 | `hermeval reference-server`: Hugging Face transformers, one request at a time, fp32 by default, as engine `transformers` (run on an RTX 4090 and an A40 in the [review's GPU runs](../experiments/review-gpu/RESULTS.md#e2-against-the-reference-engine)) |
| Engine developers: provide deterministic modes | [1] §8.1 | hermeval uses vLLM's and SGLang's and checks whether repeats are identical |
| Hosted services: provider, exact model, date, API parameters, system fingerprints; routers: routing, provider per request, fallbacks | [1] §8.1 | Recorded for `hosted` runs; the report flags a fingerprint that changed |
| With sampling, report mean accuracy, answer length and error bars over several runs; for a single greedy run, use fp32 | [2] | Several seeds and repeats per spec; spread of score and of length. Precision is declared, not controlled |

The report's measures come from the same studies: disagreement rate,
divergence score, log-probability error, top-5 overlap and answer length
from [1]; the spread measures across runs from [2]; paired tests with
Benjamini-Hochberg correction, Cohen's kappa and the 5% "severe" share
from [3]; agreement across repeats is what [9] calls TARr and TARa. [1]
also measures time to first token, inter-token latency and throughput
(its Appendix B), which hermeval records for streamed runs.

## Related tools

hermeval is narrow on purpose: it checks and records the setup an
evaluation runs on, and compares setups. Broad evaluation frameworks run
many benchmarks and already record much of their own setup:

| | Seeds | Per-sample outputs | Response cache | Version and model recorded | Chat template | Asks the engine what it loaded |
|---|---|---|---|---|---|---|
| [lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) | `--seed` (Python, NumPy, torch, few-shot) | `--log_samples` | `--use_cache`, `--cache_requests` | harness commit, model revision and sha, task hashes, per-sample prompt hashes | `--apply_chat_template`, its hash recorded | no |
| [Inspect](https://github.com/UKGovernmentBEIS/inspect_ai) | in the generate config | full sample transcripts | per generate call | task, model, generate config, package versions | applied by the model provider | no |
| [HELM](https://github.com/stanford-crfm/helm)\* | fixed for in-context examples | per instance | request cache | run specs | per model deployment | no |
| [lighteval](https://github.com/huggingface/lighteval)\* | yes | per-sample details | – | model configuration and revision | yes | no |
| [OpenCompass](https://github.com/open-compass/opencompass)\* | yes | prediction files | – | configuration files | per model configuration | no |

\* From the projects' documentation, not checked field by field.

What hermeval adds is the last column, and what follows from it: the
weights file the engine reports is hashed and the run refused on a
mismatch, the engine's defaults and startup options are read and compared,
one chat template is applied for every engine and the rendered prompts
compared, and runs are compared answer by answer and token by token. As
far as we found, no other tool asks a running engine what it loaded, or
pins the engines themselves (llama.cpp and Ollama with Nix, vLLM and
SGLang with hash-locked installs). Related work on reproducible evaluation
includes the harness's own account [10] and a shared schema for
evaluation results [11].

hermeval runs the common kinds of task those frameworks run: generated
answers scored by a number, exact match, a regular expression, token F1,
ROUGE-L or BLEU, and multiple choice by letter or by answer probability
(acc and acc_norm). It can take an lm-evaluation-harness task file as the
task, for the common subset of its features (multiple choice by
probability; generate-until with exact match and regex filters), and
refuses the rest with the reason: tasks that run the harness's Python,
and other metrics. Few-shot examples work for both, drawn for harness
tasks as the harness draws them, and `hermeval parity` compares a run with
the harness's own, question by question. For the full catalogue, the
harness itself remains the tool, and hermeval works around it: it checks
the engine before a harness run and records what it found (`hermeval
harness`), reads the harness's samples so that its report compares harness
runs (`hermeval import-harness`), and exports results in the Every Eval
Ever schema [11] ([hermeval with lm-evaluation-harness](harness.md)). It does not run generated code, use a model as judge, or run
agentic tasks; [Agent runs](#agent-runs-planned) says what is planned for
agents and what is not. The studies it builds on [1, 2, 3] describe their
own experiments rather than a general tool.

## Agent runs (planned)

None of this is built yet; the plan is
[#148](https://github.com/bharatsikka/hermeval/issues/148). This section
says what each level will mean for an agent, so that no part of it claims
more than it checks.

**What hermeval will do, and what it will not.** It will run an
organisation's agent once per dataset row and check every model call the
agent makes, as it checks a model run today: the engine, the weights, the
settings, the system prompt and the tools offered. It will not become an
agent framework, a sandbox for running tasks (Inspect's area), or a hosted
dashboard for traces (as Langfuse and Phoenix are). Traces stay on the
machine they were made on.

**Why an agent needs more than a model.** An agent's answer depends on
inputs outside the model: the results of its tools (a search, an API, a
file, the clock), the agent's own code and framework, and how the engine
splits the model's raw output into thinking and tool calls (vLLM's
reasoning and tool-call parsers, or the chat template). A different parser
changes the final answer with no change to the model, so the parser's
options will be checked like any other engine option, and the raw output
kept beside the parsed one.

| Level | For an agent run |
|---|---|
| **declared** | the spec is complete; or the trace was imported from elsewhere (OpenTelemetry's GenAI traces, for example), so hermeval did not see the calls. An imported trace is never more than *declared* |
| **verified** | also: every model call hermeval saw matched the spec: the engine, the weights, the settings, the system prompt, the tools offered and the parser options. hermeval sees only the calls that go through it; it cannot show that the agent made no others |
| **hermetic** | also: the agent's own build is pinned and verified (a container image by digest, or a commit with its lock file, as for engines); its tool results are replayed from a recorded log; and repeats give identical traces |

**Tool results are never *verified*.** hermeval can record what a tool
returned and replay it, but it cannot check that a live result was right
or will be the same tomorrow. An agent run on live tools can therefore be
*verified* at most.

**Repeatability is reported as a step.** Agent runs diverge early, so a
yes or no says little. hermeval will report the first step at which two
runs, or two repeats, differ: a thinking text, a tool's name, an argument
or a tool's result.

**A judge's verdicts are reported apart.** A model used as judge, for
answers only a rubric can score, will be a pinned run like any other spec.
Its verdicts are never *verified*, they are shown separately from the
checks hermeval computes itself, and they repeat only as far as the
judge's own run does.

**Customer data.** Organisations' agent logs often hold it. Fields chosen
in the spec will be masked before anything is written, and masked values
stored as salted hashes or not at all, since a plain hash of a short value
(an email address, an id) can be reversed by guessing. Request headers are
never written.

**Benchmarks of tool use.** The checks hermeval will make of tool calls (a
tool called with given arguments, compared as parsed JSON; calls made
together compared as a set) are of the kind the Berkeley Function Calling
Leaderboard makes, and τ-bench evaluates agents over whole conversations
with tools. Before hermeval reports a number as comparable with theirs, it
will be compared with them; their data will be used only where its licence
allows commercial use.

## References

1. D. Pape, J. Evertz, L. Schönherr. "The Silent Hyperparameter: Quantifying
   the Impact of Inference Backends on LLM Reproducibility." arXiv:2605.19537
   (version 4, 18 November 2026; the figures quoted here are from it), 2026.
2. J. Yuan, H. Li, X. Ding, W. Xie, Y.-J. Li, W. Zhao, K. Wan, J. Shi, X. Hu,
   Z. Liu. "Understanding and Mitigating Numerical Sources of
   Nondeterminism in LLM Inference." arXiv:2506.09501, 2025.
3. S. Masoudian, P. Shafaei, M. Swain, M. Schedl. "What We Observe as LLM
   Behavior Can Be a Side-effect of Inference Backend." arXiv:2608.04714,
   2026.
4. L. Cooper, S. Jeong, H. Jeon, J. Young, H. Kim. "Accelerating the
   Mitigation of LLM Inference Nondeterminism Across GPU Architectures."
   arXiv:2609.25624, 2026.
5. R. Gond, A. K. Kamath, R. Ramjee, A. Panwar. "LLM-42: Enabling
   Determinism in LLM Inference with Verified Speculation."
   arXiv:2601.17768, 2026.
6. H. He and Thinking Machines Lab. "Defeating Nondeterminism in LLM
   Inference." Connectionism (Thinking Machines Lab blog), September 2025.
7. vLLM documentation, "Batch invariance"
   (https://docs.vllm.ai/en/stable/features/batch_invariance/).
8. "Towards Deterministic Inference in SGLang and Reproducible RL Training."
   LMSYS blog, 2025
   (https://www.lmsys.org/blog/2025-09-22-sglang-deterministic).
9. B. Atil et al. "Non-Determinism of 'Deterministic' LLM Settings."
   arXiv:2408.04667, 2024.
10. S. Biderman et al. "Lessons from the Trenches on Reproducible Evaluation
    of Language Models." arXiv:2405.14782, 2024.
11. J. Batzner et al. "Every Eval Ever: A Unifying Schema and Community
    Repository for AI Evaluation Results." arXiv:2606.14516, 2026.

hermeval uses the deterministic modes of [7] and [8] and checks whether
repeats come out identical; it does not implement deterministic kernels
[4, 5, 6].
