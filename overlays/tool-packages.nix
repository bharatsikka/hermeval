{ final, snapshot }:
map (name: builtins.getAttr name final) snapshot.tools
