# Ollama (`ollama serve`): GGUF weights behind its own model store.
let base = import ../base; in
base // {
  name = "ollama";
  tools = base.tools ++ [ "ollama" ];
}
