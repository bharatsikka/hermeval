# Contributing to hermeval

Thank you for considering a contribution. hermeval is a small project with
a narrow aim: to check and record what an LLM evaluation depends on, and to
compare runs. Contributions that make those checks more complete, more
accurate or easier to use are the most welcome.

## Asking a question or sharing an idea

Questions about using hermeval, ideas for what it should check next, and
runs you have made go in [Discussions](https://github.com/bharatsikka/hermeval/discussions)
(Q&A, Ideas, Show and tell). Issues are for something hermeval does wrong.

## Reporting a problem

Open an issue with:

- what you ran (the command, and the spec with any secrets removed);
- what you expected and what happened, with the checklist or the error;
- `hermeval --version`, the engine and its version, and the operating
  system.

A result that looks wrong is worth reporting too: attach the run's
`manifest.json` and `summary.json`, or the report.

## Proposing a change

1. Open an issue first for anything larger than a small fix, so the
   approach can be agreed before you write it.
2. Work on a branch; changes reach `main` only through pull requests.
   Enable the hook that refuses direct pushes once per checkout:
   `git config core.hooksPath .githooks`.
3. In a development shell (`nix develop .#dev`), run the tests while you
   work (`pytest` in `pkg/python`), and `nix flake check -L` before you
   open the pull request: it runs everything CI runs.
4. Add tests for what you change, including the ways it can fail.
5. Update the documentation the change touches (`README.md`, `docs/`), and
   add a line under `[Unreleased]` in `CHANGELOG.md` (Added, Changed or
   Fixed) if users will notice it.
6. Every source file starts with the licence header the others carry.

## What a change should keep true

- A claim in the documentation is accurate and attributed: a finding from
  a paper names the paper and, where possible, the section; a finding of
  ours says what it was measured on.
- *Verified* means compared with what the engine or a file reports.
  Something the user declares and hermeval does not check is described as
  declared.
- Results written by earlier versions still read, in every report format.
- New spec keys are refused when misspelt, like the existing ones.
- Models and datasets used in the experiments, examples and tests are
  openly downloadable (not gated behind a licence agreement, such as
  Meta's Llama models) and licensed for commercial use: Apache-2.0, MIT,
  BSD or CC-BY. Share-alike data (CC-BY-SA) only with a reason given; no
  non-commercial or research-only licences. Check the licence on the model
  or dataset card and add it to [docs/licences.md](docs/licences.md).

## Licence

hermeval is licensed under the Apache License 2.0. By contributing, you
agree that your contribution is licensed under the same terms.

## Conduct

Everyone taking part is expected to follow the
[code of conduct](CODE_OF_CONDUCT.md).
