# The hermeval Python package, built from this repository.
{
  lib,
  buildPythonPackage,
  hatchling,
  numpy,
  scipy,
  pytestCheckHook,
}:
buildPythonPackage {
  pname = "hermeval";
  version = "0.0.1";
  pyproject = true;
  src = ../../../../pkg/python;

  build-system = [ hatchling ];
  dependencies = [
    numpy
    scipy
  ];

  nativeCheckInputs = [ pytestCheckHook ];
  pythonImportsCheck = [ "hermeval" ];

  meta = {
    description = "Hermetic LLM evaluation: pinned engines, models, prompts and settings";
    license = lib.licenses.asl20;
    mainProgram = "hermeval";
  };
}
