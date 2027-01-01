# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

{
  description = "hermeval: hermetic LLM evaluation";

  # Linux and Apple silicon are built from the current nixpkgs release.
  # Intel Macs stay on 26.05, the last release that supports them (26.11
  # dropped them). The 26.05 input is the one named `nixpkgs`: `nix
  # develop` takes its interactive bash from the input of that name, so it
  # must have packages for every system, Intel Macs included.
  inputs.nixpkgs-current.url = "github:NixOS/nixpkgs/nixpkgs-26.11";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-26.05-darwin";

  outputs = { self, nixpkgs-current, nixpkgs }:
    let
      # The nixpkgs each system is built from.
      nixpkgsFor = system: if system == "x86_64-darwin" then nixpkgs else nixpkgs-current;
      systems = [ "aarch64-darwin" "x86_64-darwin" "x86_64-linux" "aarch64-linux" ];
      # This repository's commit, recorded in every run's manifest.
      revision = self.rev or self.dirtyRev or "unknown";

      # The Python used and the hermeval packages, for a given nixpkgs.
      packagesFor = pkgs:
        let
          # Shiny (for `hermeval ui`) and two of its dependencies, where
          # nixpkgs cannot build them as they are, are built without running
          # their own test suites. On Intel Macs (nixpkgs 26.05) those suites
          # need pyarrow, which nixpkgs marks broken there. Elsewhere they are
          # used as they are, ready-built from nixpkgs' binary cache.
          withoutTests = package: package.overridePythonAttrs (_: {
            doCheck = false;
            nativeCheckInputs = [ ];
          });
          testedIfBuildable = package:
            if (builtins.tryEval package.outPath).success then package else withoutTests package;
          # nixpkgs' default Python: 3.14 in nixpkgs 26.11, 3.13 in 26.05
          # (Intel Macs). Everything hermeval needs is ready-built for it.
          python = pkgs.python3.override {
            self = python;
            packageOverrides = final: prev: {
              shiny = testedIfBuildable prev.shiny;
              shinychat = testedIfBuildable prev.shinychat;
              narwhals = testedIfBuildable prev.narwhals;
            };
          };
          # The command line and the library. Everything it needs comes
          # ready-built from nixpkgs' binary cache.
          hermeval = python.pkgs.buildPythonPackage {
            pname = "hermeval";
            # The one place the version is written is pyproject.toml.
            version = (builtins.fromTOML (builtins.readFile ./pkg/python/pyproject.toml)).project.version;
            pyproject = true;
            src = ./pkg/python;
            # The exact commit this package was built from, recorded in every
            # run's manifest beside the version.
            postPatch = ''
              echo 'REVISION = "${revision}"' > src/hermeval/_build.py
            '';
            build-system = [ python.pkgs.hatchling ];
            dependencies = [ python.pkgs.numpy python.pkgs.scipy python.pkgs.jinja2 python.pkgs.pyyaml ];
            nativeCheckInputs = [ python.pkgs.pytestCheckHook ];
            pythonImportsCheck = [ "hermeval" ];
            meta = {
              description = "Hermetic LLM evaluation: pinned engines, models, prompts and settings";
              homepage = "https://github.com/bharatsikka/hermeval";
              license = pkgs.lib.licenses.asl20;
              mainProgram = "hermeval";
            };
          };
          # The same, with the browser UI (`hermeval ui`): Shiny, ready-built
          # from nixpkgs' binary cache (built on the machine on Intel Macs).
          # Its pname stays the project's name, which nixpkgs checks against
          # the package's metadata.
          hermeval-with-ui = hermeval.overridePythonAttrs (old: {
            dependencies = old.dependencies ++ [ python.pkgs.shiny ];
          });
        in { inherit python hermeval hermeval-with-ui; };

      forSystem = system:
        let
          nixpkgs' = nixpkgsFor system;
          pkgs = nixpkgs'.legacyPackages.${system};
          inherit (packagesFor pkgs) python hermeval hermeval-with-ui;
          # vLLM and SGLang are installed by uv as Python wheels built for
          # ordinary Linux: they expect the C++ runtime and zlib, which
          # Nix's Python does not put on the library path.
          wheelLibraries = pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib pkgs.zlib ];
          # The documentation site (site/conf.py): Sphinx, with MyST for the
          # repository's Markdown, the Furo theme, and the package's own
          # dependencies for the API reference. Warnings fail the build.
          # Sphinx replaces the copyright year with SOURCE_DATE_EPOCH's,
          # which Nix sets to 1980; the commit's own date is used instead,
          # and the build fails if the footer ends on any other year.
          docs = pkgs.runCommand "hermeval-docs-${hermeval.version}" {
            SOURCE_DATE_EPOCH = toString (self.lastModified or 0);
            nativeBuildInputs = [
              (python.withPackages (ps: [
                ps.sphinx ps.myst-parser ps.furo ps.sphinx-copybutton
                ps.numpy ps.scipy ps.jinja2 ps.pyyaml
              ]))
            ];
          } ''
            cp -r ${self} src && chmod -R u+w src && cd src
            HOME=$TMPDIR sphinx-build -q -W --keep-going -b html -c site . $out
            rm -rf $out/.doctrees $out/.buildinfo
            year=$(date -u -d @$SOURCE_DATE_EPOCH +%Y)
            grep -qE "&#169; (2026-)?$year, Bharat Sikka" $out/site/index.html \
              || { echo "the footer's copyright year is not $year"; exit 1; }
          '';
          # llama.cpp and Ollama built for NVIDIA GPUs, for the `gpu` shell.
          # CUDA is not free software, so only this nixpkgs allows it; the
          # builds come from the NixOS CUDA cache (cache.nixos-cuda.org,
          # which tools/install-nix.sh trusts), not from this machine.
          cudaPkgs = import nixpkgs' { inherit system; config.allowUnfree = true; };
          cudaEngines = [ (cudaPkgs.llama-cpp.override { cudaSupport = true; }) cudaPkgs.ollama-cuda ];
          # For the `sglang` shell: SGLang compiles some of its GPU kernels
          # when it starts, which needs NVIDIA's compiler. A CUDA 13.0 folder
          # (the version SGLang's PyTorch is built for) with nvcc, the headers
          # and libcudart, the host compiler that CUDA version is paired with,
          # and ninja. Kept out of the `gpu` shell so that vLLM, which would
          # also start compiling kernels when it finds nvcc, is unchanged.
          cudaJit = let
            c = cudaPkgs.cudaPackages_13_0;
            parts = [ c.cuda_nvcc c.cuda_cudart c.cuda_cccl ] ++ pkgs.lib.optional (c ? cuda_crt) c.cuda_crt;
            outputsOf = part: map (o: part.${o})
              (builtins.filter (o: builtins.elem o part.outputs) [ "out" "dev" "lib" "include" "static" ]);
          in {
            home = pkgs.symlinkJoin {
              name = "cuda-13.0-jit";
              paths = pkgs.lib.concatMap outputsOf parts;
              postBuild = "if [ ! -e $out/lib64 ]; then ln -s lib $out/lib64; fi";
            };
            cc = c.backendStdenv.cc;
          };
          # A shell for running evaluations: the given hermeval package,
          # llama.cpp and Ollama at this flake's nixpkgs commit, and uv for
          # the engines Nix does not build (see engines/).
          #
          # pyarrow (for `hermeval fetch-dataset` on Parquet splits) is in
          # every shell, ready-built from nixpkgs' binary cache, except on
          # Intel Macs, where nixpkgs marks Arrow broken. There hermeval reads
          # Parquet with pyarrow's own wheel through uv.
          withPyarrow = ps: pkgs.lib.optional (system != "x86_64-darwin") ps.pyarrow;
          # On Apple silicon, llama.cpp build 12359 (nixpkgs' 1.0.0) in 26.11 fails one of
          # its own tests (test-quant-type-selection, which checks the
          # quantisation types chosen for a Qwen3.6-27B MXFP4 file; hermeval
          # never quantises), so nixpkgs' binary cache has no build of it
          # there. This skips that test alone; the build is otherwise
          # nixpkgs' own, built on the machine.
          llamaCpp =
            if system == "aarch64-darwin"
            then pkgs.llama-cpp.overrideAttrs (old: {
              disabledTests = (old.disabledTests or [ ]) ++ [ "test-quant-type-selection" ];
            })
            else pkgs.llama-cpp;
          runShell = package: runShellWith package [ llamaCpp pkgs.ollama ] withPyarrow;
          # `nix run` apps get uv too, at this flake's Python, so that
          # `fetch-dataset` (and the UI's Hub download) can read Parquet with
          # pyarrow's wheel where hermeval's environment has no pyarrow.
          uvForApps = ''
            export PATH="${pkgs.uv}/bin:$PATH"
            export UV_PYTHON_DOWNLOADS=never
            export UV_PYTHON="${python}/bin/python3"
          '';
          runShellWith = package: engines: extra:
            let runPython = python.withPackages (ps: [ package ] ++ extra ps);
            in pkgs.mkShell {
              # coreutils: the experiments' scripts use GNU options
              # (realpath -s), which macOS's own tools lack. lsof: how the
              # checklist finds the engine's process where /proc cannot
              # (macOS has its own; a container may have neither).
              packages = [ runPython pkgs.uv pkgs.coreutils pkgs.lsof ] ++ engines;
              shellHook = ''
                export HERMEVAL_NIX_REVISION="${revision}"
                # The store paths of the engines this shell provides, so that
                # the checklist can tell this flake's build of llama.cpp or
                # Ollama from any other Nix build of the same version.
                export HERMEVAL_NIX_ENGINES="${pkgs.lib.concatMapStringsSep " " toString engines}"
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
        in {
          packages = {
            default = hermeval;
            with-ui = hermeval-with-ui;
            # The UI's packages, which nixpkgs' binary cache does not have for
            # Intel Macs. CI builds this first and keeps it in its own cache.
            ci-deps = python.withPackages (ps: [ ps.shiny ]);
            inherit docs;
          };

          # `nix run .#ui [SPEC]`: the browser UI straight away, on SPEC or
          # run.toml in the current folder (created if missing).
          # `nix run .` is the command line.
          apps = {
            default = {
              type = "app";
              program = "${pkgs.writeShellScript "hermeval" ''
                export HERMEVAL_NIX_REVISION="${revision}"
                ${uvForApps}
                exec ${hermeval}/bin/hermeval "$@"
              ''}";
              meta.description = "hermeval: check, run and compare LLM evaluations";
            };
            ui = {
              type = "app";
              program = "${pkgs.writeShellScript "hermeval-ui" ''
                export HERMEVAL_NIX_REVISION="${revision}"
                ${uvForApps}
                exec ${hermeval-with-ui}/bin/hermeval ui "$@"
              ''}";
              meta.description = "hermeval's browser UI";
            };
          };

          devShells = {
            # Command line only: nothing is built on your machine.
            default = runShell hermeval;
            # The same, with `hermeval ui`.
            ui = runShell hermeval-with-ui;
          } // pkgs.lib.optionalAttrs (system != "x86_64-darwin") {
            # The same as `ui`, which has pyarrow now on every system but
            # Intel Macs; kept so that `nix develop .#hub` still works.
            hub = runShell hermeval-with-ui;
          } // pkgs.lib.optionalAttrs (system == "x86_64-linux") {
            # On a Linux machine with an NVIDIA GPU: llama.cpp and Ollama
            # built with CUDA, so that they run on the GPU.
            gpu = runShellWith hermeval cudaEngines withPyarrow;
            # For SGLang: hermeval and uv, with NVIDIA's compiler for the
            # kernels SGLang compiles when it starts. No llama.cpp or Ollama:
            # SGLang does not use them, and their CUDA builds are large
            # downloads from the NixOS CUDA cache (about 30 minutes on a fresh
            # GPU machine in review 17).
            #
            # uv installs SGLang for Python 3.12 (engines/sglang): one of its
            # dependencies (outlines-core 0.1.26, which SGLang 0.5.23 pins
            # through outlines) has no ready-built package for 3.13.
            sglang = let base = runShellWith hermeval [ ] withPyarrow; in pkgs.mkShell {
              inputsFrom = [ base ];
              packages = [ cudaJit.cc pkgs.ninja ];
              shellHook = base.shellHook + ''
                export UV_PYTHON="${pkgs.python312}/bin/python3"
                export CUDA_HOME="${cudaJit.home}"
                export PATH="$CUDA_HOME/bin:$PATH"
                export CXX=c++
                # nixpkgs' nvcc looks for headers beside itself; point it here.
                export NVCC_PREPEND_FLAGS="-I$CUDA_HOME/include -L$CUDA_HOME/lib64"
              '';
            };
          } // {
            # For working on hermeval: the package from source, pytest, ruff.
            dev = pkgs.mkShell {
              packages = [
                (python.withPackages (ps: [ ps.numpy ps.scipy ps.jinja2 ps.pyyaml ps.pytest ps.shiny ]))
                pkgs.ruff
              ];
              shellHook = ''
                # The checkout's source, wherever in it the shell is entered.
                root="$(git rev-parse --show-toplevel 2>/dev/null || echo "$PWD")"
                export PYTHONPATH="$root/pkg/python/src''${PYTHONPATH:+:$PYTHONPATH}"
              '';
            };
          };

          # `nix flake check` is everything CI runs. Building a package runs
          # its tests; the one with the UI also tests that the app builds.
          checks = {
            package = hermeval;
            inherit docs;
            # The installed command, used as a user would: every subcommand,
            # its errors, and every result stored in the repository.
            cli = pkgs.runCommand "hermeval-cli" {
              nativeBuildInputs = [ (python.withPackages (_: [ hermeval ])) ];
            } ''
              cp -r ${self} repo && chmod -R u+w repo && cd repo
              HOME=$TMPDIR sh ${./tests/nix/cli.sh}
              touch $out
            '';
            # The version, the documentation's links, the usage guide's example
            # spec and the engine lock files agree with the code.
            consistency = pkgs.runCommand "hermeval-consistency" {
              nativeBuildInputs = [ (python.withPackages (_: [ hermeval ])) ];
            } ''
              python3 ${./tests/nix/consistency.py} ${self}
              touch $out
            '';
            # `nix run .#ui` starts the UI's command with a spec name (its help
            # is printed here instead of starting a server).
            ui-app = pkgs.runCommand "hermeval-ui-app" { } ''
              HOME=$TMPDIR ${self.apps.${system}.ui.program} --help > help.txt
              grep -q 'the spec file to edit' help.txt
              touch $out
            '';
            # Every shell builds: what `nix develop` gives users.
            shell-default = self.devShells.${system}.default;
            shell-ui = self.devShells.${system}.ui;
            shell-dev = self.devShells.${system}.dev;
          } // pkgs.lib.optionalAttrs (system == "x86_64-linux") {
            # The GPU shell is evaluated, not built: its CUDA engines come
            # from the CUDA cache, which CI does not use.
            shell-gpu-evaluates = pkgs.writeText "hermeval-gpu-shell"
              (builtins.unsafeDiscardStringContext self.devShells.${system}.gpu.drvPath);
            shell-sglang-evaluates = pkgs.writeText "hermeval-sglang-shell"
              (builtins.unsafeDiscardStringContext self.devShells.${system}.sglang.drvPath);
          } // {
            # The package as another flake gets it, through the overlay.
            overlay = (import nixpkgs' {
              inherit system;
              overlays = [ self.overlays.default ];
            }).hermeval;
            with-ui = hermeval-with-ui;
            # The citation file is valid CITATION.cff.
            citation = pkgs.runCommand "hermeval-citation" { nativeBuildInputs = [ pkgs.cffconvert ]; } ''
              cffconvert --validate -i ${./CITATION.cff}
              touch $out
            '';
            # Every source file names its licence, and the Python package
            # carries the same LICENSE and NOTICE as the repository.
            licence = pkgs.runCommand "hermeval-licence" { } ''
              cd ${self}
              # The harness's own files, shipped unchanged beside a suite's
              # task files, keep their MIT licence (LICENSE-lm-evaluation-harness).
              missing=$(find pkg tools tests experiments flake.nix -type f \
                \( -name '*.py' -o -name '*.nix' -o -name '*.css' -o -name '*.sh' \) \
                -not -path 'pkg/python/src/hermeval/suites/*/tasks/*' \
                -exec grep -L 'SPDX-License-Identifier: Apache-2.0' {} +) || true
              if [ -n "$missing" ]; then echo "no licence header: $missing"; exit 1; fi
              cmp LICENSE pkg/python/LICENSE
              cmp NOTICE pkg/python/NOTICE
              touch $out
            '';
            ruff = pkgs.runCommand "hermeval-ruff" { nativeBuildInputs = [ pkgs.ruff ]; } ''
              cd ${./pkg/python}
              ruff check --no-cache .
              ruff format --check --no-cache .
              touch $out
            '';
          };
        };
      perSystem = outputName: builtins.listToAttrs (map
        (system: {
          name = system;
          value = (forSystem system).${outputName};
        })
        systems);
    in {
      # For your own nixpkgs: adds `pkgs.hermeval` (the command line).
      overlays.default = final: prev: { hermeval = (packagesFor final).hermeval; };
      packages = perSystem "packages";
      apps = perSystem "apps";
      devShells = perSystem "devShells";
      checks = perSystem "checks";
    };
}
