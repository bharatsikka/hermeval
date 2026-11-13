# Custom Python packages

One directory per Python package that nixpkgs does not provide:

```text
pkgs/python-packages/by-name/<package-name>/default.nix
```

The expression is called with the selected Python interpreter's package
scope. Add the directory name to a bundle's `python-packages.nix` to include
it; a custom package takes precedence over a nixpkgs package of the same name.
