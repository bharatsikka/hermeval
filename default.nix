# The engine bundles and the shared interpreter catalog.
#
# Each bundle is one pinned environment: a Python interpreter, its packages
# and one inference engine. `nix develop .#<name>` enters it.
{
  snapshots = {
    base = import ./bundles/base;
    llama-cpp = import ./bundles/llama-cpp;
    ollama = import ./bundles/ollama;
    vllm = import ./bundles/vllm;
    vllm-metal = import ./bundles/vllm-metal;
  };
  pythonEnvironments = import ./environments/python-environments.nix;
}
