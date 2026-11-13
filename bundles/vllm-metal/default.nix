# vLLM through the vllm-metal plugin: MLX weights, Apple Silicon only.
#
# Not in nixpkgs. Nix pins Python 3.12 and uv; uv installs the plugin from a
# lock file with hashes (engines/vllm-metal/, to be added).
let base = import ../base; in
base // {
  name = "vllm-metal";
  platforms = [ "aarch64-darwin" ];
  tools = base.tools ++ [ "uv" ];
}
