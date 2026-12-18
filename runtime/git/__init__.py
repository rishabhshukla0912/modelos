"""Git worktree helpers for isolated agent workspaces.

Creates and manages worktrees so concurrent agents do not collide
on the same working tree.
"""

import asyncio


async def is_git_repo(path: str) -> bool:
    proc = await asyncio.create_subprocess_exec(
        "git", "rev-parse", "--is-inside-work-tree",
        cwd=path,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    return await proc.wait() == 0


async def create_worktree(repo_path: str, worktree_path: str, branch: str | None = None) -> dict:
    """Create a new worktree. Returns status dict."""
    if not await is_git_repo(repo_path):
        return {"ok": False, "error": "not a git repository"}

    cmd = ["git", "worktree", "add"]
    if branch:
        cmd.extend(["-b", branch])
    cmd.append(worktree_path)

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=repo_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return {
        "ok": proc.returncode == 0,
        "path": worktree_path,
        "branch": branch,
        "stdout": stdout.decode(errors="replace"),
        "stderr": stderr.decode(errors="replace"),
    }


async def remove_worktree(repo_path: str, worktree_path: str, force: bool = False) -> dict:
    cmd = ["git", "worktree", "remove"]
    if force:
        cmd.append("--force")
    cmd.append(worktree_path)

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=repo_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return {
        "ok": proc.returncode == 0,
        "stdout": stdout.decode(errors="replace"),
        "stderr": stderr.decode(errors="replace"),
    }


async def list_worktrees(repo_path: str) -> list[str]:
    proc = await asyncio.create_subprocess_exec(
        "git", "worktree", "list", "--porcelain",
        cwd=repo_path,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate()
    lines = stdout.decode(errors="replace").splitlines()
    paths = []
    for line in lines:
        if line.startswith("worktree "):
            paths.append(line.split(" ", 1)[1])
    return paths
