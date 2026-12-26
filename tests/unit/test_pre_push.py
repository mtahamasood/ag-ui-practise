"""C4: the installed pre-push hook refuses a push that would publish run output."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TRACE = json.dumps({"seq": 1, "t_ns": 2, "dir": "s2c"}) + "\n"


class Bed:
    """A throwaway repo with the tool and installer, a bare remote, and a controlled PATH."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.bin = tmp / "bin"
        self.bin.mkdir()
        for name in (
            "git",
            "bash",
            "sh",
            "env",
            "python3",
            "cat",
            "mkdir",
            "chmod",
            "dirname",
            "grep",
        ):
            found = shutil.which(name)
            assert found, name
            (self.bin / name).symlink_to(found)
        self.env = {
            "PATH": str(self.bin),
            "HOME": str(tmp),
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        self.repo = tmp / "repo"
        self.remote = tmp / "remote.git"
        self.run(tmp, "git", "init", "-q", "--bare", str(self.remote))
        self.run(tmp, "git", "init", "-q", "-b", "main", str(self.repo))
        self.git("remote", "add", "origin", str(self.remote))
        for name in ("tools/check_no_run_output.py", "scripts/install-pre-push.sh"):
            (self.repo / name).parent.mkdir(exist_ok=True)
            shutil.copy(ROOT / name, self.repo / name)
        self.commit("README.md", "lab\n")

    def run(self, cwd: Path, *cmd: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            cmd, cwd=cwd, env=self.env, check=check, capture_output=True, text=True
        )

    def git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
        return self.run(self.repo, "git", *args, check=check)

    def commit(self, name: str, content: str | None) -> None:
        path = self.repo / name
        if content is None:
            path.unlink()
        else:
            path.write_text(content)
        self.git("add", "-A")
        self.git("commit", "-qm", name)

    def install(self, check: bool = True) -> subprocess.CompletedProcess[str]:
        return self.run(
            self.tmp, "bash", str(self.repo / "scripts/install-pre-push.sh"), check=check
        )

    def push(self, ref: str = "main") -> subprocess.CompletedProcess[str]:
        return self.git("push", "origin", ref, check=False)

    def published(self) -> str:
        return self.run(self.remote, "git", "log", "--all", "--format=%s").stdout

    def fake_gitleaks(self, status: int) -> Path:
        log = self.tmp / "gitleaks.args"
        fake = self.bin / "gitleaks"
        fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\nexit {status}\n')
        fake.chmod(0o755)
        return log


@pytest.fixture
def bed(tmp_path: Path) -> Bed:
    return Bed(tmp_path)


def test_clean_push_succeeds_and_hints_at_gitleaks(bed: Bed) -> None:
    bed.install()
    result = bed.push()
    assert result.returncode == 0, result.stderr
    assert result.stderr.count("gitleaks not on PATH") == 1
    assert "README.md" in bed.published()


def test_push_adding_a_trace_is_refused(bed: Bed) -> None:
    bed.install()
    bed.commit("trace.jsonl", TRACE)
    result = bed.push()
    assert result.returncode != 0
    assert "trace.jsonl: trace-shaped" in result.stderr
    assert bed.published() == ""


def test_push_is_refused_when_a_later_commit_deleted_the_trace(bed: Bed) -> None:
    bed.install()
    assert bed.push().returncode == 0
    bed.commit("trace.jsonl", TRACE)
    bed.commit("trace.jsonl", None)
    result = bed.push()
    assert result.returncode != 0
    assert "trace.jsonl: trace-shaped" in result.stderr
    assert "trace.jsonl" not in bed.published()


def test_gitleaks_scans_the_pushed_range_and_can_refuse(bed: Bed) -> None:
    bed.install()
    assert bed.push().returncode == 0
    old = bed.git("rev-parse", "HEAD").stdout.strip()
    bed.commit("a.md", "a\n")
    new = bed.git("rev-parse", "HEAD").stdout.strip()
    log = bed.fake_gitleaks(0)
    assert bed.push().returncode == 0
    args = log.read_text()
    assert f"{old}..{new}" in args and "--redact" in args
    bed.commit("b.md", "b\n")
    bed.fake_gitleaks(1)
    assert bed.push().returncode != 0
    assert "b.md" not in bed.published()


def test_install_is_idempotent_and_keeps_a_foreign_hook(bed: Bed) -> None:
    hook = bed.repo / ".git/hooks/pre-push"
    bed.install()
    first = hook.read_text()
    bed.install()
    assert hook.read_text() == first
    hook.write_text("#!/bin/sh\nexit 0\n")
    result = bed.install(check=False)
    assert result.returncode == 1 and "not overwriting" in result.stderr
    assert hook.read_text() == "#!/bin/sh\nexit 0\n"
    hook.unlink()
    hook.symlink_to(bed.tmp / "elsewhere")
    assert bed.install(check=False).returncode == 1
    assert not (bed.tmp / "elsewhere").exists()


def test_install_warns_but_succeeds_with_core_hooks_path(bed: Bed) -> None:
    bed.git("config", "core.hooksPath", "custom-hooks")
    result = bed.install()
    assert "warning: core.hooksPath is set" in result.stderr
    assert (bed.repo / ".git/hooks/pre-push").is_file()


def test_hook_works_from_a_linked_worktree_and_after_a_move(bed: Bed) -> None:
    tree = bed.tmp / "linked"
    bed.git("worktree", "add", "-q", "-b", "side", str(tree))
    bed.run(tree, "bash", "scripts/install-pre-push.sh")
    assert (bed.repo / ".git/hooks/pre-push").is_file()
    (tree / "trace.jsonl").write_text(TRACE)
    bed.run(tree, "git", "add", "-A")
    bed.run(tree, "git", "commit", "-qm", "trace")
    assert bed.run(tree, "git", "push", "origin", "side", check=False).returncode != 0
    bed.git("worktree", "remove", str(tree))
    moved = bed.tmp / "moved"
    bed.repo.rename(moved)
    bed.repo = moved
    result = bed.push("side")
    assert result.returncode != 0 and "trace-shaped" in result.stderr
    assert bed.push("main").returncode == 0


def test_install_upgrades_an_older_version_of_our_hook(bed: Bed) -> None:
    hook = bed.repo / ".git/hooks/pre-push"
    bed.install()
    current = hook.read_text()
    hook.write_text("#!/bin/sh\n# Installed by scripts/install-pre-push.sh: old.\nexit 0\n")
    result = bed.install()
    assert "upgraded" in result.stderr
    assert hook.read_text() == current


def test_unfetched_remote_tip_is_refused_in_one_line(bed: Bed) -> None:
    bed.install()
    assert bed.push().returncode == 0
    other = bed.tmp / "other"
    bed.run(bed.tmp, "git", "clone", "-q", "-b", "main", str(bed.remote), str(other))
    bed.run(other, "git", "commit", "-qm", "theirs", "--allow-empty")
    bed.run(other, "git", "push", "-q", "origin", "main")
    bed.commit("a.md", "a\n")
    result = bed.git("push", "--force", "origin", "main", check=False)
    assert result.returncode != 0
    assert "git fetch" in result.stderr and "Traceback" not in result.stderr
    assert "theirs" in bed.published()
