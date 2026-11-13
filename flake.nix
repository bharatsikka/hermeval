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
          inherit (pkgs.hermeval) bundles package;
          # Engines installed by uv are Python wheels built for ordinary
          # Linux: they expect the C++ runtime and zlib, which Nix's Python
          # does not put on the library path, and the NVIDIA driver libraries
          # of the machine itself.
          wheelLibraries = pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
          shellFor = name: bundle: pkgs.mkShell {
            packages = [ bundle ];
            # Run from the repository root: the package is used from source.
            shellHook = ''
              export PYTHONPATH="$PWD/pkg/python/src''${PYTHONPATH:+:$PYTHONPATH}"
              # uv uses the Python that Nix pins and never downloads its own.
              export UV_PYTHON_DOWNLOADS=never
              export UV_PYTHON="${bundle}/bin/python3"
            '' + pkgs.lib.optionalString (config.snapshots.${name}.wheels or false) ''
              export LD_LIBRARY_PATH="${wheelLibraries}''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}:/usr/lib/x86_64-linux-gnu"
            '' + ''
              echo "hermeval shell: ${name}"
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
