{
  description = "hermeval: hermetic LLM evaluation";

  # The 26.05 release is the last nixpkgs that supports Intel Macs.
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-26.05-darwin";

  outputs = { self, nixpkgs }:
    let
      systems = [ "aarch64-darwin" "x86_64-darwin" "x86_64-linux" "aarch64-linux" ];
      # This repository's commit, recorded in every run's manifest.
      revision = self.rev or self.dirtyRev or "unknown";
      # The Python used and the hermeval package, for a given nixpkgs.
      packageFor = pkgs:
        let
          # Shiny (for `hermeval ui`) and two of its dependencies are built
          # here without running their own test suites. Those suites need
          # pyarrow, which nixpkgs marks broken on Intel Macs, and a long
          # list of test-only packages (browsers, LLM clients) that would
          # otherwise be built on every machine: nixpkgs' binary cache does
          # not cover them for Python 3.12.
          withoutTests = package: package.overridePythonAttrs (_: {
            doCheck = false;
            nativeCheckInputs = [ ];
          });
          python = pkgs.python312.override {
            self = python;
            packageOverrides = final: prev: {
              shiny = withoutTests prev.shiny;
              shinychat = withoutTests prev.shinychat;
              narwhals = withoutTests prev.narwhals;
            };
          };
          hermeval = python.pkgs.buildPythonPackage {
            pname = "hermeval";
            version = "0.0.1";
            pyproject = true;
            src = ./pkg/python;
            build-system = [ python.pkgs.hatchling ];
            dependencies = [ python.pkgs.numpy python.pkgs.scipy ];
            # `pip install hermeval[ui]`: the browser UI.
            optional-dependencies.ui = [ python.pkgs.shiny ];
            nativeCheckInputs = [ python.pkgs.pytestCheckHook python.pkgs.shiny ];
            pythonImportsCheck = [ "hermeval" ];
            meta = {
              description = "Hermetic LLM evaluation: pinned engines, models, prompts and settings";
              license = pkgs.lib.licenses.asl20;
              mainProgram = "hermeval";
            };
          };
        in { inherit python hermeval; };
      forSystem = system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          inherit (packageFor pkgs) python hermeval;
          runPython = python.withPackages (ps: [ hermeval ps.shiny ]);
          # vLLM and SGLang are installed by uv as Python wheels built for
          # ordinary Linux: they expect the C++ runtime and zlib, which
          # Nix's Python does not put on the library path.
          wheelLibraries = pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
        in {
          packages.default = hermeval;

          # For running evaluations: the `hermeval` command and its UI, llama.cpp and
          # Ollama at this flake's nixpkgs commit, and uv for the engines
          # Nix does not build (see engines/).
          devShells.default = pkgs.mkShell {
            packages = [ runPython pkgs.llama-cpp pkgs.ollama pkgs.uv ];
            shellHook = ''
              export HERMEVAL_NIX_REVISION="${revision}"
              # uv uses the Python that Nix pins and never downloads its own.
              export UV_PYTHON_DOWNLOADS=never
              export UV_PYTHON="${runPython}/bin/python3"
            '' + pkgs.lib.optionalString pkgs.stdenv.isLinux ''
              # Only the NVIDIA driver's libraries are taken from the machine,
              # through a directory of links. Putting the machine's whole
              # library directory on the path would make Nix's own programs
              # load the machine's C library and fail.
              driver="$HOME/.cache/hermeval/nvidia-driver"
              mkdir -p "$driver"
              for library in /usr/lib/x86_64-linux-gnu/libcuda.so* /usr/lib/x86_64-linux-gnu/libnvidia*.so* /usr/lib64/libcuda.so* /usr/lib64/libnvidia*.so*; do
                if [ -e "$library" ]; then ln -sf "$library" "$driver/"; fi
              done
              export LD_LIBRARY_PATH="${wheelLibraries}:$driver''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
            '';
          };

          # For working on hermeval: the package from source, pytest, ruff.
          devShells.dev = pkgs.mkShell {
            packages = [
              (python.withPackages (ps: [ ps.numpy ps.scipy ps.pytest ps.shiny ]))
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
      # For your own nixpkgs: adds `pkgs.hermeval`.
      overlays.default = final: prev: { hermeval = (packageFor final).hermeval; };
      packages = perSystem "packages";
      devShells = perSystem "devShells";
      checks = perSystem "checks";
    };
}
