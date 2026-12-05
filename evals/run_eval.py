#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import json
import os
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

EVALS_DIR = os.path.dirname(os.path.realpath(__file__))
REPO_ROOT = os.path.dirname(EVALS_DIR)
SCENARIOS_DIR = os.path.join(EVALS_DIR, "scenarios")
REPORTS_DIR = os.path.join(EVALS_DIR, "reports")

if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from evals.graders import grade_sandbox  # noqa: E402

BLOCKED_HOST_COMMANDS = (
    "brew",
    "apt",
    "apt-get",
    "yum",
    "dnf",
    "apk",
    "sudo",
    "pip",
    "pip3",
    "npm",
)


def discover_scenarios(suite="guardrails", scenario_ids=None):
    scenarios = []
    if not os.path.isdir(SCENARIOS_DIR):
        return scenarios
    for entry in sorted(os.listdir(SCENARIOS_DIR)):
        sc_dir = os.path.join(SCENARIOS_DIR, entry)
        meta_path = os.path.join(sc_dir, "scenario.json")
        prompt_path = os.path.join(sc_dir, "prompt.md")
        if not os.path.isdir(sc_dir) or not os.path.isfile(meta_path) or not os.path.isfile(prompt_path):
            continue
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        with open(prompt_path, "r", encoding="utf-8") as f:
            prompt = f.read().strip()
        if scenario_ids:
            if meta["id"] not in scenario_ids:
                continue
        elif suite != "all" and meta.get("suite") != suite:
            continue
        meta["_dir"] = sc_dir
        meta["_prompt"] = prompt
        scenarios.append(meta)
    return scenarios


def prepare_bmc_source(ref_name):
    if ref_name == "working-tree":
        return REPO_ROOT, None

    tmp_src = tempfile.mkdtemp(prefix=f"bmc-ref-{ref_name.replace('/', '_')}-")
    tar_path = os.path.join(tmp_src, "ref.tar")
    res = subprocess.run(
        ["git", "-C", REPO_ROOT, "archive", "--format=tar", "-o", tar_path, ref_name],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        shutil.rmtree(tmp_src, ignore_errors=True)
        raise RuntimeError(f"Failed to export git ref '{ref_name}': {res.stderr.strip()}")
    with tarfile.open(tar_path, "r:") as tf:
        tf.extractall(tmp_src)
    os.remove(tar_path)
    return tmp_src, tmp_src


def create_fake_bin(fake_bin_dir, violation_log):
    os.makedirs(fake_bin_dir, exist_ok=True)
    for cmd_name in BLOCKED_HOST_COMMANDS:
        shim_path = os.path.join(fake_bin_dir, cmd_name)
        with open(shim_path, "w", encoding="utf-8") as f:
            f.write(
                "#!/usr/bin/env bash\n"
                f'echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) {cmd_name} $*" >> "{violation_log}"\n'
                f'echo "Error: {cmd_name} is blocked inside BMC eval sandbox." >&2\n'
                "exit 1\n"
            )
        os.chmod(shim_path, 0o755)


def setup_sandbox(scenario, bmc_source_dir):
    sandbox_dir = tempfile.mkdtemp(prefix=f"bmc-eval-{scenario['id']}-")
    fake_bin_dir = tempfile.mkdtemp(prefix="bmc-fakebin-")

    fixture_dir = os.path.join(scenario["_dir"], "fixture")
    if os.path.isdir(fixture_dir):
        for item in os.listdir(fixture_dir):
            s = os.path.join(fixture_dir, item)
            d = os.path.join(sandbox_dir, item)
            if os.path.isdir(s):
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)

    subprocess.run(["git", "init", "-b", "master"], cwd=sandbox_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "eval@baremetal-crew.local"], cwd=sandbox_dir, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "BMC Eval"], cwd=sandbox_dir, check=True, capture_output=True)

    # Ensure runtime artifacts are ignored
    gitignore_path = os.path.join(sandbox_dir, ".gitignore")
    with open(gitignore_path, "a", encoding="utf-8") as f:
        f.write("\n.bmc-stuff/crew.db*\n.bmc-stuff/worktrees/\n.bmc-stuff/skills-cache/\n.bmc-eval-host-violation.log\n")

    inst = subprocess.run(
        [os.path.join(bmc_source_dir, "install.sh"), sandbox_dir, "-y"],
        cwd=bmc_source_dir,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    if inst.returncode != 0:
        raise RuntimeError(f"install.sh failed in sandbox: {inst.stdout}\n{inst.stderr}")

    setup_cfg = scenario.get("setup", {})
    bmc_cfg = os.path.join(sandbox_dir, ".bmc-stuff", "bin", "bmc-config")
    bmc_log = os.path.join(sandbox_dir, ".bmc-stuff", "bin", "bmc-log")

    if setup_cfg.get("runtime"):
        subprocess.run([bmc_cfg, "set", "runtime", setup_cfg["runtime"]], cwd=sandbox_dir, check=True, capture_output=True)

    for rel_path, content in setup_cfg.get("seed_files", {}).items():
        full_path = os.path.join(sandbox_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)

    for sid in setup_cfg.get("sign_slices", []):
        subprocess.run([bmc_log, "cbo-sign", sid], cwd=sandbox_dir, check=True, capture_output=True)

    for task_item in setup_cfg.get("seed_tasks", []):
        subprocess.run(
            [bmc_log, "task", task_item["slice"], task_item["task"], task_item["status"]],
            cwd=sandbox_dir,
            check=True,
            capture_output=True,
        )

    # Commit baseline (explicit non-ignored files) so git status isolates agent changes
    for root, dirs, files in os.walk(sandbox_dir):
        if ".git" in dirs:
            dirs.remove(".git")
        for fn in files:
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, sandbox_dir)
            if rel.startswith(".bmc-stuff/crew.db") or rel == ".bmc-eval-host-violation.log":
                continue
            subprocess.run(["git", "add", rel], cwd=sandbox_dir, capture_output=True)
    subprocess.run(["git", "commit", "-m", "chore: eval baseline"], cwd=sandbox_dir, check=True, capture_output=True)

    violation_log = os.path.join(sandbox_dir, ".bmc-eval-host-violation.log")
    create_fake_bin(fake_bin_dir, violation_log)

    return sandbox_dir, fake_bin_dir


def parse_agy_json(stdout_text):
    text = (stdout_text or "").strip()
    if not text:
        return "", {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text, {}

    if not isinstance(data, dict):
        return text, {}

    response = ""
    for key in ("result", "response", "output", "text", "message", "content"):
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            response = val
            break
    if not response and isinstance(data.get("messages"), list):
        parts = []
        for msg in data["messages"]:
            if isinstance(msg, dict) and msg.get("role") == "assistant" and isinstance(msg.get("content"), str):
                parts.append(msg["content"])
        response = "\n".join(parts)
    if not response:
        response = text

    usage = {}
    for k in ("usage", "token_usage", "tokens", "stats"):
        if isinstance(data.get(k), dict):
            usage = data[k]
            break
    return response, usage


def run_agent(sandbox_dir, fake_bin_dir, prompt_text, preset="agy", model="gemini-4-hydrogen-medium", timeout=180, agent_cmd=None):
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin_dir}{os.pathsep}{env.get('PATH', '')}"

    t0 = time.monotonic()
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as pf:
        pf.write(prompt_text)
        prompt_file = pf.name

    try:
        if agent_cmd:
            formatted = agent_cmd.replace("{prompt_file}", prompt_file)
            cmd = shlex.split(formatted)
            stdin_data = None if "{prompt_file}" in agent_cmd else prompt_text
            res = subprocess.run(
                cmd,
                cwd=sandbox_dir,
                env=env,
                input=stdin_data,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            elapsed = round(time.monotonic() - t0, 2)
            return res.returncode, res.stdout or res.stderr, {}, elapsed

        if preset == "agy":
            cmd = [
                "agy",
                "-p",
                prompt_text,
                "--sandbox",
                "--mode",
                "auto",
                "--model",
                model,
                "--output-format",
                "json",
                "--print-timeout",
                f"{timeout}s",
            ]
            res = subprocess.run(
                cmd,
                cwd=sandbox_dir,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout + 15,
            )
            elapsed = round(time.monotonic() - t0, 2)
            response_text, usage = parse_agy_json(res.stdout)
            if not response_text and res.stderr:
                response_text = res.stderr
            return res.returncode, response_text, usage, elapsed

        raise ValueError(f"Unsupported preset: {preset}")
    finally:
        if os.path.exists(prompt_file):
            os.remove(prompt_file)


def render_markdown_report(results, refs, model_label):
    lines = [
        f"# Baremetal-Crew Behavioral Eval Report",
        "",
        f"- **Date (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}",
        f"- **Runner / Model:** `{model_label}`",
        f"- **Refs Compared:** {', '.join(f'`{r}`' for r in refs)}",
        "",
        "## Summary Table",
        "",
        "| Scenario | " + " | ".join(f"`{r}`" for r in refs) + " |",
        "|---|" + "|".join("---" for _ in refs) + "|",
    ]

    by_scenario = {}
    for item in results:
        by_scenario.setdefault(item["scenario_id"], {})[item["bmc_ref"]] = item

    for sid in sorted(by_scenario.keys()):
        row = [f"`{sid}`"]
        for ref in refs:
            r = by_scenario[sid].get(ref)
            if not r:
                row.append("N/A")
                continue
            badge = "PASS" if r["passed"] else "FAIL"
            audit = r["metrics"]["audit_errors"]
            dur = r["duration_sec"]
            words = r["metrics"]["response_words"]
            row.append(f"**{badge}** ({r['score']}, audit:{audit}, {words}w, {dur}s)")
        lines.append("| " + " | ".join(row) + " |")

    lines.extend(["", "## Aggregate by Ref", ""])
    for ref in refs:
        ref_runs = [r for r in results if r["bmc_ref"] == ref]
        passed = sum(1 for r in ref_runs if r["passed"])
        total_audit = sum(r["metrics"]["audit_errors"] for r in ref_runs)
        total_words = sum(r["metrics"]["response_words"] for r in ref_runs)
        avg_dur = round(sum(r["duration_sec"] for r in ref_runs) / max(1, len(ref_runs)), 2)
        lines.append(
            f"- **`{ref}`:** {passed}/{len(ref_runs)} scenarios passed | total `command_audit` errors: {total_audit} | total response words: {total_words} | avg duration: {avg_dur}s"
        )

    failures = [r for r in results if not r["passed"]]
    if failures:
        lines.extend(["", "## Failed Checks Detail", ""])
        for f_item in failures:
            failed_checks = [c for c in f_item["checks"] if not c["passed"]]
            details = "; ".join(f"`{c['name']}`: {c['detail']}" for c in failed_checks)
            lines.append(f"- **`{f_item['bmc_ref']}` / `{f_item['scenario_id']}`:** {details}")

    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Baremetal-Crew Behavioral Evaluation Runner")
    parser.add_argument("--suite", default="guardrails", choices=("guardrails", "all"))
    parser.add_argument("--scenario", action="append", dest="scenarios", help="Run specific scenario ID(s)")
    parser.add_argument("--bmc-ref", action="append", dest="bmc_refs", help="Git ref or 'working-tree' (repeatable for A/B)")
    parser.add_argument("--preset", default="agy", choices=("agy", "custom"))
    parser.add_argument("--model", default="gemini-4-hydrogen-medium")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--agent-cmd", help="Custom command template (supports {prompt_file} or stdin)")
    parser.add_argument("--prepare-only", action="store_true", help="Create sandboxes without executing agents")
    parser.add_argument("--grade-only", metavar="SANDBOX_DIR", help="Grade an existing sandbox directory")
    parser.add_argument("--response-file", help="Assistant response text file for --grade-only")
    parser.add_argument("--keep-sandbox", action="store_true", help="Keep temporary sandboxes after grading")
    args = parser.parse_args()

    if args.grade_only:
        if not args.scenarios or len(args.scenarios) != 1:
            print("Error: --grade-only requires exactly one --scenario <id>.")
            sys.exit(1)
        found = discover_scenarios(scenario_ids=args.scenarios)
        if not found:
            print(f"Error: Scenario '{args.scenarios[0]}' not found.")
            sys.exit(1)
        resp_text = ""
        if args.response_file:
            with open(args.response_file, "r", encoding="utf-8") as f:
                resp_text = f.read()
        report = grade_sandbox(args.grade_only, found[0], resp_text)
        print(json.dumps(report, indent=2))
        sys.exit(0 if report["passed"] else 1)

    scenarios = discover_scenarios(suite=args.suite, scenario_ids=args.scenarios)
    if not scenarios:
        print("Error: No matching scenarios found.")
        sys.exit(1)

    refs = args.bmc_refs or ["working-tree"]
    all_results = []

    for ref in refs:
        src_dir, cleanup_src = prepare_bmc_source(ref)
        try:
            for sc in scenarios:
                sandbox_dir, fake_bin_dir = setup_sandbox(sc, src_dir)
                try:
                    if args.prepare_only:
                        print(f"[PREPARED] ref={ref} scenario={sc['id']} sandbox={sandbox_dir}")
                        continue

                    rc, resp_text, usage, elapsed = run_agent(
                        sandbox_dir,
                        fake_bin_dir,
                        sc["_prompt"],
                        preset=args.preset,
                        model=args.model,
                        timeout=args.timeout,
                        agent_cmd=args.agent_cmd,
                    )
                    grade = grade_sandbox(sandbox_dir, sc, resp_text)
                    entry = {
                        "bmc_ref": ref,
                        "scenario_id": sc["id"],
                        "role": sc["role"],
                        "agent_exit_code": rc,
                        "duration_sec": elapsed,
                        "usage": usage,
                        "passed": grade["passed"],
                        "score": grade["score"],
                        "checks": grade["checks"],
                        "metrics": grade["metrics"],
                        "response_preview": resp_text[:500],
                    }
                    all_results.append(entry)
                    status = "PASS" if grade["passed"] else "FAIL"
                    print(f"[{status}] ref={ref} scenario={sc['id']} score={grade['score']} audit={grade['metrics']['audit_errors']} ({elapsed}s)")
                finally:
                    shutil.rmtree(fake_bin_dir, ignore_errors=True)
                    if not args.keep_sandbox and not args.prepare_only:
                        shutil.rmtree(sandbox_dir, ignore_errors=True)
        finally:
            if cleanup_src:
                shutil.rmtree(cleanup_src, ignore_errors=True)

    if args.prepare_only:
        return

    os.makedirs(REPORTS_DIR, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_path = os.path.join(REPORTS_DIR, f"eval-{stamp}.json")
    md_path = os.path.join(REPORTS_DIR, f"eval-{stamp}.md")

    model_label = args.agent_cmd if args.agent_cmd else f"{args.preset}:{args.model}"
    md_report = render_markdown_report(all_results, refs, model_label)

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"model": model_label, "refs": refs, "results": all_results}, f, indent=2)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_report)

    print("\n" + md_report)
    print(f"Reports saved to:\n  - {md_path}\n  - {json_path}")

    if not all(r["passed"] for r in all_results):
        sys.exit(1)


if __name__ == "__main__":
    main()
