# Security policy

## Supported versions

hermeval is young and moves quickly: only the latest release receives
security fixes. Upgrade to it before reporting.

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it
privately:

- on GitHub, through **Security → Report a vulnerability** on this
  repository (private vulnerability reporting), or
- through the contact details on the maintainer's GitHub profile.

Say what you found, how to reproduce it, which version, and what an
attacker could do with it. You will get an answer within a week; a fix, or
a decision that it is not one, follows as soon as it can be made, and you
are credited in the release notes unless you prefer not to be.

## What counts

hermeval runs on your own machine against engines you start, reads files
you point it to, and sends requests to the endpoints in your spec. Of
particular interest:

- anything that makes hermeval report a run as *verified*, *hermetic* or
  *reproduced* when it is not (its checks are its security boundary);
- code execution from a spec, a dataset, a model's chat template (rendered
  in Jinja's sandbox) or an lm-evaluation-harness task file (`!function`
  and Python are refused);
- a hosted service's API key reaching a file, a log or a manifest (hermeval
  stores only the name of the environment variable that holds it);
- the browser UI (`hermeval ui`) reachable from other machines: it listens
  on 127.0.0.1 only.

Problems in the inference engines themselves (llama.cpp, Ollama, vLLM,
SGLang) belong to those projects.
