# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""hermeval installed with pip (review 19): its revision is not taken from
another project's repository, and the version tells builds apart."""

import json
import shutil
import subprocess
import sys

import pytest

from hermeval import manifest, runner


def _git(directory, *arguments):
    if shutil.which("git") is None:
        pytest.skip("git is not available")
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments],
        cwd=directory,
        check=True,
        capture_output=True,
    )


def _repository(root, package):
    package.mkdir(parents=True)
    (package / "manifest.py").write_text("# a copy\n")
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "one")
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def no_build(monkeypatch):
    # As in a pip install or a checkout: no _build module from the Nix build.
    monkeypatch.setitem(sys.modules, "hermeval._build", None)


def test_a_venv_inside_another_project_gives_no_revision(
    tmp_path, monkeypatch, no_build
):
    project = tmp_path / "project"
    package = project / ".venv/lib/python3.12/site-packages/hermeval"
    _repository(project, package)
    monkeypatch.setattr(manifest, "__file__", str(package / "manifest.py"))
    assert manifest.hermeval_revision() is None


def test_hermevals_own_checkout_gives_its_commit(tmp_path, monkeypatch, no_build):
    checkout = tmp_path / "hermeval"
    package = checkout / "pkg/python/src/hermeval"
    commit = _repository(checkout, package)
    monkeypatch.setattr(manifest, "__file__", str(package / "manifest.py"))
    assert manifest.hermeval_revision() == commit


def test_outside_any_repository_gives_no_revision(tmp_path, monkeypatch, no_build):
    package = tmp_path / "site-packages/hermeval"
    package.mkdir(parents=True)
    monkeypatch.setattr(manifest, "__file__", str(package / "manifest.py"))
    assert manifest.hermeval_revision() is None


def test_resuming_with_another_version_is_refused(tmp_path):
    path = tmp_path / "manifest.json"
    record = {
        "hermeval_revision": None,
        "environment": None,
        "hermeval_version": "0.7.0",
    }
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="hermeval version: 0.7.0 then, 0.7.1 now"):
        runner._same_build(path, {**record, "hermeval_version": "0.7.1"}, False)
    runner._same_build(path, dict(record), False)  # the same version resumes


def test_the_environment_item_names_the_kind_of_installation(monkeypatch):
    from hermeval import preflight

    monkeypatch.delenv("HERMEVAL_NIX_REVISION", raising=False)

    def message(path):
        monkeypatch.setattr(preflight, "__file__", path)
        found = []
        preflight._environment(
            lambda name, status, text, *rest, **kw: found.append(text)
        )
        return found[0]

    pip = message(
        "/home/someone/.venv/lib/python3.12/site-packages/hermeval/preflight.py"
    )
    assert "installed with pip" in pip
    store = message(
        "/nix/store/abc-hermeval/lib/python3.12/site-packages/hermeval/preflight.py"
    )
    assert "runs from the Nix store" in store and "pip" not in store
    checkout = message("/home/someone/hermeval/pkg/python/src/hermeval/preflight.py")
    assert "not in hermeval's Nix environment" in checkout
