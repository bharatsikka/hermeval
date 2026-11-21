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
  pinned data. It is never only a warning.

A dataset can be JSON Lines, JSON (a list of objects, or an object with a
`data` list), Parquet (with pyarrow) or CSV (every value as text, for your
own datasets). The format comes from the file's extension, or
`[dataset] format`. `hermeval convert-dataset FILE --out FILE.jsonl` writes
any of them as JSON Lines, with its content hash.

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

`suite fetch` checks each source file's size and sha256 against the lock,
converts Parquet to JSON Lines there and then (so nothing needs pyarrow
afterwards), and checks the rows' content hash. `suite verify` accepts:

- the folder `suite fetch` wrote;
- a copy of the repository's own layout (`data/openai/gsm8k/main/...`);
- a Hugging Face cache (`data/datasets--openai--gsm8k/snapshots/<commit>/...`,
  or with a `hub/` folder above it).

A missing dataset is reported with the command that fetches it. Other
content is refused, or with `--allow-mismatch` reported as not comparable.

## --offline

`hermeval --offline ...` (or `HERMEVAL_OFFLINE=1`) makes any network use
other than the engine's an error: listing or downloading from the Hub, and
installing pyarrow with uv to read Parquet. On an air-gapped machine it
turns a forgotten download into a clear message instead of a timeout.

## Carrying an evaluation to an air-gapped machine

On a machine with a network, gather four things:

1. **hermeval and its engines.** Build the shell you will use, write its
   environment to a script, and copy its closure (about 2.6 GB for the
   default shell) into a folder you can carry:

   ```sh
   nix develop github:bharatsikka/hermeval/v0.6.5 --profile ./hermeval-shell -c true
   nix print-dev-env ./hermeval-shell > hermeval-env.sh
   nix copy --to file://$PWD/nix-store ./hermeval-shell
   ```

   On the air-gapped machine, import the closure and load the environment
   in bash 4 or later (any current Linux; on macOS, whose own bash is 3.2,
   use the bash in the closure):

   ```sh
   nix copy --from file://$PWD/nix-store --no-check-sigs ./hermeval-shell
   bash -c 'source ./hermeval-env.sh && exec bash'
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
   with `HF_HUB_OFFLINE=1` set for the harness.

Then, on the air-gapped machine: `hermeval --offline suite verify LOCK
--data data`, `hermeval check`, and `hermeval run`.
