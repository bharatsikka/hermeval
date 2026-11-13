{
  description = "Hermetic LLM evaluation: every input that can change a score is declared and pinned";

  # The 26.05 release is the last nixpkgs that supports Intel Macs
  # (x86_64-darwin); the same pin is used on Linux.
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-26.05-darwin";

  outputs = { self, nixpkgs }:
    let
      systems = [ "aarch64-darwin" "x86_64-darwin" "x86_64-linux" "aarch64-linux" ];
      config = import ./default.nix;
      selectedOverlay = (import ./overlays/default.nix) config;
      forSystem = system:
        let
          pkgs = import nixpkgs {
            inherit system;
            overlays = [ selectedOverlay ];
          };
          # One bundle per engine, only those that run on this system.
          inherit (pkgs.hermeticEval) bundles package;
          shellFor = name: bundle: pkgs.mkShell {
            packages = [ bundle ];
            # Run from the repository root: the package is used from source.
            shellHook = ''
              export PYTHONPATH="$PWD/pkg/python/src''${PYTHONPATH:+:$PYTHONPATH}"
              echo "hermetic-eval shell: ${name}"
            '';
          };
          shells = builtins.mapAttrs shellFor bundles;
        in {
          packages = bundles // { default = package; };
          devShells = shells // { default = shells.base; };
          # Building the package runs its tests.
          checks.package = package;
        };
      perSystem = outputName: builtins.listToAttrs (map
        (system: {
          name = system;
          value = (forSystem system).${outputName};
        })
        systems);
    in {
      overlays.default = selectedOverlay;
      packages = perSystem "packages";
      devShells = perSystem "devShells";
      checks = perSystem "checks";
    };
}
