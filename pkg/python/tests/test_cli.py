import pytest

from hermeval.cli import main


def test_an_engine_that_is_not_running_is_one_line(write_spec, engine, capsys):
    spec = write_spec(engine_name="llama.cpp")
    engine.server.shutdown()
    engine.server.server_close()
    with pytest.raises(SystemExit) as stopped:
        main(["check", str(spec)])
    assert "cannot reach the engine" in str(stopped.value)
    assert "is it running?" in str(stopped.value)


def test_a_wrong_hash_is_one_line(write_spec, engine):
    with pytest.raises(SystemExit) as stopped:
        main(["check", str(write_spec(dataset_sha256="bb"))])
    assert str(stopped.value).startswith("hermeval: ")
    assert "the spec declares bb" in str(stopped.value)


def test_hash_prints_what_is_not_pinned(write_spec, engine, capsys):
    main(["hash", str(write_spec())])
    lines = capsys.readouterr().out.splitlines()
    assert len(lines[0]) == 64
    assert lines[1] == "not pinned: dataset.sha256"
