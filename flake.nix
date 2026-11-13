{
  description = "hermeval: hermetic LLM evaluation";

  # The same nixpkgs as hermeval-nix, which holds the engine environments.
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-26.05-darwin";

  outputs = { self, nixpkgs }:
    let
      systems = [ "aarch64-darwin" "x86_64-darwin" "x86_64-linux" "aarch64-linux" ];
      forSystem = system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          python = pkgs.python312;
          hermeval = python.pkgs.buildPythonPackage {
            pname = "hermeval";
            version = "0.0.1";
            pyproject = true;
            src = ./pkg/python;
            build-system = [ python.pkgs.hatchling ];
            dependencies = [ python.pkgs.numpy python.pkgs.scipy ];
            nativeCheckInputs = [ python.pkgs.pytestCheckHook ];
            pythonImportsCheck = [ "hermeval" ];
            meta = {
              description = "Hermetic LLM evaluation: pinned engines, models, prompts and settings";
              license = pkgs.lib.licenses.asl20;
              mainProgram = "hermeval";
            };
          };
        in {
          packages.default = hermeval;
          # For working on hermeval itself: no engine. The engine
          # environments are in hermeval-nix.
          devShells.default = pkgs.mkShell {
            packages = [
              (python.withPackages (ps: [ ps.numpy ps.scipy ps.pytest ]))
              pkgs.ruff
            ];
            shellHook = ''
              export PYTHONPATH="$PWD/pkg/python/src''${PYTHONPATH:+:$PYTHONPATH}"
            '';
          };
          # Building the package runs its tests.
          checks.package = hermeval;
        };
      perSystem = outputName: builtins.listToAttrs (map
        (system: {
          name = system;
          value = (forSystem system).${outputName};
        })
        systems);
    in {
      packages = perSystem "packages";
      devShells = perSystem "devShells";
      checks = perSystem "checks";
    };
}
