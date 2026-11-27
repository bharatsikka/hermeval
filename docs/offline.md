# Datasets, offline and air-gapped use

hermeval never downloads a dataset during a run. A run reads the files you
give it and checks them against the hashes in the spec. Downloading is a
separate step you choose, so the same evaluation runs on a laptop, a GPU
server or a machine with no network at all.

## Pinning a dataset by its content

A spec pins a dataset in two ways:

```toml
[dataset]
sha256 = "..."           # the file's bytes: this copy
content_sha256 = "..."   # its rows: canonical JSON per row, in order
```

`hermeval check` offers both, and `hermeval pin` writes them. The file hash
changes when the same rows are stored in another format, split into other
files, or written with other escaping; the content hash does not. hermeval's
own repository has an example: the GSM8K test set from OpenAI's GitHub and
from the Hugging Face Hub have different file hashes and identical rows
(the same `content_sha256`).

The content decides:

- **The same rows in another file:** accepted, with a note in the
  checklist and the report.
- **Other rows:** the run is refused. `hermeval run --allow-mismatch` runs
  it anyway, but the manifest marks it `comparable = false`, its level is
  *declared*, and the report says it is not comparable with runs on the
  pinned data: a *Comparable* column, and no p for its comparisons. The
  summary line, and the UI's run panel, say *not comparable*. It is never
  only a warning. The prompts of other rows differ from their pin too, so
  with `--allow-mismatch` a prompt pin that no longer matches is not a second
  item to fix: `check` lists it as a warning, and `run` records it in the
  manifest's `not_comparable_because`. `hermeval check --allow-mismatch`
  shows the checklist such a run would have.
- **A stopped run on other rows:** a run continues where it stopped only on
  the rows it started with. If the dataset file changed in between, it is
  refused; `--resume-anyway` continues it, asks again every question whose
  item changed, and marks the whole run not comparable. A run from before
  0.6.5 recorded only its file's hash: that is compared instead.

A dataset can be JSON Lines, JSON (a list of objects, or an object with a
`data` list), Parquet (with pyarrow) or CSV (every value as text, for your
own datasets). The format comes from the file's extension, or
`[dataset] format`. Without pyarrow, a Parquet file is read with pyarrow's
wheel through uv, from uv's cache when offline. `hermeval convert-dataset
FILE --out FILE.jsonl` writes any of them as JSON Lines, with its content
hash.

## Getting a dataset: fetch-dataset and suite fetch

Both download, so both need a network, and both are steps you choose; a
run never calls them.

- `hermeval fetch-dataset REPO --revision COMMIT --split SPLIT --out FILE`
  downloads **one** split of a Hugging Face dataset at a commit into one
  JSON Lines file, converting Parquet there and then, and prints the
  `[dataset]` lines that pin it (its file and content hashes, and where it
  came from). Use it when you write a spec for one dataset.
- `hermeval suite fetch LOCK --out DIR` does the same for **every** dataset
  of a lock file, checked against the lock. Use it for an evaluation of
  several datasets, or to carry them to another machine.

With `--offline`, both refuse at once with a clear message: on an offline
machine you bring the files instead (copied from a machine that fetched
them, or downloaded any other way), and `suite verify`, `check` and `run`
check them by their content.

## Lock files: fetch on one machine, verify on another

A lock file lists the datasets an evaluation needs: for each, the
repository, commit, configuration and split, each source file with its
size and the Hub's sha256, the row count and content hash, the licence and
what it asks of a user, and the JSON Lines file it is written to.

```sh
# Add a dataset to a lock file (it is fetched once, to hash it):
hermeval suite lock core.lock.toml openai/gsm8k --revision <commit> --config main --split test --name gsm8k --licence MIT

# On a machine with a network: download everything, checked, as JSON Lines.
hermeval suite fetch core.lock.toml --out data

# Anywhere, with no network: check that a folder holds the pinned content.
hermeval --offline suite verify core.lock.toml --data data
```

`suite lock` also keeps each row's hash beside the lock file, in
`core.lock.toml.rows/<name>.sha256`; keep that folder with the lock.

`suite fetch` checks each source file's size and sha256 against the lock,
converts Parquet to JSON Lines there and then (so nothing needs pyarrow
afterwards), checks the rows' content hash, and copies the lock file (and
its row hashes) into `--out`, so that the one folder can be carried and
verified on its own. `suite verify` accepts:

- the folder `suite fetch` wrote;
- a copy of the repository's own layout (`data/openai/gsm8k/main/...`);
- a Hugging Face cache (`data/datasets--openai--gsm8k/snapshots/<commit>/...`,
  or with a `hub/` folder above it).

Each dataset gets one of these:

| Status | Means |
|---|---|
| `ok` | the locked source files, byte for byte (their sha256, without reading them), or the file `suite fetch` wrote with the locked rows |
| `same-content` | other files with the locked rows: another format, escaping or split |
| `mismatch` | other rows; the message says which, from the row hashes: rows not in the lock and locked rows missing, with their positions, or the same rows in another order |
| `not-comparable` | other rows, allowed with `--allow-mismatch` |
| `missing` | not in the folder: the message gives the command that fetches it |
| `unreadable` | there, but it cannot be read. Parquet with no pyarrow to be had (not installed, no uv, or offline with none in uv's cache): the message gives the one command that converts it into the folder. A damaged file, or one not in its format: the message says so, and gives the command that fetches it again |

`missing`, `mismatch` and `unreadable` fail `suite verify` (exit status 1),
with `--allow-mismatch` too.

## --offline

`hermeval --offline ...` (or `HERMEVAL_OFFLINE=1`, or Hugging Face's own
`HF_HUB_OFFLINE=1`) makes any network use other than the engine's an
error: listing or downloading from the Hub. On an air-gapped machine it
turns a forgotten download into a clear message instead of a timeout.
`--offline` may come anywhere on the command line (`hermeval suite verify
LOCK --data data --offline`).

Offline, Parquet is still read through uv when pyarrow is not installed,
but only with a pyarrow already in uv's cache (`uv run --offline`).
`hermeval harness` runs lm-evaluation-harness with `HF_HUB_OFFLINE=1`,
`HF_DATASETS_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`, so that it reads
from its caches only, and its manifest records that it ran offline.

## Carrying an evaluation to an air-gapped machine

On a machine with a network, gather four things:

1. **hermeval and its engines.** Build the shell you will use, write its
   environment to a script, and copy its closure (about 2.6 GB for the
   default shell; about 400 MB compressed) into a folder you can carry:

   ```sh
   nix develop github:bharatsikka/hermeval/v0.6.17 --profile ./hermeval-shell -c true
   nix print-dev-env ./hermeval-shell > hermeval-env.sh
   nix copy --to file://$PWD/nix-store ./hermeval-shell
   ```

   On the air-gapped machine, import the closure and load the environment
   in bash 4 or later:

   ```sh
   nix copy --from file://$PWD/nix-store --no-check-sigs ./hermeval-shell
   bash -c 'source ./hermeval-env.sh && exec bash'
   ```

   On macOS, whose own bash is 3.2, use the bash in the closure:

   ```sh
   "$(nix path-info -r ./hermeval-shell | grep -m1 -E '/[a-z0-9]+-bash-[0-9]')/bin/bash" -c 'source ./hermeval-env.sh && exec bash'
   ```

   `nix develop ./hermeval-shell` also works where Nix can reach its
   binary cache; with no network it may fall back to the system's bash,
   which on macOS cannot read the environment.

   For vLLM or SGLang, also copy the uv cache (`uv cache dir`) after
   `uv sync --locked` in `engines/<engine>`, and run `uv sync --offline` on
   the other side.
2. **The model's weights**, as files (a GGUF file, or the model's
   directory). The spec pins them by hash, so a copy is checked like the
   original.
3. **The datasets:** `hermeval suite fetch LOCK --out data`, then copy
   `data` and the lock file.
4. **For parity runs against lm-evaluation-harness**, the harness's own
   tokenizer files (the model's `tokenizer.json` and its configuration),
   in the Hugging Face cache; `hermeval --offline harness ...` runs the
   harness with `HF_HUB_OFFLINE=1`.

Then, on the air-gapped machine: `hermeval --offline suite verify LOCK
--data data`, `hermeval check`, and `hermeval run`.
