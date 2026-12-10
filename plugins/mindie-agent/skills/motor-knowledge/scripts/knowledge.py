"""Bridge explicit Motor knowledge calls to the installed shared dispatcher.

Uses the host-exported chat identity and the caller's actual cwd. It never
starts an agent, grants consent, scans transcripts, or writes public targets.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

MAX_BYTES = 2 * 1024 * 1024


def load_object(path):
    with Path(path).open(encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def adapter_config():
    explicit = os.environ.get("MINDIE_AGENT_CONFIG")
    if explicit:
        return Path(explicit).expanduser()
    base = os.environ.get("MINDIE_CONFIG_HOME")
    if base:
        return Path(base).expanduser() / "codex.json"
    config_base = (Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming")))
                   if os.name == "nt" else Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))))
    return config_base / "mindie-agent/codex.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["query", "explain", "sync", "distill", "feedback"])
    options = parser.parse_args()
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Selected input exceeds 2 MiB")
    arguments = json.loads(raw or b"{}")
    if not isinstance(arguments, dict) or any(str(key).startswith("_") for key in arguments):
        raise ValueError("Arguments must be an object without internal identity fields")
    if arguments.get("domain", "motor") != "motor":
        raise ValueError("This bridge only selects the motor domain")
    arguments["domain"] = "motor"
    if options.operation == "distill" and not isinstance(arguments.get("proposal"), dict):
        raise ValueError("Provide the current Agent's foreground proposal; no background agent is started")
    config_path = adapter_config().resolve(strict=True)
    adapter = load_object(config_path)
    engine_path = Path(adapter["domain_configs"]["motor"])
    if not engine_path.is_absolute():
        raise ValueError("Motor engine path must be absolute")
    engine = load_object(engine_path)
    if engine.get("domain") != "motor":
        raise ValueError("Registered engine does not declare motor")
    settings = load_object(engine["community_config"])
    repository, branch = settings.get("repository"), settings.get("branch", "main")
    feeds = engine.get("feeds")
    if not repository or not isinstance(feeds, list) or not feeds or any(
        feed.get("domain") != "motor" or feed.get("repository") != repository
        or feed.get("ref", "main") != branch for feed in feeds
    ):
        raise ValueError("Motor read feeds and contribution target must agree")
    python = Path(adapter["python"])
    if not python.is_absolute() or not python.is_file():
        raise ValueError("Installed MindIE Python is unavailable")
    session = next((os.environ[key].strip() for key in
                    ("CODEX_THREAD_ID", "MINDIE_SESSION_ID", "REMOTE_DEV_SESSION_ID")
                    if os.environ.get(key, "").strip()), None)
    if not session:
        raise ValueError("No host-exported chat identity; run inside the Agent")
    # Verify live visibility before any call that can queue outbound content.
    if options.operation in {"distill", "feedback"}:
        scanner = Path(engine.get("redactor_executable", ""))
        if options.operation == "distill" and (not scanner.is_file() or not os.access(scanner, os.X_OK)):
            raise ValueError("Configured secret scanner is unavailable; install it through the existing framework before distilling")
        current = Path.cwd().resolve()
        roots = [Path(root).resolve() for root in settings.get("project_roots", []) if Path(root).is_absolute()]
        if not any(current.is_relative_to(root) for root in roots):
            raise ValueError("Current cwd is outside the authorized Motor project roots")
        metadata = json.loads(subprocess.run(
            ["gh", "repo", "view", repository, "--json", "isPrivate,nameWithOwner"],
            check=True, capture_output=True, text=True, timeout=30).stdout)
        if metadata.get("isPrivate") is not True or metadata.get("nameWithOwner", "").lower() != repository.lower():
            raise ValueError("Motor publication target must be a verified private repository")
    request = dict(operation="knowledge_" + options.operation, arguments=arguments,
                   host="codex", plugin_root=os.environ.get("PLUGIN_ROOT") or str(Path(__file__).resolve().parents[3]),
                   config_path=str(config_path), data_dir=os.environ.get("MINDIE_DATA_HOME") or str(Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))) / "plugins/data/mindie-agent-mindie-agent"),
                   session_id=session, cwd=str(Path.cwd().resolve()),
                   timeout_sec=450 if options.operation in {"sync", "distill"} else 35)
    try:
        completed = subprocess.run(
            [str(python), "-I", "-X", "utf8", "-m", "mindie_harness.mcp.knowledge_rpc"],
            input=json.dumps(request), capture_output=True, text=True, timeout=request["timeout_sec"] + 65)
    except subprocess.TimeoutExpired:
        print(json.dumps(dict(isError=True, structuredContent=dict(
            stage="shared_dispatch", submission_state="uncertain", automatic_retry=False,
            message="Shared dispatcher timed out; inspect the existing local/remote receipt before retrying"))))
        return 2
    for line in reversed(completed.stdout.splitlines()):
        if line.startswith("MINDIE_KRPC_JSON:"):
            result = json.loads(line.removeprefix("MINDIE_KRPC_JSON:"))
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2 if result.get("isError") else 0
    print(json.dumps(dict(isError=True, structuredContent=dict(
        stage="shared_dispatch", submission_state="uncertain", automatic_retry=False,
        message=f"Shared dispatcher returned no valid receipt (exit {completed.returncode}); inspect existing state"))))
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        print(json.dumps(dict(isError=True, bridge_error=str(error), automatic_retry=False), ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2)
