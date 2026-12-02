from __future__ import annotations

import argparse
import json
import mimetypes
import os
import random
import subprocess
import threading
import uuid
import webbrowser
from collections import Counter
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from generate import (
    describe_text_layout,
    detect_user_info,
    generate_commits,
    get_global_identity,
    get_repo_stats,
    is_remote_url,
    pick_commit_timestamps,
    pick_custom_timestamps,
    pick_text_timestamps,
    prepare_repo,
    push_repo,
    repo_name_from_url,
    run_git,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
STATIC_DIR = os.path.join(BASE_DIR, "static")

JOBS_LOCK = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}
IDEMPOTENCY_INDEX: dict[str, str] = {}


def _friendly_git_error(raw_err: str) -> str:
    """Turn common raw git stderr messages into clear, actionable guidance."""
    lower = raw_err.lower()
    if "authentication failed" in lower or "permission denied" in lower or "403" in lower:
        return "Git authentication failed. Make sure your GitHub credentials (Git Credential Manager / PAT / SSH key) are signed in."
    if "repository not found" in lower or "not found" in lower:
        return "Repository not found. Double-check the URL and verify you have access to it."
    if "could not resolve host" in lower:
        return "Network error: unable to reach GitHub. Check your internet connection or repository URL."
    if "non-fast-forward" in lower or "fetch first" in lower or "[rejected]" in lower:
        return "Push rejected because the remote branch has newer commits. Inspect or pull the repo first."
    return raw_err or "Git command failed."


def _discover_local_repos() -> list[dict[str, Any]]:
    """Find git repositories inside the workspace root and `repos/` subfolder."""
    candidates: list[str] = []
    for entry in sorted(os.listdir(BASE_DIR)):
        full = os.path.join(BASE_DIR, entry)
        if os.path.isdir(os.path.join(full, ".git")):
            candidates.append(full)

    repos_dir = os.path.join(BASE_DIR, "repos")
    if os.path.isdir(repos_dir):
        for entry in sorted(os.listdir(repos_dir)):
            full = os.path.join(repos_dir, entry)
            if os.path.isdir(os.path.join(full, ".git")):
                candidates.append(full)

    found: list[dict[str, Any]] = []
    for path in candidates:
        try:
            stats = get_repo_stats(path)
            stats["label"] = os.path.relpath(path, BASE_DIR)
            found.append(stats)
        except Exception:
            continue
    return found


def _compute_longest_streak(active_dates: set[str], year: int) -> int:
    """Compute longest consecutive active-day streak within `year`."""
    current = datetime(year, 1, 1)
    end = datetime(year, 12, 31)
    best = 0
    streak = 0
    while current <= end:
        if current.strftime("%Y-%m-%d") in active_dates:
            streak += 1
            if streak > best:
                best = streak
        else:
            streak = 0
        current += timedelta(days=1)
    return best


def _build_preview_payload(
    year: int,
    count: int,
    seed: int,
    mode: str = "random",
    text: str = "",
    intensity: int = 4,
    align: str = "left",
    font: str = "classic",
) -> dict[str, Any]:
    """Generate timestamp distribution and telemetry metrics for random or pixel-text mode."""
    text_layout: dict[str, Any] | None = None
    if mode == "text":
        text_layout = describe_text_layout(
            year=year,
            text=text,
            commits_per_pixel=intensity,
            align=align,
            font=font,
        )
        timestamps = pick_text_timestamps(
            year=year,
            text=text,
            commits_per_pixel=intensity,
            align=align,
            font=font,
            seed=seed,
        )
    else:
        timestamps = pick_commit_timestamps(year=year, total_commits=count, seed=seed)

    day_counter = Counter(ts.strftime("%Y-%m-%d") for ts in timestamps)
    weekday_commits = sum(1 for ts in timestamps if ts.weekday() < 5)
    weekend_commits = len(timestamps) - weekday_commits
    sorted_days = sorted(day_counter.keys())

    return {
        "mode": mode,
        "year": year,
        "count": len(timestamps),
        "seed": seed,
        "text_layout": text_layout,
        "day_counts": dict(day_counter),
        "stats": {
            "total_commits": len(timestamps),
            "active_days": len(day_counter),
            "weekday_commits": weekday_commits,
            "weekend_commits": weekend_commits,
            "max_per_day": max(day_counter.values()) if day_counter else 0,
            "longest_streak": _compute_longest_streak(set(day_counter.keys()), year),
            "first_date": sorted_days[0] if sorted_days else None,
            "last_date": sorted_days[-1] if sorted_days else None,
        },
    }


def _parse_int_param(value: Any, name: str, min_val: int, max_val: int) -> int:
    """Parse and validate bounded integer parameters from JSON requests."""
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"'{name}' must be a whole number.")
    if parsed < min_val or parsed > max_val:
        raise ValueError(f"'{name}' must be between {min_val} and {max_val}.")
    return parsed


def _resolve_existing_repo_path(repo_input: str) -> str:
    """Resolve a user-provided local path or cloned URL path without mutating disk."""
    if is_remote_url(repo_input):
        return os.path.join(BASE_DIR, "repos", repo_name_from_url(repo_input))
    expanded = os.path.expanduser(repo_input)
    if os.path.isabs(expanded):
        return os.path.abspath(expanded)
    cwd_candidate = os.path.abspath(expanded)
    base_candidate = os.path.abspath(os.path.join(BASE_DIR, expanded))
    return cwd_candidate if os.path.exists(cwd_candidate) else base_candidate


def _append_job_log(job_id: str, message: str) -> None:
    """Append a timestamped log line to a tracked job."""
    stamp = datetime.now().strftime("%H:%M:%S")
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is not None:
            job["logs"].append(f"[{stamp}] {message}")


def _run_job(
    job_id: str,
    year: int,
    timestamps: list[datetime],
    repo_input: str,
    seed: int,
    push: bool,
    user_name: str,
    user_email: str,
    mode: str,
    text: str,
) -> None:
    """Background worker executing repository setup, commit generation, and optional push."""
    total_count = len(timestamps)
    try:
        _append_job_log(job_id, f"Preparing repository '{repo_input}'...")
        repo_dir, has_remote = prepare_repo(
            repo_input,
            interactive=False,
            user_name=user_name or None,
            user_email=user_email or None,
        )
        _append_job_log(job_id, f"Repository ready at {repo_dir}")

        if mode == "text":
            _append_job_log(job_id, f"Generating {total_count} pixel-text commits for '{text.upper()}' in {year}...")
        elif mode == "custom":
            _append_job_log(job_id, f"Generating {total_count} custom-drawn commits in {year}...")
        else:
            _append_job_log(job_id, f"Generating {total_count} commits for {year} (seed={seed})...")

        def on_progress(done: int, total: int, last_date: str) -> None:
            with JOBS_LOCK:
                job = JOBS.get(job_id)
                if job is not None:
                    job["progress"] = done
                    job["total"] = total
            if done % 25 == 0 or done == total:
                _append_job_log(job_id, f"Created {done}/{total} commits (latest: {last_date})")

        generate_commits(
            repo_dir=repo_dir,
            year=year,
            total_commits=total_count,
            timestamps=timestamps,
            progress_callback=on_progress,
        )

        pushed = False
        if has_remote and push:
            _append_job_log(job_id, "Pushing commits to remote 'origin'...")
            push_repo(repo_dir)
            pushed = True
            _append_job_log(job_id, "Push completed successfully.")
        elif has_remote and not push:
            _append_job_log(job_id, "Skipped push (push option unchecked).")

        stats = get_repo_stats(repo_dir)
        with JOBS_LOCK:
            job = JOBS[job_id]
            job["status"] = "completed"
            job["result"] = {
                **stats,
                "pushed": pushed,
                "generated_count": total_count,
                "target_year": year,
                "mode": mode,
                "text": text.upper() if mode == "text" else "",
            }
        _append_job_log(job_id, "Workflow finished.")
    except subprocess.CalledProcessError as exc:
        err_detail = (exc.stderr or exc.stdout or str(exc)).strip() if hasattr(exc, "stderr") else str(exc)
        friendly = _friendly_git_error(err_detail)
        _append_job_log(job_id, f"ERROR: {err_detail or friendly}")
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["error"] = friendly
    except Exception as exc:
        _append_job_log(job_id, f"ERROR: {exc}")
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "failed"
            JOBS[job_id]["error"] = str(exc)


def handle_api_defaults() -> tuple[int, dict[str, Any]]:
    user_info = detect_user_info()
    return HTTPStatus.OK, {
        "identity": user_info["git_config"],
        "user_info": user_info,
        "local_repos": _discover_local_repos(),
        "current_year": datetime.now().year,
    }


def handle_api_detect_user(data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    repo_input = str(data.get("repo", "")).strip() or None
    raw_year = data.get("year")
    target_year: int | None = None
    if raw_year not in (None, ""):
        try:
            target_year = _parse_int_param(raw_year, "year", 1970, 2100)
        except ValueError as exc:
            return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
    return HTTPStatus.OK, detect_user_info(repo_input=repo_input, target_year=target_year)


def handle_api_preview(data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    try:
        mode = str(data.get("mode", "random")).strip().lower()
        if mode not in ("random", "text"):
            raise ValueError("'mode' must be 'random' or 'text'.")
        year = _parse_int_param(data.get("year", 2025), "year", 1970, 2100)
        raw_seed = data.get("seed")
        seed = int(raw_seed) if raw_seed not in (None, "") else random.randint(100000, 999999)

        if mode == "text":
            text = str(data.get("text", ""))
            intensity = _parse_int_param(data.get("intensity", 4), "intensity", 1, 20)
            align = str(data.get("align", "left")).strip().lower()
            font = str(data.get("font", "classic")).strip().lower()
            return HTTPStatus.OK, _build_preview_payload(
                year=year,
                count=0,
                seed=seed,
                mode="text",
                text=text,
                intensity=intensity,
                align=align,
                font=font,
            )

        count = _parse_int_param(data.get("count", 200), "count", 1, 10000)
        return HTTPStatus.OK, _build_preview_payload(year=year, count=count, seed=seed, mode="random")
    except ValueError as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}


def handle_api_inspect(data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    repo_input = str(data.get("repo", "")).strip()
    if not repo_input:
        return HTTPStatus.BAD_REQUEST, {"error": "Please enter a repository URL or local path to inspect."}

    candidate = _resolve_existing_repo_path(repo_input)
    if os.path.isdir(os.path.join(candidate, ".git")):
        try:
            return HTTPStatus.OK, {"exists_locally": True, **get_repo_stats(candidate)}
        except Exception as exc:
            return HTTPStatus.BAD_REQUEST, {"error": str(exc)}

    if is_remote_url(repo_input):
        try:
            refs = run_git(["ls-remote", repo_input], capture=True)
            return HTTPStatus.OK, {
                "exists_locally": False,
                "is_remote": True,
                "reachable": True,
                "remote": repo_input,
                "empty_remote": not bool(refs),
                "refs_count": len(refs.splitlines()) if refs else 0,
            }
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or str(exc)).strip()
            return HTTPStatus.BAD_REQUEST, {"error": _friendly_git_error(detail)}

    return HTTPStatus.OK, {
        "exists_locally": False,
        "is_remote": False,
        "repo_dir": candidate,
        "will_initialize": True,
    }


def handle_api_run(data: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    try:
        mode = str(data.get("mode", "random")).strip().lower()
        if mode not in ("random", "text", "custom"):
            raise ValueError("'mode' must be 'random', 'text', or 'custom'.")
        year = _parse_int_param(data.get("year"), "year", 1970, 2100)
        raw_seed = data.get("seed")
        seed = int(raw_seed) if raw_seed not in (None, "") else random.randint(100000, 999999)

        text = ""
        if mode == "text":
            text = str(data.get("text", ""))
            intensity = _parse_int_param(data.get("intensity", 4), "intensity", 1, 20)
            align = str(data.get("align", "left")).strip().lower()
            font = str(data.get("font", "classic")).strip().lower()
            timestamps = pick_text_timestamps(
                year=year,
                text=text,
                commits_per_pixel=intensity,
                align=align,
                font=font,
                seed=seed,
            )
        elif mode == "custom":
            raw_counts = data.get("day_counts")
            if not isinstance(raw_counts, dict):
                raise ValueError("'day_counts' object is required for custom draw mode.")
            parsed_counts: dict[str, int] = {}
            for k, v in raw_counts.items():
                val = int(v)
                if val < 0 or val > 200:
                    raise ValueError("Commits per day must be between 0 and 200.")
                if val > 0:
                    parsed_counts[str(k)] = val
            timestamps = pick_custom_timestamps(year=year, day_counts=parsed_counts, seed=seed)
            if len(timestamps) > 10000:
                raise ValueError("Total custom commits cannot exceed 10,000.")
        else:
            count = _parse_int_param(data.get("count"), "count", 1, 10000)
            timestamps = pick_commit_timestamps(year=year, total_commits=count, seed=seed)
    except ValueError as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}

    repo_input = str(data.get("repo", "")).strip()
    if not repo_input:
        return HTTPStatus.BAD_REQUEST, {"error": "Repository URL or local path is required."}

    push = bool(data.get("push", True))
    user_name = str(data.get("user_name", "")).strip()
    user_email = str(data.get("user_email", "")).strip()
    idem_key = str(data.get("idempotency_key", "")).strip()

    with JOBS_LOCK:
        if idem_key and idem_key in IDEMPOTENCY_INDEX:
            existing_id = IDEMPOTENCY_INDEX[idem_key]
            if existing_id in JOBS:
                return HTTPStatus.ACCEPTED, {"job_id": existing_id, "deduplicated": True}

        for existing in JOBS.values():
            if existing["status"] == "running":
                return HTTPStatus.CONFLICT, {
                    "error": "A commit job is already running. Please wait for it to finish."
                }

        job_id = uuid.uuid4().hex[:12]
        if idem_key:
            IDEMPOTENCY_INDEX[idem_key] = job_id
        JOBS[job_id] = {
            "id": job_id,
            "status": "running",
            "progress": 0,
            "total": len(timestamps),
            "logs": [],
            "result": None,
            "error": None,
        }

    worker = threading.Thread(
        target=_run_job,
        args=(job_id, year, timestamps, repo_input, seed, push, user_name, user_email, mode, text),
        daemon=True,
    )
    worker.start()

    return HTTPStatus.ACCEPTED, {"job_id": job_id}


def handle_api_job_status(job_id: str) -> tuple[int, dict[str, Any]]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return HTTPStatus.NOT_FOUND, {"error": "Job not found."}
        return HTTPStatus.OK, dict(job, logs=list(job["logs"]))


class CommitForgeHandler(BaseHTTPRequestHandler):
    """Zero-dependency HTTP request handler for the Commit Forge web UI."""

    server_version = "CommitForge/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_bytes(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", encoded)

    def _read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    def _serve_file(self, file_path: str, content_type: str | None = None) -> None:
        if not os.path.isfile(file_path):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found."})
            return
        guessed, _ = mimetypes.guess_type(file_path)
        ctype = content_type or guessed or "application/octet-stream"
        if (ctype.startswith("text/") or ctype == "application/javascript") and "charset=" not in ctype:
            ctype = f"{ctype}; charset=utf-8"
        with open(file_path, "rb") as f:
            self._send_bytes(HTTPStatus.OK, ctype, f.read())

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/":
            self._serve_file(os.path.join(TEMPLATES_DIR, "index.html"), "text/html; charset=utf-8")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/"):].lstrip("/")
            static_root = os.path.realpath(STATIC_DIR)
            target = os.path.realpath(os.path.join(static_root, rel))
            if not target.startswith(static_root + os.sep):
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden."})
                return
            self._serve_file(target)
            return
        if path == "/api/defaults":
            status, payload = handle_api_defaults()
            self._send_json(status, payload)
            return
        if path.startswith("/api/jobs/"):
            job_id = path[len("/api/jobs/"):].strip("/")
            status, payload = handle_api_job_status(job_id)
            self._send_json(status, payload)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        data = self._read_json_body()
        if path == "/api/detect-user":
            status, payload = handle_api_detect_user(data)
            self._send_json(status, payload)
            return
        if path == "/api/preview":
            status, payload = handle_api_preview(data)
            self._send_json(status, payload)
            return
        if path == "/api/inspect":
            status, payload = handle_api_inspect(data)
            self._send_json(status, payload)
            return
        if path == "/api/run":
            status, payload = handle_api_run(data)
            self._send_json(status, payload)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})


class CommitForgeServer(ThreadingHTTPServer):
    """HTTP server that avoids silent port shadowing on Windows."""

    allow_reuse_address = os.name != "nt"


def launch_ui(host: str = "127.0.0.1", port: int = 5000, open_browser: bool = True) -> None:
    """Start the local stdlib HTTP server for the Commit Forge Web UI."""
    try:
        server = CommitForgeServer((host, port), CommitForgeHandler)
    except OSError as exc:
        print(f"Could not bind http://{host}:{port} ({exc}).")
        print(f"Another process may already be using port {port}. Stop it or pass --port {port + 1}.")
        raise SystemExit(1) from exc

    url = f"http://{host}:{port}"
    print(f"Commit Forge UI running at {url}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Launch the Commit Forge Web UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5000, help="Bind port (default: 5000)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()
    launch_ui(host=args.host, port=args.port, open_browser=not args.no_browser)
