config: final: prev:
let
  inherit (final) lib;
  system = final.stdenv.hostPlatform.system;

  pythonFor = snapshot:
    import ./python-packages.nix { inherit config final snapshot; };
  toolsFor = snapshot:
    import ./tool-packages.nix { inherit final snapshot; };

  bundleFor = _: snapshot: final.symlinkJoin {
    name = "hermetic-eval-${snapshot.name}";
    paths = [ (pythonFor snapshot).environment ] ++ toolsFor snapshot;
  };

  # Bundles that run on this system (vllm-metal: Apple Silicon only; vllm
  # with CUDA: Linux only).
  supported = lib.filterAttrs
    (_: snapshot: builtins.elem system snapshot.platforms)
    config.snapshots;
in {
  hermeticEval = {
    bundles = lib.mapAttrs bundleFor supported;
    # The Python package, built and tested with the base interpreter.
    package = (pythonFor config.snapshots.base).interpreter.pkgs.callPackage
      ../pkgs/python-packages/by-name/hermetic-eval { };
  };
}
