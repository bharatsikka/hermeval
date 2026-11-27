# SPDX-FileCopyrightText: 2026 Bharat Sikka
# SPDX-License-Identifier: Apache-2.0

"""The seventeenth review's issues: SGLang's radix cache changing answers
between repeats with nothing said before the run (BB1), and a prompt text
pin left over from an earlier render setting, caught by the spec check."""

import pytest

from hermeval import preflight
from hermeval.spec import problems


def validate(spec):
    return problems(spec)[0]


RADIX = "SGLang reuses work between requests"


def repeatability(checks):
    return [c for c in checks if c.name == "repeatability"]


def radix_warnings(checks):
    return [c for c in repeatability(checks) if c.message.startswith(RADIX)]


def sglang(engine, write_spec, deterministic, radix_disabled, flags=""):
    if deterministic is not None:
        engine.server_info = {
            "enable_deterministic_inference": deterministic,
            "disable_radix_cache": radix_disabled,
        }
    extra = f'flags = "{flags}"' if flags else ""
    return write_spec(engine_name="sglang", engine_extra=extra)


def test_radix_cache_on_without_deterministic_mode_warns(engine, write_spec):
    spec = sglang(engine, write_spec, deterministic=False, radix_disabled=False)
    checks = preflight.preflight(spec)
    found = radix_warnings(checks)
    assert [c.status for c in found] == ["warning"]
    assert "--enable-deterministic-inference" in found[0].fix
    assert "--disable-radix-cache" in found[0].fix
    # The warning keeps the run below hermetic.
    assert "repeatability" in preflight.missing_for(checks, "hermetic")


@pytest.mark.parametrize(
    "deterministic, radix_disabled", [(True, False), (False, True), (True, True)]
)
def test_deterministic_mode_or_no_radix_cache_is_quiet(
    engine, write_spec, deterministic, radix_disabled
):
    spec = sglang(engine, write_spec, deterministic, radix_disabled)
    assert not radix_warnings(preflight.preflight(spec))


def test_radix_cache_blocks_when_determinism_is_required(engine, write_spec):
    engine.server_info = {
        "enable_deterministic_inference": False,
        "disable_radix_cache": False,
    }
    spec = write_spec(engine_name="sglang")
    text = spec.read_text()
    assert "[determinism]\n" in text
    spec.write_text(text.replace("[determinism]\n", "[determinism]\nrequired = true\n"))
    assert [c.status for c in radix_warnings(preflight.preflight(spec))] == ["blocked"]


@pytest.mark.parametrize(
    "flags, warned",
    [
        ("", True),
        ("--disable-radix-cache", False),
        ("--enable-deterministic-inference", False),
    ],
)
def test_without_server_info_the_flags_decide(engine, write_spec, flags, warned):
    # No /server_info: SGLang's radix cache is on by default.
    spec = sglang(engine, write_spec, None, None, flags)
    assert bool(radix_warnings(preflight.preflight(spec))) is warned


def test_other_engines_are_not_affected(engine, write_spec):
    spec = write_spec(engine_name="hosted")
    assert not radix_warnings(preflight.preflight(spec))


# ---- a text pin left over with render = "engine"


def _spec(render):
    return {
        "prompt": {
            "template": "{question}",
            "render": render,
            "text_sha256": "ab" * 32,
        }
    }


def test_text_pin_with_render_engine_is_refused_by_the_spec_check():
    errors = validate(_spec("engine"))
    assert any(
        "prompt.text_sha256" in error and "remove" in error for error in errors
    ), errors


@pytest.mark.parametrize("render", ["hermeval", "plain"])
def test_text_pin_is_fine_where_hermeval_makes_the_text(render):
    errors = validate(_spec(render))
    assert not any("prompt.text_sha256 pins" in error for error in errors), errors
