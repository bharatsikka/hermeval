# Interpreters a bundle may select. The version is asserted, so a nixpkgs
# update that changes the interpreter fails loudly instead of silently.
{
  python312 = {
    package = "python312";
    version = "3.12.14";
  };
}
