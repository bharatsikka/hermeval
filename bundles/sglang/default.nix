# SGLang with CUDA, for a Linux machine with an NVIDIA GPU.
#
# Not in nixpkgs. Nix pins Python and uv; uv installs SGLang from
# engines/sglang/uv.lock (`cd engines/sglang; uv sync --locked`).
let base = import ../base; in
base // {
  name = "sglang";
  platforms = [ "x86_64-linux" ];
  tools = base.tools ++ [ "uv" ];
  # Installed as Python wheels: see wheelLibraries in flake.nix.
  wheels = true;
}
