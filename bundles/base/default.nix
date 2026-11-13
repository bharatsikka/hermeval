# No engine: the runner, the analysis and the tests.
{
  name = "base";
  platforms = [ "aarch64-darwin" "x86_64-darwin" "x86_64-linux" "aarch64-linux" ];

  python = {
    interpreter = "python312";
    packages = import ./python-packages.nix;
  };
  tools = import ./tool-packages.nix;
}
