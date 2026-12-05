import os
import shutil
import subprocess
import tempfile

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def run_cmd(cmd, cwd=None, env=None):
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        cmd,
        cwd=cwd,
        env=merged_env,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )


def create_installed_sandbox(extra_env=None, install_flags=None):
    tmp = tempfile.mkdtemp(prefix="bmc-test-")
    cmd = [os.path.join(REPO_ROOT, "install.sh"), tmp, "-y"]
    if install_flags:
        cmd.extend(install_flags)
    res = run_cmd(cmd, cwd=REPO_ROOT, env=extra_env)
    if res.returncode != 0:
        shutil.rmtree(tmp, ignore_errors=True)
        raise RuntimeError(f"install.sh failed ({res.returncode}):\n{res.stdout}\n{res.stderr}")
    return tmp


def init_git_repo(path):
    run_cmd(["git", "init", "-b", "master"], cwd=path)
    run_cmd(["git", "config", "user.email", "test@example.com"], cwd=path)
    run_cmd(["git", "config", "user.name", "BMC Test"], cwd=path)
