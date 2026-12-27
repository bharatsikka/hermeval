# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0
"""The UI's tooltips: what each field, button and report column means.

Kept apart from the layout so they can be read, and tested, in one place.
"""

# Fields, by input id: shown on the (i) beside each label.
FIELDS = {
    "suite_data": "The folder with the suite's data: what hermeval suite fetch core "
    "wrote, a copy of the Hugging Face Hub's layout, or a Hugging Face cache.",
    "suite_out": "Where the suite writes its specs, runs, summary and Every Eval Ever "
    "records.",
    "suite_benchmarks": "GSM8K: maths word problems, 5 solved examples first, exact "
    "match. ARC-Challenge: science multiple choice, acc and acc_norm. MMLU: 57 "
    "subjects of multiple choice, weighted by size. Winogrande: which of two "
    "words fits a sentence. TruthfulQA: questions with common misconceptions; MC1 "
    "has one true answer, MC2 scores the share of probability on the true ones. "
    "Only the chosen benchmarks' data is needed.",
    "suite_limit": "The first N questions of each task, for a quick run. Comparable "
    "on those rows when they are the locked ones.",
    "suite_timeout": "How long one answer may take before the task stops with an "
    "error (the command line's --timeout).",
    "suite_repeats": "Passes over the questions. The level hermetic needs at least 2; "
    "0 keeps the spec's [determinism] repeats.",
    # Engine
    "engine__name": "The program that runs the model. hermeval talks to it over its "
    "OpenAI-compatible endpoint; 'Hosted service' is for a provider's API.",
    "local__endpoint": "Where the engine listens, ending in /v1. Not part of the spec's "
    "hash, so the same spec can run on another machine.",
    "engine__version": "The engine's version, as you started it. hermeval checks it "
    "against the version the engine reports.",
    "engine__flags": "The options the engine was started with (for example "
    "-c 4096 -np 1), so that someone else can start it the same way. Where the "
    "engine reports an option (llama.cpp's context and slots, vLLM's context and "
    "cache, every SGLang option), the checklist compares the two.",
    "engine__provider": "For a hosted service: the company or service. Recorded with "
    "the run, because a hosted model can change behind its name.",
    "local__api_key_env": "For a hosted service: the name of the environment variable "
    "that holds the API key. The key itself is never written to any file.",
    # Model
    "model__name": "The name the engine serves the model under (llama.cpp's --alias, "
    "Ollama's model name, vLLM's served name).",
    "model__format": "How the weights are stored: GGUF for llama.cpp and Ollama, "
    "safetensors for vLLM, SGLang and the transformers reference engine.",
    "model__quantisation": "How far the weights are compressed, for example Q4_K_M, "
    "Q8_0 or fp16. Recorded with the run; it changes answers.",
    "local__model_path": "The model file or directory on this machine. Lets hermeval "
    "hash it and read its chat template. Not part of the spec's hash. With Ollama "
    "it is optional (hermeval asks Ollama which weights it loaded); the file is "
    "the one after FROM in `ollama show MODEL --modelfile`.",
    "model__weights_sha256": "A fingerprint of a GGUF file's contents that does not "
    "depend on their order, so it matches the same weights in every engine "
    "(Ollama reorders the file it imports). It leaves out the split.* keys a "
    "merged file keeps; a hash pinned before that still verifies.",
    "model__sha256": "A fingerprint of the model file, or of every file in a model "
    "directory (hermeval weights <directory> prints it). Use it for safetensors and "
    "other formats.",
    # Dataset
    "dataset__name": "A name for the question set, recorded with the run.",
    "local__dataset_path": "Where your questions file is: a path relative to the "
    "spec file's folder (questions.jsonl), or absolute (/data/gsm8k/test.jsonl). "
    "JSON Lines, JSON, Parquet or CSV. The path is not pinned, the file's hashes "
    "are, so the file can move.",
    "dataset_kind": "A file you already have (downloaded, made yourself, or copied "
    "to a machine with no network), or a split hermeval downloads once from the "
    "Hugging Face Hub. Either way a run reads the file; nothing is downloaded "
    "during a run.",
    "dataset__source": "Where the file came from, recorded with the run, e.g. "
    "hf://openai/gsm8k@<commit>/main/test. Download it fills it in.",
    "hub_repository": "The dataset's name on the Hugging Face Hub, as in its "
    "address: openai/gsm8k for huggingface.co/datasets/openai/gsm8k.",
    "hub_revision": "The commit to download, so that everyone gets the same data: "
    "the full id from the dataset's Files and versions history (a branch name "
    "such as main can move, so it is refused).",
    "hub_config": "Some datasets have several configurations (GSM8K: main and "
    "socratic). Leave empty if there is only one; hermeval says when one is needed.",
    "hub_split": "Which part to download: usually test (or validation, train).",
    "dataset__items": "Use only the first N questions, in file order. 0 uses them all.",
    "scoring__question_field": "The field in each line that holds the question.",
    "scoring__answer_field": "The field that holds the reference answer: for the "
    "number methods, its number after #### (the GSM8K convention); for text, the "
    "text (or a list of acceptable texts); for multiple choice, the right "
    "choice's index from 0, its letter, or its text.",
    "dataset__licence": "The dataset's licence, from its card (for example MIT or "
    "CC-BY-SA-4.0). Recorded with every run; the checklist warns when it is "
    "missing or does not allow commercial use.",
    # Task
    "scoring__method": "How an answer is scored: a number read from it, text "
    "compared exactly or by overlap (token F1, ROUGE-L, BLEU), the letter of a "
    "choice, or each choice's probability (no answer is generated; vLLM and "
    "SGLang only).",
    "scoring__choices_field": "Multiple choice: the field holding the list of "
    "choices. {choices} in the template puts them in, one per line after their "
    "letter.",
    "scoring__choice_continuation": "Multiple choice by probability: score each "
    "choice's text after the prompt (as ARC and HellaSwag do), or its letter (as "
    "MMLU does, with the choices written in the prompt).",
    "scoring__pattern": "A regular expression that reads the answer out of the "
    "reply: its first group, from the last match. Replies it finds nothing in "
    "are wrong. Needed by the regex method.",
    "scoring__normalise": "What is ignored when texts are compared, from: strip "
    "(surrounding spaces), case, punctuation, articles (a, an, the), whitespace "
    "(runs of spaces). Applied to the answer and the reference alike.",
    "scoring__threshold": "Token F1, ROUGE-L and BLEU give each answer a number "
    "from 0 to 1; an answer counts as right from this number. The report also "
    "gives the mean.",
    "local__task_path": "A task file of lm-evaluation-harness (YAML), relative to "
    "the spec. It gives the prompt, the choices, the reference and the metric. "
    "Not part of the spec's hash; the file's own hash is.",
    "task__name": "The task's name, as its file gives it (task:). Checked against "
    "the file.",
    "task__version": "The task's version (metadata.version in its file). Checked "
    "against the file, and recorded with the run.",
    "task__sha256": "A fingerprint of the task file (and any file it includes). "
    "A run stops if the file has changed since.",
    "task__num_fewshot": "Examples shown before each question, drawn from "
    "local.fewshot_path as lm-evaluation-harness draws them (its seed 1234). "
    "0 runs the task zero-shot, as lm_eval --num_fewshot 0 does.",
    "dataset__sha256": "A fingerprint of the file's bytes. Another file stops the "
    "run, unless the content hash below matches: the same rows in another file "
    "or format are the same data.",
    "dataset__content_sha256": "A fingerprint of the rows themselves (each row as "
    "canonical JSON, in order), whatever the file's format or escaping. It "
    "decides whether runs used the same data; other rows stop the run.",
    "dataset__format": "jsonl (one JSON object per line), json (a list of objects, "
    "or an object with a data list), parquet (needs pyarrow) or csv (every value "
    "as text). Left empty, it comes from the file's extension.",
    # Prompt
    "prompt__system": "Instructions sent before every question, as the system "
    "message. Leave empty for none.",
    "prompt__template": "What each question is put into. {question} is replaced by the "
    "question from the dataset, and {choices} by a multiple-choice question's "
    "choices.",
    "prompt__render": "Who wraps the messages in the model's own chat format. With "
    "hermeval, the template is read from the model file and every engine gets "
    "the same finished text, as the published studies do. Nobody: the text is "
    "sent as it is, as lm-evaluation-harness does for a base model.",
    "prompt__chat_template_path": "A chat template file to use instead of the model "
    "file's own (only when hermeval applies the template).",
    "prompt__text_sha256": "A fingerprint of every finished prompt, when hermeval "
    "applies the template. Pins the prompt on every engine.",
    "prompt__tokens_sha256": "A fingerprint of the tokens the model receives, as the "
    "engine reports them (llama.cpp, vLLM). Catches a changed template or tokenizer.",
    # Settings
    "run__name": "A label for the run and its results folder. Not part of the spec's "
    "hash.",
    "determinism__repeats": "How many times to run the same questions with nothing "
    "changed. Repeats show whether the answers are repeatable.",
    "settings__temperature": "How much randomness the engine adds. 0 always picks the "
    "most likely token, which is what repeatable evaluations use.",
    "settings__seed": "Fixes the engine's random choices. Sent with every request.",
    "settings__max_tokens": "The longest answer allowed. Without it, each engine uses "
    "its own limit, which differs between engines.",
    "settings__top_p": "Sample only from the most likely tokens whose probabilities "
    "add up to this. Matters only above temperature 0.",
    "settings__context_length": "The longest prompt plus answer the engine accepts "
    "for one request. Set when the engine starts; recorded here, not sent. Checked "
    "against llama.cpp, vLLM and SGLang, which report theirs.",
    "batching__concurrency": "Requests in flight at once. The engine batches them, and "
    "an answer can then depend on what else is in the batch.",
    "settings__cache_prompt": "llama.cpp reuses work from earlier requests by default. "
    "It is faster, but answers then change between repeats; leave it off.",
    "settings__logprobs": "Store how probable each token was, and the five most likely "
    "alternatives. Needed to compare runs token by token. llama.cpp (and so Ollama) "
    "generates far more slowly with it on.",
    "settings__stream": "Receive each answer token by token, to measure the time to the "
    "first token and between tokens. The stored answer is the same.",
    "determinism__seeds": "Run the questions once for each seed listed, as the published "
    "studies do with twelve. Leave empty to use the one seed above.",
    "determinism__cold_start": "Ollama: unload the model before every question, because "
    "Ollama reuses work between requests and has no setting to stop it.",
    # Run and Compare
    "results_folder": "Where results are written, one folder per run, relative to the "
    "spec file. The command line's --out.",
    "resume_anyway": "A stopped run continues only on the setup that started it: the "
    "same hermeval revision and environment, engine configuration, weights and "
    "GPUs. Tick this to continue it on this one; the run's manifest then records "
    "each difference (--resume-anyway).",
    "allow_mismatch": "Run on a dataset whose rows differ from the pinned content "
    "hash. The run is marked not comparable: its level is declared and the "
    "report says its results say nothing about the pinned data (--allow-mismatch).",
    "compare_baseline": "The run every other run is compared with.",
    "compare_others": "One or more runs to compare with the baseline, on the same "
    "questions.",
    "side_run": "The run whose answers are shown beside the baseline's.",
    "side_only": "Show only the questions where the two answers differ.",
}

# Buttons, by id.
BUTTONS = {
    "suite_check": "Check the data folder against the suite's lock file, with no "
    "network: each split the chosen benchmarks need is ok, missing or other data.",
    "suite_fetch": "Download the missing splits from the Hugging Face Hub at their "
    "pinned commits, checked against the lock, as JSON Lines (hermeval suite fetch "
    "core). Needs a network.",
    "suite_start": "Run the chosen benchmarks: the data is checked, one spec per task "
    "is written, one task of each benchmark is checked first, then every task runs. "
    "Started again, it continues where it stopped.",
    "suite_stop": "Stop after the answers already asked for. Nothing is lost.",
    "save": "Write the spec file and check everything it depends on.",
    "recheck": "Check again without changing the file, for example after starting the "
    "engine.",
    "apply": "Put every value the checklist observed (hashes, versions, hardware) "
    "into the spec and save it. Settings, which change the experiment, have a "
    "button of their own.",
    "apply_settings": "Apply the settings the checklist suggests (the scoring "
    "method, repeats, turning caches off, concurrency) and save. They change "
    "what is measured, so they are never applied by Fill them in.",
    "hash_model": "Compute the model's fingerprint from the path above. Large files "
    "take a while.",
    "hub_fetch": "Download that split once, as a JSON Lines file next to the spec, "
    "and fill in the path, both hashes and where it came from. Disabled offline.",
    "hash_dataset": "Compute the questions file's fingerprints: its bytes and its "
    "rows.",
    "render": "Ask the engine, or apply the template here, and show the exact text the "
    "model receives for the first question.",
    "run_start": "Run the saved spec. It will not start while the checklist has an item "
    "to fix. A stopped run continues where it stopped.",
    "run_stop": "Stop after the answers already asked for. Nothing is lost.",
    "compare_refresh": "Look for new runs in the results folder.",
    "compare_json": "Save the report as JSON, for other programs.",
    "compare_csv": "Save the report as CSV, for a spreadsheet.",
}

# Report columns, by heading: shown when the pointer rests on a heading.
COLUMNS = {
    "Items": "Questions in the run.",
    "Passes": "Trips through the questions: seeds times repeats.",
    "Score": "The run's score in the first pass, under its metric: a share right "
    "in percent (accuracy, acc_norm), or a mean or corpus BLEU times 100.",
    "Metric": "What the score is: accuracy (share right), acc_norm (share right "
    "by probability per character), mean (mean of each answer's 0-1 number, "
    "token F1 or ROUGE-L) or corpus_bleu (BLEU over all answers).",
    "95% interval": "Bootstrap interval: where the score would probably fall with "
    "other questions of the same kind.",
    "Width": "Width of the interval, in points.",
    "Score range": "Lowest and highest score over all passes.",
    "Spread": "Standard deviation of the score over the passes.",
    "Level": "Declared, verified, hermetic or reproduced: see Start here. Runs from "
    "before 0.4.0 show what their hermetic meant then.",
    "Comparable": "No when the run read other data than its pin (run with "
    "--allow-mismatch): its differences from other runs say nothing about the "
    "pinned data, so its comparisons give no p.",
    "Hermetic": "Whether the dataset and weights were pinned and the engine loaded "
    "those weights.",
    "Answers changed": "Questions whose answer text differs in any of the repeats of "
    "one seed. Grows with the number of repeats.",
    "Verdicts changed": "Questions that flip between right and wrong in any of the "
    "repeats. Grows with the number of repeats.",
    "Repeats": "The most repeats of one seed in the run: the N of the two columns "
    "after it.",
    "Answers changed, per pair": "For each pair of repeats, the share of answers that "
    "differ, averaged: does not grow with the number of repeats.",
    "Verdicts changed, per pair": "For each pair of repeats, the share of verdicts "
    "that differ, averaged.",
    "Mean over passes": "The score averaged over every pass.",
    "Verdicts differ in any run": "Questions whose verdict is not the same in every "
    "run. Grows with the number of runs.",
    "Variance between runs": "Of the verdicts' variation on each question, the share "
    "that comes from differences between the runs rather than from each run's own "
    "repeats.",
    "Verdicts differ, per pair": "For each pair of runs, the share of verdicts that "
    "differ, averaged.",
    "Throughput (tokens/s)": "Answer tokens per second of wall-clock time, counting "
    "answers made in parallel (runs from hermeval 0.4.0).",
    "Parted at token": "Where two answers first differ, as a token position (averaged).",
    "Top-1 probability spread": "Before answers part, how much the chosen token's "
    "probability varies: numerical drift.",
    "Output tokens": "Average answer length, in tokens.",
    "Length spread": "How much each answer's length varies across passes.",
    "Cut off": "Answers that hit the length limit.",
    "No answer found": "Answers with nothing to score: no number, no letter of a "
    "choice, or nothing the pattern reads.",
    "Seconds per answer": "Average time per answer, as seen from hermeval.",
    "95th percentile": "95% of answers took no longer than this.",
    "First token (s)": "Streamed runs: seconds until the first token arrived.",
    "First token, 95th percentile": "Streamed runs: 95% of first tokens came within this.",
    "Between tokens (ms)": "Streamed runs: average time between tokens.",
    "Tokens per second, per answer": "Answer tokens per second of each answer's own "
    "time; with several requests in flight, Throughput counts them together.",
    "After the first token": "Streamed runs: tokens per second once the first arrived.",
    "Prompt tokens": "Prompt tokens the engine counted, over all questions.",
    "Unexplained prompt tokens": "Questions where the engine counted more or fewer "
    "prompt tokens than the rendered prompt has: a token it added on its own.",
    "System fingerprints": "What the engine reported as its build or system. More than "
    "one means something changed during the run.",
    "Models reported": "The model names the engine reported.",
    "Providers reported": "For a router: the providers it chose.",
    "Difference": "Score minus the baseline's, in points, on the same questions.",
    "p": "Chance of a difference this large if the two runs were really the same: "
    "McNemar's exact test for a share right, Wilcoxon's signed-rank test for a "
    "mean, a paired bootstrap for corpus BLEU.",
    "Its p": "The same test over every pass, on each question's mean over its "
    "passes: McNemar's when every pass gave each question the same verdict, "
    "else a sign-flip permutation test.",
    "Its adjusted p": "Its p, adjusted for several comparisons like Adjusted p.",
    "Adjusted p": "The p-value corrected for comparing several runs at once.",
    "Interval excludes 0": "Whether the paired 95% interval of the difference leaves "
    "out 0: a difference these questions can tell from chance.",
    "Detectable difference": "The smallest difference, in points, a paired test on "
    "these questions would find with 80% power. Smaller differences may be missed.",
    "Difference over all passes": "The difference of the scores averaged over every "
    "pass of each run.",
    "Its 95% interval": "Bootstrap interval resampling questions, each with all its "
    "passes.",
    "Equivalent within the margin": "Whether the two scores are shown to be equal "
    "within the margin given to hermeval report --margin (two one-sided tests).",
    "90% interval": "The paired 90% interval of the difference: equivalence holds "
    "when it lies within the margin.",
    "Within-run verdict changes": "How often the baseline and this run change "
    "verdicts between their own repeats, per pair of repeats: the share of verdicts "
    "differing from noise alone.",
    "Agreement": "Share of questions with the same verdict in both runs.",
    "Extracted answers differ": "Questions where the value read from the two runs' "
    "answers differs, right or wrong (the disagreement rate); only between runs that "
    "score the same way.",
    "Texts differ": "Questions where the two runs' answer texts are not identical, "
    "byte for byte.",
    "Verdicts differ": "Questions where one run is right and the other wrong.",
    "Severe": "More than 5% of verdicts differ.",
    "Kappa": "Agreement of the verdicts beyond chance; 1 is full agreement.",
    "Answers parted": "Answers whose tokens differ from the baseline's at some point.",
    "Divergence score": "Where answers part, divided by the longer answer's length; "
    "1 means identical.",
    "Log-probability error": "On the tokens both answers share, how far the chosen "
    "token's log-probability moved.",
    "Top-5 overlap": "On the shared tokens, how much the five most likely tokens "
    "overlap; 1 is identical.",
    "Length bias": "Average difference in answer length from the baseline, in tokens.",
    "Length magnitude": "Average absolute difference in answer length, in tokens.",
    "Within 25 tokens": "Answers whose length is within 25 tokens of the baseline's.",
    "Prompt tokens differ": "Questions where the two engines counted different prompt "
    "lengths for the same prompt.",
    "Score spread": "Standard deviation of the score across the runs.",
    "Mean graded score": "Token F1, ROUGE-L or BLEU: the average of each answer's "
    "number from 0 to 1. The score counts the answers at or above the threshold.",
    "Score by probability per character": "Multiple choice by probability: the share "
    "right when each choice's log-probability is divided by its length in "
    "characters (lm-evaluation-harness's acc_norm). The score is its acc.",
    "Choice log-probability error": "On the same questions, how far each choice's "
    "log-probability moved from the baseline's (root mean square).",
    "Largest choice log-probability change": "The largest move of one choice's "
    "log-probability from the baseline's.",
    "Per-character picks differ": "Questions where the choice picked by "
    "log-probability per character differs from the baseline's.",
}
