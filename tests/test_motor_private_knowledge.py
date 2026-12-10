"""Private target/scope gates and honest shared-dispatch uncertainty."""
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/mindie-agent/skills/motor-knowledge/scripts/knowledge.py"


@pytest.fixture
def bridge(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("motor_private_knowledge", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine, settings, adapter = [tmp_path / name for name in ("engine.json", "settings.json", "adapter.json")]
    settings.write_text(json.dumps(dict(repository="owner/private", branch="main", project_roots=[str(tmp_path)])))
    engine.write_text(json.dumps(dict(domain="motor", community_config=str(settings), redactor_executable=sys.executable,
                                     feeds=[dict(domain="motor", repository="owner/private", ref="main")])))
    adapter.write_text(json.dumps(dict(python=sys.executable, domain_configs=dict(motor=str(engine)))))
    monkeypatch.setenv("MINDIE_AGENT_CONFIG", str(adapter))
    monkeypatch.setenv("CODEX_THREAD_ID", "unit-test-host-identity")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "distill"])
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b'{"inputs":[],"task_state":"completed","proposal":{}}')))
    return module, settings


def test_public_target_never_reaches_shared_dispatch(bridge, monkeypatch):
    module, _ = bridge
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(dict(isPrivate=False, nameWithOwner="owner/private")))
    monkeypatch.setattr(module.subprocess, "run", run)
    with pytest.raises(ValueError, match="verified private"):
        module.main()
    assert len(calls) == 1 and calls[0][:3] == ["gh", "repo", "view"]


def test_outside_scope_never_contacts_github(bridge, monkeypatch, tmp_path):
    module, settings = bridge
    value = json.loads(settings.read_text()); value["project_roots"] = [str(tmp_path / "other")]
    settings.write_text(json.dumps(value))
    def forbidden(*args, **kwargs):
        pytest.fail("out-of-scope write reached external process")
    monkeypatch.setattr(module.subprocess, "run", forbidden)
    with pytest.raises(ValueError, match="outside the authorized"):
        module.main()


@pytest.mark.parametrize("outcome", ["timeout", "missing_receipt"])
def test_dispatch_uncertainty_is_not_replayed(bridge, monkeypatch, capsys, outcome):
    module, _ = bridge
    calls = []
    def run(argv, **kwargs):
        calls.append(argv)
        if argv[0] == "gh":
            return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(dict(isPrivate=True, nameWithOwner="owner/private")))
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(argv, 1)
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="no receipt")
    monkeypatch.setattr(module.subprocess, "run", run)
    assert module.main() == 2
    result = json.loads(capsys.readouterr().out)
    assert result["structuredContent"]["submission_state"] == "uncertain"
    assert result["structuredContent"]["automatic_retry"] is False
    assert len(calls) == 2
