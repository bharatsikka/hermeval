# vLLM with CUDA, for a rented Linux NVIDIA GPU.
#
# vLLM itself is not built by Nix: a CUDA build from source takes hours,
# too long for a GPU rented by the hour. Nix pins Python and uv; uv installs
# vLLM from a lock file with hashes (engines/vllm/, to be added).
let base = import ../base; in
base // {
  name = "vllm";
  platforms = [ "x86_64-linux" ];
  tools = base.tools ++ [ "uv" ];
}
