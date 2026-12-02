from __future__ import annotations

import argparse
import getpass
import json
import os
import random
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlparse

_CACHE_TTL_SECONDS = 300.0
_GITHUB_PROFILE_CACHE: dict[str, tuple[float, dict[str, Any] | None]] = {}
_GITHUB_REPOS_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_GH_CLI_CACHE: tuple[float, dict[str, Any] | None] | None = None


def is_remote_url(repo_input: str) -> bool:
    """Return True if `repo_input` looks like a remote Git URL."""
    if re.match(r"^(https?|ssh|git|file)://", repo_input, re.IGNORECASE):
        return True
    if re.match(r"^[^@\s]+@[^:\s]+:.+", repo_input):
        return True
    return False


def normalize_remote_url(url: str) -> str:
    """Normalize a Git remote URL for equality comparisons."""
    cleaned = url.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]
    return cleaned.lower()


def repo_name_from_url(url: str) -> str:
    """Extract a collision-safe local directory name from a Git remote URL."""
    parsed = urlparse(url)
    path = parsed.path if parsed.scheme else url.split(":", 1)[-1]
    parts = [p for p in path.strip("/").split("/") if p]
    if parts and parts[-1].endswith(".git"):
        parts[-1] = parts[-1][:-4]
    slug = "__".join(parts[-2:]) if len(parts) >= 2 else (parts[-1] if parts else "repo")
    return re.sub(r"[^A-Za-z0-9._-]", "_", slug) or "repo"


def run_git(args: list[str], cwd: str | None = None, env: dict[str, str] | None = None, capture: bool = False) -> str:
    """Execute a git command and return stdout if `capture` is True."""
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        text=True,
        capture_output=capture,
        check=True,
    )
    return result.stdout.strip() if capture else ""


def prompt_int(label: str, min_value: int, max_value: int | None = None) -> int:
    """Prompt the user until a valid integer within bounds is entered."""
    while True:
        raw = input(f"{label}: ").strip()
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid whole number.")
            continue
        if value < min_value or (max_value is not None and value > max_value):
            bound_msg = f"between {min_value} and {max_value}" if max_value is not None else f">= {min_value}"
            print(f"Please enter a number {bound_msg}.")
            continue
        return value


def prompt_non_empty(label: str) -> str:
    """Prompt the user until a non-empty string is entered."""
    while True:
        raw = input(f"{label}: ").strip()
        if raw:
            return raw
        print("Input cannot be empty.")


def prompt_yes_no(label: str, default: bool = True) -> bool:
    """Prompt the user for a yes/no confirmation."""
    suffix = "[Y/n]" if default else "[y/N]"
    while True:
        raw = input(f"{label} {suffix}: ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please answer y or n.")


def get_current_branch(repo_dir: str) -> str:
    """Return the active branch name, defaulting to `main` on unborn repos."""
    try:
        branch = run_git(["symbolic-ref", "--short", "HEAD"], cwd=repo_dir, capture=True)
        return branch or "main"
    except subprocess.CalledProcessError:
        return "main"


def get_remote_url(repo_dir: str, remote: str = "origin") -> str:
    """Return the configured remote URL, or an empty string if unset."""
    try:
        return run_git(["remote", "get-url", remote], cwd=repo_dir, capture=True)
    except subprocess.CalledProcessError:
        return ""


def get_global_identity() -> dict[str, str]:
    """Read configured global/current git user.name, user.email, github.user, and OS username."""
    identity: dict[str, str] = {}
    for key in ("user.name", "user.email", "github.user", "credential.https://github.com.username"):
        try:
            identity[key] = run_git(["config", key], capture=True)
        except subprocess.CalledProcessError:
            identity[key] = ""
    try:
        identity["os_user"] = getpass.getuser()
    except Exception:
        identity["os_user"] = ""
    return identity


def extract_github_owner(repo_input: str) -> str | None:
    """Extract the GitHub owner/username from a GitHub HTTPS or SSH repo URL."""
    cleaned = (repo_input or "").strip()
    if not cleaned:
        return None
    ssh_match = re.match(r"^(?:ssh://)?git@github\.com[:/]([^/\s]+)/[^/\s]+", cleaned, re.IGNORECASE)
    if ssh_match:
        return ssh_match.group(1)
    parsed = urlparse(cleaned)
    if parsed.scheme in ("http", "https") and (parsed.hostname or "").lower() == "github.com":
        parts = [p for p in parsed.path.strip("/").split("/") if p]
        if len(parts) >= 2:
            return parts[0]
    return None


def _noreply_username_from_email(email: str) -> str | None:
    """Extract GitHub username from a `users.noreply.github.com` address, if present."""
    match = re.match(r"^(?:\d+\+)?([^@]+)@users\.noreply\.github\.com$", email.strip(), re.IGNORECASE)
    return match.group(1) if match else None


def fetch_github_profile(username: str, timeout: float = 3.0) -> dict[str, Any] | None:
    """Fetch public GitHub profile details for `username`, cached with TTL."""
    key = username.strip().lower()
    if not key:
        return None
    now = time.monotonic()
    cached = _GITHUB_PROFILE_CACHE.get(key)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    url = f"https://api.github.com/users/{username.strip()}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "CommitForge/1.0",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
        _GITHUB_PROFILE_CACHE[key] = (now, None)
        return None

    login = data.get("login") or username
    uid = data.get("id")
    created_at = data.get("created_at") or ""
    profile = {
        "login": login,
        "id": uid,
        "name": data.get("name") or login,
        "email": data.get("email"),
        "noreply_email": f"{uid}+{login}@users.noreply.github.com" if uid and login else None,
        "created_at": created_at,
        "created_year": int(created_at[:4]) if len(created_at) >= 4 and created_at[:4].isdigit() else None,
        "avatar_url": data.get("avatar_url"),
        "html_url": data.get("html_url"),
        "type": data.get("type"),
    }
    _GITHUB_PROFILE_CACHE[key] = (now, profile)
    return profile


def fetch_github_repos(username: str, limit: int = 8, timeout: float = 3.0) -> list[dict[str, Any]]:
    """Fetch recently updated public GitHub repositories for `username`, cached with TTL."""
    key = f"{username.strip().lower()}:{limit}"
    if not username.strip():
        return []
    now = time.monotonic()
    cached = _GITHUB_REPOS_CACHE.get(key)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    url = f"https://api.github.com/users/{username.strip()}/repos?sort=updated&per_page={limit}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "CommitForge/1.0",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_list = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError):
        _GITHUB_REPOS_CACHE[key] = (now, [])
        return []

    repos = [
        {
            "name": item.get("name") or "",
            "clone_url": item.get("clone_url") or "",
            "html_url": item.get("html_url") or "",
            "default_branch": item.get("default_branch") or "main",
        }
        for item in raw_list
        if isinstance(item, dict) and item.get("clone_url")
    ]
    _GITHUB_REPOS_CACHE[key] = (now, repos)
    return repos


def detect_gh_cli_user() -> dict[str, Any] | None:
    """Return authenticated GitHub CLI (`gh`) user info if installed and logged in."""
    global _GH_CLI_CACHE
    now = time.monotonic()
    if _GH_CLI_CACHE and (now - _GH_CLI_CACHE[0]) < 60.0:
        return _GH_CLI_CACHE[1]

    if not shutil.which("gh"):
        _GH_CLI_CACHE = (now, None)
        return None
    try:
        proc = subprocess.run(
            ["gh", "api", "user"],
            text=True,
            capture_output=True,
            timeout=3,
            check=True,
        )
        data = json.loads(proc.stdout)
    except Exception:
        _GH_CLI_CACHE = (now, None)
        return None

    login = data.get("login")
    uid = data.get("id")
    created_at = data.get("created_at") or ""
    if not login:
        _GH_CLI_CACHE = (now, None)
        return None
    result = {
        "login": login,
        "id": uid,
        "name": data.get("name") or login,
        "email": data.get("email"),
        "noreply_email": f"{uid}+{login}@users.noreply.github.com" if uid else None,
        "created_year": int(created_at[:4]) if len(created_at) >= 4 and created_at[:4].isdigit() else None,
        "avatar_url": data.get("avatar_url"),
        "html_url": data.get("html_url"),
    }
    _GH_CLI_CACHE = (now, result)
    return result


def detect_user_info(repo_input: str | None = None, target_year: int | None = None) -> dict[str, Any]:
    """Automatically detect system Git user, optional `gh` CLI account, and GitHub profile/repos."""
    git_identity = get_global_identity()
    gh_user = detect_gh_cli_user()

    local_name = git_identity.get("user.name", "").strip()
    local_email = git_identity.get("user.email", "").strip()
    os_user = git_identity.get("os_user", "").strip()

    system_login = (
        (gh_user.get("login") if gh_user else None)
        or git_identity.get("github.user", "").strip()
        or git_identity.get("credential.https://github.com.username", "").strip()
        or _noreply_username_from_email(local_email)
        or ""
    )

    system_profile = fetch_github_profile(system_login) if system_login else None
    system_repos = fetch_github_repos(system_login) if system_login else []

    owner = extract_github_owner(repo_input or "")
    github_owner = fetch_github_profile(owner) if owner else None

    warnings: list[str] = []
    if not local_name or not local_email:
        warnings.append("Local Git user.name or user.email is not configured.")

    mismatch = False
    is_user_owner = bool(github_owner and github_owner.get("type") != "Organization")
    if is_user_owner:
        owner_login = (github_owner.get("login") or "").lower()
        noreply_user = _noreply_username_from_email(local_email)
        if noreply_user and owner_login and noreply_user.lower() != owner_login:
            mismatch = True
            warnings.append(
                f"Local Git email belongs to @{noreply_user}, but repository owner is @{github_owner['login']}."
            )

        created_year = github_owner.get("created_year")
        if target_year is not None and created_year and target_year < created_year:
            warnings.append(
                f"@{github_owner['login']} was created in {created_year}; GitHub only displays contributions from {created_year} onward."
            )
    elif system_profile and target_year is not None:
        created_year = system_profile.get("created_year")
        if created_year and target_year < created_year:
            warnings.append(
                f"@{system_profile['login']} was created in {created_year}; GitHub only displays contributions from {created_year} onward."
            )

    recommended: dict[str, str] | None = None
    if is_user_owner and (github_owner.get("noreply_email") or github_owner.get("email")):
        recommended = {
            "name": github_owner.get("name") or github_owner["login"],
            "email": github_owner.get("noreply_email") or github_owner.get("email"),
            "source": f"github.com/{github_owner['login']}",
            "login": github_owner["login"],
        }
    elif gh_user and (gh_user.get("noreply_email") or gh_user.get("email")):
        recommended = {
            "name": gh_user.get("name") or gh_user["login"],
            "email": gh_user.get("noreply_email") or gh_user.get("email"),
            "source": "gh CLI",
            "login": gh_user["login"],
        }
    elif local_name and local_email:
        recommended = {
            "name": local_name,
            "email": local_email,
            "source": "system git config",
            "login": system_login,
        }
    elif system_profile and (system_profile.get("noreply_email") or system_profile.get("email")):
        recommended = {
            "name": system_profile.get("name") or system_profile["login"],
            "email": system_profile.get("noreply_email") or system_profile.get("email"),
            "source": f"github.com/{system_profile['login']}",
            "login": system_profile["login"],
        }

    system_user = {
        "name": local_name or (gh_user or {}).get("name") or (system_profile or {}).get("name") or os_user,
        "email": local_email or (gh_user or {}).get("noreply_email") or (system_profile or {}).get("noreply_email") or "",
        "login": system_login,
        "os_user": os_user,
        "created_year": (system_profile or gh_user or {}).get("created_year"),
        "source": "gh CLI" if gh_user else ("git config" if (local_name or local_email) else ("os" if os_user else "")),
        "repos": system_repos,
    }

    return {
        "git_config": git_identity,
        "system_user": system_user,
        "gh_cli": gh_user,
        "github_owner": github_owner,
        "recommended": recommended,
        "identity_mismatch": mismatch,
        "warnings": warnings,
    }


def ensure_git_identity(
    repo_dir: str,
    interactive: bool = True,
    user_name: str | None = None,
    user_email: str | None = None,
) -> None:
    """Ensure local/global git user.name and user.email exist before committing."""
    overrides = {"user.name": (user_name or "").strip(), "user.email": (user_email or "").strip()}
    for key, label in (("user.name", "Git user.name"), ("user.email", "Git user.email")):
        if overrides[key]:
            run_git(["config", key, overrides[key]], cwd=repo_dir)
            continue
        try:
            value = run_git(["config", key], cwd=repo_dir, capture=True)
        except subprocess.CalledProcessError:
            value = ""
        if not value:
            if not interactive:
                raise ValueError(f"Missing {key}. Please provide {label} in the UI.")
            entered = prompt_non_empty(f"Missing {key}. Enter {label}")
            run_git(["config", key, entered], cwd=repo_dir)


def prepare_repo(
    repo_input: str,
    interactive: bool = True,
    user_name: str | None = None,
    user_email: str | None = None,
) -> tuple[str, bool]:
    """Prepare a local git repository from a local path or remote URL.

    Returns `(repo_dir, is_remote_configured)`.
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))

    if is_remote_url(repo_input):
        repos_root = os.path.join(base_dir, "repos")
        os.makedirs(repos_root, exist_ok=True)
        repo_dir = os.path.join(repos_root, repo_name_from_url(repo_input))

        if os.path.isdir(os.path.join(repo_dir, ".git")):
            existing_remote = get_remote_url(repo_dir)
            if existing_remote and normalize_remote_url(existing_remote) != normalize_remote_url(repo_input):
                raise ValueError(
                    f"Existing repo at '{repo_dir}' points to '{existing_remote}', not '{repo_input}'."
                )
            if not existing_remote:
                run_git(["remote", "add", "origin", repo_input], cwd=repo_dir)
            branch = get_current_branch(repo_dir)
            refs = run_git(["ls-remote", "--heads", "origin", branch], cwd=repo_dir, capture=True)
            if refs:
                run_git(["pull", "--ff-only", "origin", branch], cwd=repo_dir)
        else:
            refs = run_git(["ls-remote", repo_input], capture=True)
            if refs:
                run_git(["clone", repo_input, repo_dir])
            else:
                os.makedirs(repo_dir, exist_ok=True)
                run_git(["init", "-b", "main"], cwd=repo_dir)
                run_git(["remote", "add", "origin", repo_input], cwd=repo_dir)

        ensure_git_identity(repo_dir, interactive=interactive, user_name=user_name, user_email=user_email)
        return repo_dir, True

    expanded = os.path.expanduser(repo_input)
    if os.path.isabs(expanded):
        repo_dir = os.path.abspath(expanded)
    else:
        cwd_candidate = os.path.abspath(expanded)
        base_candidate = os.path.abspath(os.path.join(base_dir, expanded))
        repo_dir = cwd_candidate if os.path.exists(cwd_candidate) else base_candidate

    if not os.path.isdir(os.path.join(repo_dir, ".git")):
        os.makedirs(repo_dir, exist_ok=True)
        run_git(["init", "-b", "main"], cwd=repo_dir)

    ensure_git_identity(repo_dir, interactive=interactive, user_name=user_name, user_email=user_email)
    has_remote = bool(get_remote_url(repo_dir))
    return repo_dir, has_remote


def get_repo_stats(repo_dir: str) -> dict[str, object]:
    """Return commit counts by year, branch, and remote URL for an existing git repo."""
    if not os.path.isdir(os.path.join(repo_dir, ".git")):
        raise ValueError(f"Not a Git repository: '{repo_dir}'")

    branch = get_current_branch(repo_dir)
    remote = get_remote_url(repo_dir)
    try:
        log_output = run_git(["log", "--format=%aI"], cwd=repo_dir, capture=True)
    except subprocess.CalledProcessError:
        log_output = ""

    dates = [line[:10] for line in log_output.splitlines() if line]
    years = dict(sorted(Counter(d[:4] for d in dates).items()))
    return {
        "repo_dir": repo_dir,
        "branch": branch,
        "remote": remote,
        "total_commits": len(dates),
        "by_year": years,
    }


CLASSIC_FONT: dict[str, tuple[str, ...]] = {
    "A": (".#.", "#.#", "###", "#.#", "#.#"),
    "B": ("##.", "#.#", "##.", "#.#", "##."),
    "C": (".##", "#..", "#..", "#..", ".##"),
    "D": ("##.", "#.#", "#.#", "#.#", "##."),
    "E": ("###", "#..", "##.", "#..", "###"),
    "F": ("###", "#..", "##.", "#..", "#.."),
    "G": (".##", "#..", "#.#", "#.#", ".##"),
    "H": ("#.#", "#.#", "###", "#.#", "#.#"),
    "I": ("###", ".#.", ".#.", ".#.", "###"),
    "J": ("..#", "..#", "..#", "#.#", ".#."),
    "K": ("#.#", "#.#", "##.", "#.#", "#.#"),
    "L": ("#..", "#..", "#..", "#..", "###"),
    "M": ("#...#", "##.##", "#.#.#", "#...#", "#...#"),
    "N": ("#..#", "##.#", "#.##", "#..#", "#..#"),
    "O": (".#.", "#.#", "#.#", "#.#", ".#."),
    "P": ("##.", "#.#", "##.", "#..", "#.."),
    "Q": (".#..", "#.#.", "#.#.", "#.##", ".###"),
    "R": ("##.", "#.#", "##.", "#.#", "#.#"),
    "S": (".##", "#..", ".#.", "..#", "##."),
    "T": ("###", ".#.", ".#.", ".#.", ".#."),
    "U": ("#.#", "#.#", "#.#", "#.#", "###"),
    "V": ("#.#", "#.#", "#.#", "#.#", ".#."),
    "W": ("#...#", "#...#", "#.#.#", "##.##", "#...#"),
    "X": ("#.#", "#.#", ".#.", "#.#", "#.#"),
    "Y": ("#.#", "#.#", ".#.", ".#.", ".#."),
    "Z": ("###", "..#", ".#.", "#..", "###"),
    "0": ("###", "#.#", "#.#", "#.#", "###"),
    "1": (".#.", "##.", ".#.", ".#.", "###"),
    "2": ("##.", "..#", ".#.", "#..", "###"),
    "3": ("##.", "..#", ".#.", "..#", "##."),
    "4": ("#.#", "#.#", "###", "..#", "..#"),
    "5": ("###", "#..", "##.", "..#", "##."),
    "6": (".##", "#..", "###", "#.#", "###"),
    "7": ("###", "..#", ".#.", ".#.", ".#."),
    "8": ("###", "#.#", "###", "#.#", "###"),
    "9": ("###", "#.#", "###", "..#", "##."),
    " ": (".", ".", ".", ".", "."),
    "!": ("#", "#", "#", ".", "#"),
    "?": ("##.", "..#", ".#.", "...", ".#."),
    "-": ("...", "...", "###", "...", "..."),
    "_": ("...", "...", "...", "...", "###"),
    "+": ("...", ".#.", "###", ".#.", "..."),
    ".": (".", ".", ".", ".", "#"),
    ":": (".", "#", ".", "#", "."),
    "/": ("..#", "..#", ".#.", "#..", "#.."),
    "<": ("..#", ".#.", "#..", ".#.", "..#"),
    ">": ("#..", ".#.", "..#", ".#.", "#.."),
}

BOLD_FONT: dict[str, tuple[str, ...]] = {
    "A": (".##.", "#..#", "#..#", "####", "#..#", "#..#", "#..#"),
    "B": ("###.", "#..#", "#..#", "###.", "#..#", "#..#", "###."),
    "C": (".###", "#...", "#...", "#...", "#...", "#...", ".###"),
    "D": ("###.", "#..#", "#..#", "#..#", "#..#", "#..#", "###."),
    "E": ("####", "#...", "#...", "###.", "#...", "#...", "####"),
    "F": ("####", "#...", "#...", "###.", "#...", "#...", "#..."),
    "G": (".###", "#...", "#...", "#.##", "#..#", "#..#", ".###"),
    "H": ("#..#", "#..#", "#..#", "####", "#..#", "#..#", "#..#"),
    "I": ("###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"),
    "J": ("..##", "...#", "...#", "...#", "#..#", "#..#", ".##."),
    "K": ("#..#", "#.#.", "##..", "#...", "##..", "#.#.", "#..#"),
    "L": ("#...", "#...", "#...", "#...", "#...", "#...", "####"),
    "M": ("#...#", "##.##", "#.#.#", "#...#", "#...#", "#...#", "#...#"),
    "N": ("#..#", "##.#", "##.#", "#.##", "#.##", "#..#", "#..#"),
    "O": (".##.", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."),
    "P": ("###.", "#..#", "#..#", "###.", "#...", "#...", "#..."),
    "Q": (".##..", "#..#.", "#..#.", "#..#.", "#.##.", "#..#.", ".##.#"),
    "R": ("###.", "#..#", "#..#", "###.", "#.#.", "#..#", "#..#"),
    "S": (".###", "#...", "#...", ".##.", "...#", "...#", "###."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#..#", "#..#", "#..#", "#..#", "#..#", "#..#", ".##."),
    "V": ("#...#", "#...#", "#...#", "#...#", ".#.#.", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("####", "...#", "..#.", ".#..", "#...", "#...", "####"),
    "0": (".##.", "#..#", "#.##", "##.#", "#..#", "#..#", ".##."),
    "1": (".#.", "##.", ".#.", ".#.", ".#.", ".#.", "###"),
    "2": (".##.", "#..#", "...#", "..#.", ".#..", "#...", "####"),
    "3": ("###.", "...#", "...#", ".##.", "...#", "...#", "###."),
    "4": ("#..#", "#..#", "#..#", "####", "...#", "...#", "...#"),
    "5": ("####", "#...", "###.", "...#", "...#", "#..#", ".##."),
    "6": (".##.", "#...", "###.", "#..#", "#..#", "#..#", ".##."),
    "7": ("####", "...#", "..#.", ".#..", ".#..", ".#..", ".#.."),
    "8": (".##.", "#..#", "#..#", ".##.", "#..#", "#..#", ".##."),
    "9": (".##.", "#..#", "#..#", ".###", "...#", "...#", ".##."),
    " ": (".", ".", ".", ".", ".", ".", "."),
    "!": ("#", "#", "#", "#", "#", ".", "#"),
    "?": (".##.", "#..#", "...#", "..#.", "..#.", "....", "..#."),
    "-": ("...", "...", "...", "###", "...", "...", "..."),
    "_": ("...", "...", "...", "...", "...", "...", "###"),
    "+": ("...", ".#.", ".#.", "###", ".#.", ".#.", "..."),
    ".": (".", ".", ".", ".", ".", ".", "#"),
    ":": (".", ".", "#", ".", "#", ".", "."),
    "/": ("...#", "...#", "..#.", ".#..", "#...", "#...", "...."),
    "<": ("..#", ".#.", "#..", ".#.", "..#", "...", "..."),
    ">": ("#..", ".#.", "..#", ".#.", "#..", "...", "..."),
}

PIXEL_FONTS: dict[str, dict[str, tuple[str, ...]]] = {
    "classic": CLASSIC_FONT,
    "tall": BOLD_FONT,
}
PIXEL_FONT = CLASSIC_FONT


def get_full_weeks_in_year(year: int) -> list[datetime]:
    """Return all Sunday start dates whose full Sun..Sat week falls inside `year`."""
    jan1 = datetime(year, 1, 1)
    dec31 = datetime(year, 12, 31)
    days_until_sunday = (6 - jan1.weekday()) % 7
    week_start = jan1 + timedelta(days=days_until_sunday)
    full_weeks: list[datetime] = []
    while week_start + timedelta(days=6) <= dec31:
        full_weeks.append(week_start)
        week_start += timedelta(days=7)
    return full_weeks


def text_to_bitmap(text: str, font: str = "classic") -> list[str]:
    """Convert `text` into a 7-row Sun..Sat bitmap grid of `#` (lit) and `.` (blank)."""
    glyphs = PIXEL_FONTS.get(font)
    if glyphs is None:
        raise ValueError(f"Unknown font '{font}'. Choose 'classic' or 'tall'.")

    normalized = text.upper()
    if not normalized.strip():
        raise ValueError("Enter text to render on the contribution graph (e.g. VIRENDRA).")

    unsupported = sorted({ch for ch in normalized if ch not in glyphs})
    if unsupported:
        raise ValueError(
            f"Unsupported character(s): {' '.join(unsupported)}. "
            "Supported: A-Z, 0-9, space, ! ? - _ + . : / < >"
        )

    glyph_height = len(next(iter(glyphs.values())))
    top_pad = (7 - glyph_height) // 2
    inner_rows = ["" for _ in range(glyph_height)]
    for idx, ch in enumerate(normalized):
        glyph = glyphs[ch]
        for r in range(glyph_height):
            if idx > 0:
                inner_rows[r] += "."
            inner_rows[r] += glyph[r]

    width = len(inner_rows[0])
    blank_row = "." * width
    rows = [blank_row for _ in range(top_pad)] + inner_rows
    while len(rows) < 7:
        rows.append(blank_row)
    return rows


def describe_text_layout(
    year: int,
    text: str,
    commits_per_pixel: int = 4,
    align: str = "left",
    font: str = "classic",
) -> dict[str, Any]:
    """Return layout geometry and commit counts for rendering `text` in `year`."""
    full_weeks = get_full_weeks_in_year(year)
    bitmap = text_to_bitmap(text, font=font)
    cols_used = len(bitmap[0])
    cols_avail = len(full_weeks)
    remaining_cols = max(0, cols_avail - cols_used)
    avg_char_cols = 4 if font == "classic" else 5
    more_letters = remaining_cols // avg_char_cols
    lit_days = sum(row.count("#") for row in bitmap)
    return {
        "year": year,
        "text": text.upper(),
        "font": font,
        "columns_used": cols_used,
        "columns_available": cols_avail,
        "remaining_columns": remaining_cols,
        "approx_more_letters": more_letters,
        "fits": cols_used <= cols_avail,
        "lit_days": lit_days,
        "commits_per_pixel": commits_per_pixel,
        "total_commits": lit_days * commits_per_pixel,
        "align": align,
    }


def pick_text_timestamps(
    year: int,
    text: str,
    commits_per_pixel: int = 4,
    align: str = "left",
    font: str = "classic",
    seed: int | None = None,
) -> list[datetime]:
    """Generate sorted timestamps that spell `text` across `year`'s contribution grid."""
    if commits_per_pixel < 1:
        raise ValueError("Pixel intensity must be at least 1 commit per pixel.")
    if align not in ("left", "center", "right"):
        raise ValueError("Alignment must be 'left', 'center', or 'right'.")

    full_weeks = get_full_weeks_in_year(year)
    bitmap = text_to_bitmap(text, font=font)
    width = len(bitmap[0])
    avail = len(full_weeks)
    if width > avail:
        raise ValueError(
            f"Text '{text.upper()}' needs {width} weeks, but {year} only has {avail} full weeks. Try shorter text."
        )

    if align == "left":
        start_col = 0
    elif align == "right":
        start_col = avail - width
    else:
        start_col = (avail - width) // 2

    rng = random.Random(seed)
    timestamps: list[datetime] = []
    for col in range(width):
        week_start = full_weeks[start_col + col]
        for row in range(7):
            if bitmap[row][col] != "#":
                continue
            day = week_start + timedelta(days=row)
            for _ in range(commits_per_pixel):
                hour = rng.randint(9, 22)
                minute = rng.randint(0, 59)
                second = rng.randint(0, 59)
                timestamps.append(day.replace(hour=hour, minute=minute, second=second))

    timestamps.sort()
    return timestamps


def pick_custom_timestamps(year: int, day_counts: dict[str, int], seed: int | None = None) -> list[datetime]:
    """Convert an explicit `{YYYY-MM-DD: count}` map into sorted commit timestamps inside `year`."""
    rng = random.Random(seed)
    timestamps: list[datetime] = []
    for date_str, count in sorted(day_counts.items()):
        if count <= 0:
            continue
        day = datetime.strptime(date_str, "%Y-%m-%d")
        if day.year != year:
            raise ValueError(f"Date '{date_str}' does not belong to target year {year}.")
        for _ in range(count):
            hour = rng.randint(9, 22)
            minute = rng.randint(0, 59)
            second = rng.randint(0, 59)
            timestamps.append(day.replace(hour=hour, minute=minute, second=second))
    if not timestamps:
        raise ValueError("Graph is empty. Draw at least one pixel or type a word first.")
    timestamps.sort()
    return timestamps


def pick_commit_timestamps(year: int, total_commits: int, seed: int | None = None) -> list[datetime]:
    """Generate `total_commits` realistic, sorted timestamps within calendar `year`."""
    rng = random.Random(seed)
    start_date = datetime(year, 1, 1)
    end_date = datetime(year, 12, 31)

    all_days: list[datetime] = []
    weights: list[float] = []
    current = start_date
    while current <= end_date:
        all_days.append(current)
        # Higher likelihood on weekdays (Mon-Fri) than weekends (Sat-Sun)
        weights.append(0.6 if current.weekday() < 5 else 0.2)
        current += timedelta(days=1)

    # Keep 1..5 commits per active day for realistic graph shades, scaling up if total exceeds 5/day
    max_per_day = max(5, (total_commits + len(all_days) - 1) // len(all_days) + 2)
    available_indices = list(range(len(all_days)))
    day_counts: dict[datetime, int] = {}
    remaining = total_commits

    while remaining > 0:
        avail_weights = [weights[i] for i in available_indices]
        chosen_idx = rng.choices(available_indices, weights=avail_weights, k=1)[0]
        day = all_days[chosen_idx]
        capacity = max_per_day - day_counts.get(day, 0)
        batch = min(rng.randint(1, min(4, capacity)), remaining)
        day_counts[day] = day_counts.get(day, 0) + batch
        remaining -= batch
        if day_counts[day] >= max_per_day:
            available_indices.remove(chosen_idx)

    timestamps: list[datetime] = []
    for day, count in day_counts.items():
        for _ in range(count):
            # Hours 09..22 keep every timestamp on the same date in both +05:30 and UTC
            hour = rng.randint(9, 22)
            minute = rng.randint(0, 59)
            second = rng.randint(0, 59)
            timestamps.append(day.replace(hour=hour, minute=minute, second=second))

    timestamps.sort()
    return timestamps


def generate_commits(
    repo_dir: str,
    year: int,
    total_commits: int,
    seed: int | None = None,
    timestamps: list[datetime] | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> list[datetime]:
    """Create `total_commits` backdated empty commits in `repo_dir` for `year`."""
    resolved_timestamps = (
        timestamps if timestamps is not None else pick_commit_timestamps(year=year, total_commits=total_commits, seed=seed)
    )
    actual_total = len(resolved_timestamps)
    local_tz = datetime.now().astimezone().tzinfo
    base_env = os.environ.copy()

    for idx, ts in enumerate(resolved_timestamps, start=1):
        date_str = ts.replace(tzinfo=local_tz).isoformat(timespec="seconds")
        env = base_env.copy()
        env["GIT_AUTHOR_DATE"] = date_str
        env["GIT_COMMITTER_DATE"] = date_str
        run_git(
            ["commit", "--allow-empty", "-m", f"Update {date_str}", "--quiet"],
            cwd=repo_dir,
            env=env,
        )
        if progress_callback is not None:
            progress_callback(idx, actual_total, date_str)
        elif idx % 50 == 0 or idx == actual_total:
            print(f"Created {idx}/{actual_total} commits...")

    if progress_callback is None:
        print(f"Done generating {actual_total} commits for {year} in '{repo_dir}'!")
    return resolved_timestamps


def push_repo(repo_dir: str) -> None:
    """Push the active branch in `repo_dir` to `origin`."""
    branch = get_current_branch(repo_dir)
    run_git(["push", "-u", "origin", branch], cwd=repo_dir)
    print(f"Pushed branch '{branch}' to {get_remote_url(repo_dir)}.")


def run_commit_generator(
    year: int | None = None,
    count: int | None = None,
    repo: str | None = None,
    push: bool | None = None,
    user_name: str | None = None,
    user_email: str | None = None,
    mode: str = "random",
    text: str | None = None,
    intensity: int = 4,
    align: str = "left",
    font: str = "classic",
) -> None:
    """Ask for year, commit count (or pixel text), and repo, then create and optionally push commits."""
    if year is None:
        year = prompt_int("Enter target year (e.g. 2024)", min_value=1970, max_value=2100)

    timestamps: list[datetime] | None = None
    if mode == "text":
        if text is None:
            text = prompt_non_empty("Enter text to display on graph (e.g. HELLO)")
        timestamps = pick_text_timestamps(
            year=year,
            text=text,
            commits_per_pixel=intensity,
            align=align,
            font=font,
        )
        count = len(timestamps)
        print(f"Rendering '{text.upper()}' ({font}) in {year}: {count} commits across {count // intensity} days.")
    else:
        if count is None:
            count = prompt_int("Enter number of commits", min_value=1)

    if repo is None:
        repo = prompt_non_empty("Enter repo URL or local path")

    detected = detect_user_info(repo_input=repo, target_year=year)
    for warning in detected.get("warnings", []):
        print(f"Note: {warning}")

    if not user_name and not user_email:
        rec = detected.get("recommended")
        identity = detected["git_config"]
        if (detected.get("identity_mismatch") or not identity.get("user.email")) and rec and rec.get("email"):
            if prompt_yes_no(f"Use detected identity {rec['name']} <{rec['email']}>?", default=True):
                user_name = rec["name"]
                user_email = rec["email"]
        elif identity.get("user.name") and identity.get("user.email"):
            print(f"Using Git identity: {identity['user.name']} <{identity['user.email']}>")

    repo_dir, has_remote = prepare_repo(repo, interactive=True, user_name=user_name, user_email=user_email)
    generate_commits(repo_dir=repo_dir, year=year, total_commits=count or 0, timestamps=timestamps)

    if has_remote:
        should_push = push if push is not None else prompt_yes_no("Push commits to remote 'origin' now?", default=True)
        if should_push:
            push_repo(repo_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Interactive backdated Git commit generator.")
    parser.add_argument("--year", type=int, help="Target calendar year")
    parser.add_argument("--count", type=int, help="Number of commits to generate (random mode)")
    parser.add_argument("--repo", type=str, help="Repository URL or local directory path")
    parser.add_argument("--mode", choices=("random", "text"), default="random", help="Commit pattern mode")
    parser.add_argument("--text", type=str, help="Text to render when --mode text is used (e.g. HELLO)")
    parser.add_argument("--intensity", type=int, default=4, help="Commits per lit pixel in text mode (default: 4)")
    parser.add_argument("--align", choices=("left", "center", "right"), default="left", help="Text alignment")
    parser.add_argument("--font", choices=("classic", "tall"), default="classic", help="Pixel font style")
    parser.add_argument("--name", type=str, help="Git user.name override")
    parser.add_argument("--email", type=str, help="Git user.email override (verified GitHub email)")
    parser.add_argument(
        "--push",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Push commits to origin after generating",
    )
    parser.add_argument("--ui", action="store_true", help="Launch the local web UI")
    parser.add_argument("--port", type=int, default=5000, help="Port for the web UI (default: 5000)")
    args = parser.parse_args()

    if args.ui:
        from app import launch_ui

        launch_ui(port=args.port)
    else:
        run_commit_generator(
            year=args.year,
            count=args.count,
            repo=args.repo,
            push=args.push,
            user_name=args.name,
            user_email=args.email,
            mode=args.mode,
            text=args.text,
            intensity=args.intensity,
            align=args.align,
            font=args.font,
        )
