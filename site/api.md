# API reference

hermeval is used mainly from its command line and its UI ([Using
hermeval](../docs/usage.md)); this reference is for reading or extending
its code. It is generated from the package's docstrings. Until 1.0, the
Python API may change in any minor release; the spec format, the output
files and the command line are what [the changelog](../CHANGELOG.md)
tracks.

## Specs and checks

```{eval-rst}
.. automodule:: hermeval.spec
.. automodule:: hermeval.preflight
.. automodule:: hermeval.engines
.. automodule:: hermeval.machine
.. automodule:: hermeval.gguf
.. automodule:: hermeval.template
```

## Running

```{eval-rst}
.. automodule:: hermeval.runner
.. automodule:: hermeval.task
.. automodule:: hermeval.scoring
.. automodule:: hermeval.datasets
.. automodule:: hermeval.manifest
.. automodule:: hermeval.reference
```

## Suites and lm-evaluation-harness

```{eval-rst}
.. automodule:: hermeval.core
.. automodule:: hermeval.suite
.. automodule:: hermeval.harness
.. automodule:: hermeval.parity
```

## Results and statistics

```{eval-rst}
.. automodule:: hermeval.metrics
.. automodule:: hermeval.stats
.. automodule:: hermeval.report
```

## Command line

```{eval-rst}
.. automodule:: hermeval.cli
.. automodule:: hermeval.guide
```
