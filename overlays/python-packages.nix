{ config, final, snapshot }:
let
  definition = snapshot.python;
  interpreterDefinition = builtins.getAttr definition.interpreter config.pythonEnvironments;
  baseInterpreter = builtins.getAttr interpreterDefinition.package final;
  # packageOverrides (not pkgs.overrideScope) so that withPackages below
  # builds from the overridden package set.
  interpreter = baseInterpreter.override {
    packageOverrides = import ./python-overrides.nix;
    self = interpreter;
  };
  customPackageDirectory = ../pkgs/python-packages/by-name;
  customPackages = builtins.readDir customPackageDirectory;
in
assert baseInterpreter.version == interpreterDefinition.version;
{
  inherit interpreter;
  environment = interpreter.withPackages (ps:
    map (name:
      if builtins.hasAttr name customPackages
        && customPackages.${name} == "directory"
      then ps.callPackage (customPackageDirectory + "/${name}/default.nix") { }
      else builtins.getAttr name ps
    ) definition.packages
  );
}
