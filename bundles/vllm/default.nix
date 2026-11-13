# vLLM with CUDA, for a Linux machine with an NVIDIA GPU.
#
# vLLM itself is not built by Nix: a CUDA build from source takes hours,
# too long for a GPU rented by the hour. Nix pins Python and uv; uv installs
# vLLM from engines/vllm/uv.lock, which fixes the version and hash of every
# package (`cd engines/vllm; uv sync --locked`).
let base = import ../base; in
base // {
  name = "vllm";
  platforms = [ "x86_64-linux" ];
  tools = base.tools ++ [ "uv" ];
  # Installed as Python wheels: see wheelLibraries in flake.nix.
  wheels = true;
}
