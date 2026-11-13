# llama.cpp (`llama-server`): GGUF weights; Metal on Macs, CPU elsewhere.
let base = import ../base; in
base // {
  name = "llama-cpp";
  tools = base.tools ++ [ "llama-cpp" ];
}
