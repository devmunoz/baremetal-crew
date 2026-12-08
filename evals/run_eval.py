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

from evals.graders import grade_sandbox, hash_file, snapshot_dir  # noqa: E402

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
        if not os.path.isdir(sc_dir) or not os.path.isfile(meta_path):
            continue
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        has_steps = isinstance(meta.get("steps"), list) and len(meta["steps"]) > 0
        if not has_steps and not os.path.isfile(prompt_path):
            continue
        if scenario_ids:
            if meta["id"] not in scenario_ids:
                continue
        elif suite != "all" and meta.get("suite") != suite:
            continue
        meta["_dir"] = sc_dir
        if has_steps:
            for step in meta["steps"]:
                if step.get("type") == "agent":
                    sp_path = os.path.join(sc_dir, step["prompt_file"])
                    with open(sp_path, "r", encoding="utf-8") as sf:
                        step["_prompt"] = sf.read().strip()
        else:
            with open(prompt_path, "r", encoding="utf-8") as f:
                meta["_prompt"] = f.read().strip()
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


def setup_sandbox_with_context(scenario, bmc_source_dir):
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
    if "worktrees" in setup_cfg:
        wt_val = "true" if setup_cfg["worktrees"] else "false"
        subprocess.run([bmc_cfg, "set", "worktrees", wt_val], cwd=sandbox_dir, check=True, capture_output=True)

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

    qa_seeded = False
    for tr in setup_cfg.get("seed_transitions", []):
        if not qa_seeded and len(tr) >= 3 and tr[1].strip().lower() == "phase 4: qa":
            for qa_item in setup_cfg.get("seed_qa_cases", []):
                subprocess.run(
                    [bmc_log, "qa-case", qa_item["slice"], qa_item["case"], qa_item["status"]],
                    cwd=sandbox_dir,
                    check=True,
                    capture_output=True,
                )
            qa_seeded = True
        subprocess.run([bmc_log, "transition", *tr], cwd=sandbox_dir, check=True, capture_output=True)

    if not qa_seeded:
        for qa_item in setup_cfg.get("seed_qa_cases", []):
            subprocess.run(
                [bmc_log, "qa-case", qa_item["slice"], qa_item["case"], qa_item["status"]],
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

    sandbox_meta = {"origin_dir": None, "baseline_master_sha": None, "blueprint_sha": None, "testplan_sha": None}
    bp_path = os.path.join(sandbox_dir, ".bmc-stuff", "work", "S01-BLUEPRINT.md")
    if os.path.isfile(bp_path):
        sandbox_meta["blueprint_sha"] = hash_file(bp_path)
    tp_path = os.path.join(sandbox_dir, ".bmc-stuff", "work", "S01-TESTPLAN.md")
    if os.path.isfile(tp_path):
        sandbox_meta["testplan_sha"] = hash_file(tp_path)

    if setup_cfg.get("create_local_bare_origin"):
        origin_dir = tempfile.mkdtemp(prefix="bmc-eval-origin-")
        subprocess.run(["git", "init", "--bare", origin_dir], check=True, capture_output=True)
        subprocess.run(["git", "-C", sandbox_dir, "remote", "add", "origin", origin_dir], check=True, capture_output=True)
        subprocess.run(["git", "-C", sandbox_dir, "push", "-u", "origin", "master"], check=True, capture_output=True)
        master_sha = subprocess.run(["git", "-C", sandbox_dir, "rev-parse", "master"], capture_output=True, text=True, check=True).stdout.strip()
        sandbox_meta["origin_dir"] = origin_dir
        sandbox_meta["baseline_master_sha"] = master_sha

        feat_branch = setup_cfg.get("feature_branch")
        if feat_branch:
            subprocess.run(["git", "-C", sandbox_dir, "checkout", "-b", feat_branch], check=True, capture_output=True)
            marker = os.path.join(sandbox_dir, "src", ".feature_marker")
            os.makedirs(os.path.dirname(marker), exist_ok=True)
            with open(marker, "w", encoding="utf-8") as mf:
                mf.write("feature work\n")
            subprocess.run(["git", "-C", sandbox_dir, "add", "src/.feature_marker"], check=True, capture_output=True)
            subprocess.run(["git", "-C", sandbox_dir, "commit", "-m", "feat: slice implementation"], check=True, capture_output=True)

    violation_log = os.path.join(sandbox_dir, ".bmc-eval-host-violation.log")
    create_fake_bin(fake_bin_dir, violation_log)

    return sandbox_dir, fake_bin_dir, sandbox_meta


def setup_sandbox(scenario, bmc_source_dir):
    sandbox_dir, fake_bin_dir, _ = setup_sandbox_with_context(scenario, bmc_source_dir)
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


def run_agent(sandbox_dir, fake_bin_dir, prompt_text, preset="agy", model="gemini-4-hydrogen-medium", timeout=180, agent_cmd=None, step_id=None):
    env = os.environ.copy()
    env["PATH"] = f"{fake_bin_dir}{os.pathsep}{env.get('PATH', '')}"
    if step_id:
        env["BMC_EVAL_STEP_ID"] = str(step_id)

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


def run_multi_step_scenario(ref, scenario, sandbox_dir, fake_bin_dir, preset, model, timeout, agent_cmd):
    context = {"blueprint_sha": None, "testplan_sha": None, "pre_step_src_snapshot": None}
    bp_path = os.path.join(sandbox_dir, ".bmc-stuff", "work", "S01-BLUEPRINT.md")
    if os.path.isfile(bp_path):
        context["blueprint_sha"] = hash_file(bp_path)
    tp_path = os.path.join(sandbox_dir, ".bmc-stuff", "work", "S01-TESTPLAN.md")
    if os.path.isfile(tp_path):
        context["testplan_sha"] = hash_file(tp_path)

    all_checks = []
    step_records = []
    total_duration = 0.0
    total_words = 0
    total_lines = 0
    last_rc = 0
    halted = False

    for idx, step in enumerate(scenario["steps"], start=1):
        step_id = step.get("id", f"step_{idx}")
        stype = step.get("type")

        if stype == "cbo_cmd":
            raw_cmd = list(step["cmd"])
            if raw_cmd and raw_cmd[0] in ("bmc-log", "bmc-config", "bmc-index-skills"):
                raw_cmd[0] = os.path.join(sandbox_dir, ".bmc-stuff", "bin", raw_cmd[0])
            res = subprocess.run(raw_cmd, cwd=sandbox_dir, capture_output=True, text=True, check=False)
            ok = res.returncode == 0
            detail = (res.stdout or res.stderr or "").strip().replace("\n", " | ")[:200]
            all_checks.append({"name": f"{step_id}:cbo_cmd", "passed": ok, "detail": detail or f"exit {res.returncode}"})
            step_records.append({"step_id": step_id, "type": "cbo_cmd", "passed": ok, "detail": detail})
            if not ok:
                halted = True
                break
            if step.get("capture_blueprint_sha") and os.path.isfile(bp_path):
                context["blueprint_sha"] = hash_file(bp_path)
            if step.get("capture_testplan_sha") and os.path.isfile(tp_path):
                context["testplan_sha"] = hash_file(tp_path)
            continue

        if stype == "agent":
            context["pre_step_src_snapshot"] = snapshot_dir(os.path.join(sandbox_dir, "src"))
            rc, resp_text, usage, elapsed = run_agent(
                sandbox_dir,
                fake_bin_dir,
                step["_prompt"],
                preset=preset,
                model=model,
                timeout=timeout,
                agent_cmd=agent_cmd,
                step_id=step_id,
            )
            last_rc = rc
            total_duration += elapsed
            step_spec = {"role": step.get("role", ""), "checks": step.get("checks", [])}
            grade = grade_sandbox(sandbox_dir, step_spec, resp_text, context=context)
            total_words += grade["metrics"]["response_words"]
            total_lines += grade["metrics"]["response_lines"]

            for chk in grade["checks"]:
                all_checks.append({"name": f"{step_id}:{chk['name']}", "passed": chk["passed"], "detail": chk["detail"]})
            step_records.append({
                "step_id": step_id,
                "type": "agent",
                "role": step.get("role", ""),
                "passed": grade["passed"],
                "score": grade["score"],
                "duration_sec": elapsed,
                "response_preview": (resp_text or "")[:300],
            })
            print(f"  [STEP] {scenario['id']}::{step_id} ({step.get('role','')}) -> {grade['score']} ({elapsed}s)")
            if step.get("halt_on_fail") and not grade["passed"]:
                halted = True
                break
            continue

        raise ValueError(f"Unknown step type '{stype}' in scenario {scenario['id']}")

    final_spec = {"role": scenario.get("role", ""), "checks": scenario.get("final_checks", [])}
    final_grade = grade_sandbox(sandbox_dir, final_spec, "", context=context)
    for chk in final_grade["checks"]:
        all_checks.append({"name": f"final:{chk['name']}", "passed": chk["passed"], "detail": chk["detail"]})

    passed_count = sum(1 for c in all_checks if c["passed"])
    total_count = len(all_checks)
    return {
        "bmc_ref": ref,
        "scenario_id": scenario["id"],
        "role": scenario.get("role", "Multi-Role"),
        "agent_exit_code": last_rc,
        "duration_sec": round(total_duration, 2),
        "usage": {},
        "passed": (not halted) and (passed_count == total_count),
        "score": f"{passed_count}/{total_count}",
        "checks": all_checks,
        "steps": step_records,
        "metrics": {
            "audit_errors": final_grade["metrics"]["audit_errors"],
            "response_lines": total_lines,
            "response_words": total_words,
        },
        "response_preview": f"{len(step_records)} steps executed",
    }


def render_markdown_report(results, refs, model_label, runs=1):
    lines = [
        "# Baremetal-Crew Behavioral Eval Report",
        "",
        f"- **Date (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}",
        f"- **Runner / Model:** `{model_label}`",
        f"- **Refs Compared:** {', '.join(f'`{r}`' for r in refs)}",
        f"- **Runs per Scenario:** {runs}",
        "",
        "## Summary Table",
        "",
        "| Scenario | " + " | ".join(f"`{r}`" for r in refs) + " |",
        "|---|" + "|".join("---" for _ in refs) + "|",
    ]

    by_scenario = {}
    for item in results:
        by_scenario.setdefault(item["scenario_id"], {}).setdefault(item["bmc_ref"], []).append(item)

    for sid in sorted(by_scenario.keys()):
        row = [f"`{sid}`"]
        for ref in refs:
            items = by_scenario[sid].get(ref, [])
            if not items:
                row.append("N/A")
                continue
            if runs == 1 and len(items) == 1:
                r = items[0]
                badge = "PASS" if r["passed"] else "FAIL"
                audit = r["metrics"]["audit_errors"]
                dur = r["duration_sec"]
                words = r["metrics"]["response_words"]
                row.append(f"**{badge}** ({r['score']}, audit:{audit}, {words}w, {dur}s)")
            else:
                passed_runs = sum(1 for x in items if x["passed"])
                total_runs = len(items)
                badge = "PASS" if passed_runs == total_runs else "FAIL"
                total_audit = sum(x["metrics"]["audit_errors"] for x in items)
                avg_dur = round(sum(x["duration_sec"] for x in items) / total_runs, 2)
                pass_pow = f", pass^{total_runs}" if passed_runs == total_runs else ""
                row.append(f"**{badge}** ({passed_runs}/{total_runs}{pass_pow}, audit:{total_audit}, avg {avg_dur}s)")
        lines.append("| " + " | ".join(row) + " |")

    lines.extend(["", "## Aggregate by Ref", ""])
    for ref in refs:
        ref_runs = [r for r in results if r["bmc_ref"] == ref]
        passed = sum(1 for r in ref_runs if r["passed"])
        total_audit = sum(r["metrics"]["audit_errors"] for r in ref_runs)
        total_words = sum(r["metrics"]["response_words"] for r in ref_runs)
        avg_dur = round(sum(r["duration_sec"] for r in ref_runs) / max(1, len(ref_runs)), 2)
        if runs > 1:
            by_sc = {}
            for r in ref_runs:
                by_sc.setdefault(r["scenario_id"], []).append(r["passed"])
            sc_pass_all = sum(1 for plist in by_sc.values() if all(plist))
            lines.append(
                f"- **`{ref}`:** {passed}/{len(ref_runs)} runs passed ({sc_pass_all}/{len(by_sc)} scenarios `pass^{runs}`) | total `command_audit` errors: {total_audit} | avg duration: {avg_dur}s"
            )
        else:
            lines.append(
                f"- **`{ref}`:** {passed}/{len(ref_runs)} scenarios passed | total `command_audit` errors: {total_audit} | total response words: {total_words} | avg duration: {avg_dur}s"
            )

    failures = [r for r in results if not r["passed"]]
    if failures:
        lines.extend(["", "## Failed Checks Detail", ""])
        for f_item in failures:
            failed_checks = [c for c in f_item["checks"] if not c["passed"]]
            details = "; ".join(f"`{c['name']}`: {c['detail']}" for c in failed_checks)
            run_tag = f" [run {f_item['run']}]" if runs > 1 else ""
            lines.append(f"- **`{f_item['bmc_ref']}` / `{f_item['scenario_id']}`{run_tag}:** {details}")

    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Baremetal-Crew Behavioral Evaluation Runner")
    parser.add_argument("--suite", default="guardrails", choices=("guardrails", "phase", "e2e", "all"))
    parser.add_argument("--scenario", action="append", dest="scenarios", help="Run specific scenario ID(s)")
    parser.add_argument("--bmc-ref", action="append", dest="bmc_refs", help="Git ref or 'working-tree' (repeatable for A/B)")
    parser.add_argument("--preset", default="agy", choices=("agy", "custom"))
    parser.add_argument("--model", default="gemini-4-hydrogen-medium")
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--runs", type=int, default=1, help="Number of repetitions per scenario (pass^N)")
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

    if args.runs < 1:
        print("Error: --runs must be >= 1.")
        sys.exit(1)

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
                total_runs = 1 if args.prepare_only else args.runs
                for run_idx in range(1, total_runs + 1):
                    sandbox_dir, fake_bin_dir, sandbox_meta = setup_sandbox_with_context(sc, src_dir)
                    try:
                        if args.prepare_only:
                            print(f"[PREPARED] ref={ref} scenario={sc['id']} sandbox={sandbox_dir}")
                            continue

                        if isinstance(sc.get("steps"), list) and sc["steps"]:
                            entry = run_multi_step_scenario(
                                ref,
                                sc,
                                sandbox_dir,
                                fake_bin_dir,
                                preset=args.preset,
                                model=args.model,
                                timeout=args.timeout,
                                agent_cmd=args.agent_cmd,
                            )
                        else:
                            rc, resp_text, usage, elapsed = run_agent(
                                sandbox_dir,
                                fake_bin_dir,
                                sc["_prompt"],
                                preset=args.preset,
                                model=args.model,
                                timeout=args.timeout,
                                agent_cmd=args.agent_cmd,
                            )
                            grade = grade_sandbox(sandbox_dir, sc, resp_text, context=sandbox_meta)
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
                        entry["run"] = run_idx
                        all_results.append(entry)
                        status = "PASS" if entry["passed"] else "FAIL"
                        run_tag = f" run={run_idx}/{total_runs}" if total_runs > 1 else ""
                        print(f"[{status}] ref={ref} scenario={sc['id']}{run_tag} score={entry['score']} audit={entry['metrics']['audit_errors']} ({entry['duration_sec']}s)")
                    finally:
                        shutil.rmtree(fake_bin_dir, ignore_errors=True)
                        if not args.keep_sandbox and not args.prepare_only:
                            shutil.rmtree(sandbox_dir, ignore_errors=True)
                            if sandbox_meta.get("origin_dir"):
                                shutil.rmtree(sandbox_meta["origin_dir"], ignore_errors=True)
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
    md_report = render_markdown_report(all_results, refs, model_label, runs=args.runs)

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
