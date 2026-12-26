"""C1 (P0-D5): scripts/bootstrap.sh in a throwaway repo with a local submodule remote.

`uv` is a stub on PATH and scripts/install-pre-push.sh is a stub in the temp repo; both log what
they were given. Git is real.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP = ROOT / "scripts" / "bootstrap.sh"
STARTER_IN_SUB = "integrations/server-starter-all-features/python/examples"
STARTER = f"vendor/ag-ui/{STARTER_IN_SUB}"
STARTER_LOCK = """
[[package]]
name = "local-path"
source = { directory = "../sdk" }

[[package]]
name = "local-editable"
source = { editable = "." }

[[package]]
name = "compiled-one"
source = { registry = "https://pypi.org/simple" }

[[package]]
name = "pure-two"
source = { registry = "https://pypi.org/simple" }
"""


def script(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(0o755)


def clean_env() -> dict[str, str]:
    """No GIT_* from a calling hook, no user or system git config, local submodules allowed."""
    drop = ("GIT_", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONDONTWRITEBYTECODE")
    env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_COUNT="1",
        GIT_CONFIG_KEY_0="protocol.file.allow",
        GIT_CONFIG_VALUE_0="always",
        GIT_AUTHOR_NAME="t",
        GIT_AUTHOR_EMAIL="t@example.invalid",
        GIT_COMMITTER_NAME="t",
        GIT_COMMITTER_EMAIL="t@example.invalid",
    )
    return env


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=clean_env(),
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def commit(repo: Path, message: str) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)


@dataclass
class Lab:
    clone: Path
    pin: str
    bin: Path
    uv_log: Path
    hook_log: Path

    def run(
        self, root: Path | None = None, path: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = clean_env()
        env["PATH"] = path or f"{self.bin}{os.pathsep}{env['PATH']}"
        return subprocess.run(
            [str((root or self.clone) / "scripts" / "bootstrap.sh")],
            cwd=self.bin,  # not the repo: bootstrap finds it from its own location
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )


@pytest.fixture
def lab(tmp_path: Path) -> Lab:
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    git(upstream, "init", "-q")
    (upstream / "spec.txt").write_text("pinned\n")
    (upstream / STARTER_IN_SUB).mkdir(parents=True)
    (upstream / STARTER_IN_SUB / "uv.lock").write_text(STARTER_LOCK)
    commit(upstream, "pinned")
    pin = git(upstream, "rev-parse", "HEAD")

    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q")
    hook_log = tmp_path / "hook.log"
    (origin / "scripts").mkdir()
    shutil.copy(BOOTSTRAP, origin / "scripts" / "bootstrap.sh")
    script(origin / "scripts" / "install-pre-push.sh", f'echo "args=$#" >> "{hook_log}"\n')
    git(origin, "submodule", "add", "-q", upstream.as_uri(), "vendor/ag-ui")
    commit(origin, "lab")
    # The pin is not the remote's tip, so a shallow init has to ask for the commit itself.
    commit(upstream, "later")

    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(origin), str(clone))

    fake = tmp_path / "bin"
    uv_log = tmp_path / "uv.log"
    logged = "$PWD|$*|${UV_PROJECT_ENVIRONMENT:-}|${PYTHONDONTWRITEBYTECODE:-}"
    logged += "|${UV_PYTHON:-}|${UV_PYTHON_PREFERENCE:-}|${UV_PYTHON_DOWNLOADS:-}"
    script(fake / "uv", f'echo "{logged}" >> "{uv_log}"\n')
    return Lab(clone, pin, fake, uv_log, hook_log)


def assert_refused(done: subprocess.CompletedProcess[str], lab: Lab, *words: str) -> None:
    assert done.returncode == 1, done.stdout + done.stderr
    lines = done.stderr.strip().splitlines()
    assert len(lines) == 1, done.stderr
    assert lines[0].startswith("bootstrap: ")
    for word in words:
        assert word in lines[0]
    assert not lab.uv_log.exists()
    assert not lab.hook_log.exists()


def test_fresh_clone_succeeds(lab: Lab) -> None:
    done = lab.run()
    assert done.returncode == 0, done.stderr
    sub = lab.clone / "vendor" / "ag-ui"
    assert git(sub, "rev-parse", "HEAD") == lab.pin
    assert git(sub, "rev-parse", "--is-shallow-repository") == "true"
    checked = subprocess.run(
        ["python3", "-c", "import sys; print(sys._base_executable)"],
        env=clean_env(),
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    python = f"{checked}|only-system|never"  # the python3 it checked, and no download
    # Wheels only for every third-party package, so a missing wheel never starts a compiler.
    wheels = "--no-build-package=compiled-one --no-build-package=pure-two"
    assert lab.uv_log.read_text().splitlines() == [
        f"{lab.clone}|sync --frozen|||{python}",
        f"{lab.clone}|sync --frozen --no-dev --project {STARTER} {wheels}"
        f"|{lab.clone}/.venv-subject|1|{python}",
    ]
    assert lab.hook_log.read_text().splitlines() == ["args=0"]
    assert "scripts/gate.sh" in done.stdout.strip().splitlines()[-1]


def test_second_run_and_linked_worktree_succeed(lab: Lab, tmp_path: Path) -> None:
    assert lab.run().returncode == 0
    assert lab.run().returncode == 0
    linked = tmp_path / "linked"
    git(lab.clone, "worktree", "add", "-q", str(linked))
    done = lab.run(root=linked)
    assert done.returncode == 0, done.stderr
    assert git(linked / "vendor" / "ag-ui", "rev-parse", "HEAD") == lab.pin


def test_wrong_submodule_commit_is_refused_and_not_moved(lab: Lab) -> None:
    assert lab.run().returncode == 0
    lab.uv_log.unlink()
    lab.hook_log.unlink()
    sub = lab.clone / "vendor" / "ag-ui"
    commit(sub, "the user's own work")
    moved = git(sub, "rev-parse", "HEAD")

    done = lab.run()

    assert_refused(done, lab, "vendor/ag-ui", moved, lab.pin, "git submodule update")
    assert git(sub, "rev-parse", "HEAD") == moved


def test_old_python_is_refused(lab: Lab) -> None:
    script(
        lab.bin / "python3",
        'if [ "$1" = --version ]; then echo "Python 3.11.9"; exit 0; fi\nexit 1\n',
    )
    done = lab.run()
    assert_refused(done, lab, "3.12 to 3.14", "Python 3.11.9")
    assert not (lab.clone / "vendor" / "ag-ui" / ".git").exists()


def test_python_3_15_is_refused_with_the_reason(lab: Lab) -> None:
    fake = "import sys; sys.version_info = (3, 15, 0); exec(sys.argv[1])"
    script(
        lab.bin / "python3",
        'if [ "$1" = --version ]; then echo "Python 3.15.0"; exit 0; fi\n'
        f'exec "{sys.executable}" -c "{fake}" "$2"\n',
    )
    done = lab.run()
    assert_refused(done, lab, "3.12 to 3.14", "Python 3.15.0", "pydantic-core")
    assert not (lab.clone / "vendor" / "ag-ui" / ".git").exists()


def test_missing_uv_is_refused_with_the_install_url(lab: Lab, tmp_path: Path) -> None:
    only = tmp_path / "only"
    only.mkdir()
    for tool in ("bash", "git", "dirname"):
        found = shutil.which(tool)
        assert found
        (only / tool).symlink_to(found)
    (only / "python3").symlink_to(sys.executable)
    done = lab.run(path=str(only))
    assert_refused(done, lab, "uv", "https://docs.astral.sh/uv/")


def test_unknown_argument_is_a_usage_error() -> None:
    done = subprocess.run([str(BOOTSTRAP), "--nope"], capture_output=True, text=True, timeout=30)
    assert done.returncode == 2
    assert "usage: scripts/bootstrap.sh" in done.stderr
