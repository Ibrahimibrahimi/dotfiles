#!/usr/bin/env python3
"""
Agent Tool Server: a simple Flask "MCP-like" server for LLM coding agents.

Run:    pip install flask && python agent_server.py
Env:    HOST (default 0.0.0.0), PORT (default 5000), WORKDIR (default: current dir)

Every endpoint accepts JSON body (POST) or query params (GET) and returns:
    {"success": bool, "result": <any>, "output": <str>, "errors": [<str>, ...]}

GET / returns the manual (JSON; add ?format=text for plain text).
NO SECURITY: use only on a throwaway machine.
"""
import base64
import difflib
import fnmatch
import functools
import getpass
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import uuid

from flask import Flask, jsonify, request, Response

app = Flask(__name__)
app.json.ensure_ascii = False
app.json.sort_keys = False

MAX_OUTPUT = 200_000          # max chars returned in any output field
DEFAULT_TIMEOUT = 60          # seconds for shell / python commands
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache"}

if os.environ.get("WORKDIR"):
    os.chdir(os.path.expanduser(os.environ["WORKDIR"]))

MANUAL = []  # filled by @endpoint


# --------------------------------------------------------------------------- #
# Infrastructure
# --------------------------------------------------------------------------- #
class ApiError(Exception):
    def __init__(self, message, status=400, result=None, output=""):
        super().__init__(message)
        self.message, self.status, self.result, self.output = message, status, result, output


def trunc(s, limit=MAX_OUTPUT):
    if s is None:
        return ""
    if len(s) > limit:
        return s[:limit] + f"\n... [truncated, {len(s) - limit} more chars]"
    return s


def respond(success, result=None, output="", errors=None, status=200):
    body = {"success": success, "result": result, "output": trunc(output), "errors": errors or []}
    return jsonify(body), status


def params():
    data = request.args.to_dict()
    js = request.get_json(silent=True)
    if isinstance(js, dict):
        data.update(js)
    return data


def endpoint(path, summary, args, example=None, methods=("GET", "POST")):
    """Register a route and add it to the manual.
    args: {name: "type | required/optional | description"}"""
    def deco(fn):
        MANUAL.append({"path": path, "methods": list(methods), "summary": summary,
                       "params": args, "example": example or {}})

        @functools.wraps(fn)
        def wrapper():
            try:
                out = fn(params())
                if isinstance(out, tuple):
                    result, output = (out + ("",))[:2]
                else:
                    result, output = out, ""
                return respond(True, result, output)
            except ApiError as e:
                return respond(False, e.result, e.output, [e.message], e.status)
            except Exception as e:  # unexpected
                return respond(False, None, "", [f"{type(e).__name__}: {e}", traceback.format_exc()], 500)

        app.add_url_rule(path, endpoint=fn.__name__, view_func=wrapper, methods=list(methods))
        return wrapper
    return deco


# --- param helpers --- #
def need(p, name):
    if name not in p or p[name] is None or (isinstance(p[name], str) and p[name] == "" and name in ("path", "command")):
        raise ApiError(f"Missing required parameter: '{name}'")
    return p[name]


def as_int(p, name, default=None, required=False):
    if name not in p or p[name] in (None, ""):
        if required:
            raise ApiError(f"Missing required parameter: '{name}'")
        return default
    try:
        return int(p[name])
    except (TypeError, ValueError):
        raise ApiError(f"Parameter '{name}' must be an integer, got {p[name]!r}")


def as_bool(p, name, default=False):
    v = p.get(name, default)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "on")
    return bool(v)


def as_str(p, name, default=None, required=False):
    if name not in p or p[name] is None:
        if required:
            raise ApiError(f"Missing required parameter: '{name}'")
        return default
    if not isinstance(p[name], str):
        raise ApiError(f"Parameter '{name}' must be a string")
    return p[name]


def resolve(path):
    if not isinstance(path, str) or not path:
        raise ApiError("'path' must be a non-empty string")
    return os.path.abspath(os.path.expanduser(path))


def must_exist(path, kind=None):
    if not os.path.exists(path):
        raise ApiError(f"Path does not exist: {path}", 404)
    if kind == "file" and not os.path.isfile(path):
        raise ApiError(f"Not a file: {path}", 400)
    if kind == "dir" and not os.path.isdir(path):
        raise ApiError(f"Not a directory: {path}", 400)


# --- file IO --- #
def read_text(path, encoding="utf-8"):
    must_exist(path, "file")
    with open(path, "rb") as f:
        raw = f.read()
    if b"\x00" in raw[:8192]:
        raise ApiError(f"File looks binary: {path} (use /file/read_base64)")
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError as e:
        raise ApiError(f"Cannot decode {path} as {encoding}: {e}. Try another 'encoding'.")
    except LookupError:
        raise ApiError(f"Unknown encoding: {encoding}")


def write_text(path, text, encoding="utf-8", create_dirs=True):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        if create_dirs:
            os.makedirs(parent, exist_ok=True)
        else:
            raise ApiError(f"Parent directory does not exist: {parent}", 404)
    tmp = f"{path}.tmp.{uuid.uuid4().hex[:6]}"
    try:
        with open(tmp, "w", encoding=encoding, newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def make_diff(old, new, path, context=3, limit=20000):
    d = "".join(difflib.unified_diff(old.splitlines(keepends=True), new.splitlines(keepends=True),
                                     f"a/{path}", f"b/{path}", n=context))
    return trunc(d, limit)


def ensure_nl(s):
    return s if (s == "" or s.endswith("\n")) else s + "\n"


def numbered(lines, start):
    return "".join(f"{i}\t{l}" if l.endswith("\n") else f"{i}\t{l}\n" for i, l in enumerate(lines, start))


# --------------------------------------------------------------------------- #
# Process helpers
# --------------------------------------------------------------------------- #
def kill_tree(p):
    try:
        if os.name == "posix":
            os.killpg(p.pid, signal.SIGKILL)
        else:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


def build_env(extra):
    env = os.environ.copy()
    if extra:
        if not isinstance(extra, dict):
            raise ApiError("'env' must be an object of string -> string")
        env.update({str(k): str(v) for k, v in extra.items()})
    return env


def run_cmd(args, shell, cwd, timeout, env=None, stdin=None):
    p = subprocess.Popen(args, shell=shell, cwd=cwd, env=env,
                         stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace",
                         start_new_session=(os.name == "posix"))
    timed_out = False
    t0 = time.time()
    try:
        out, err = p.communicate(stdin, timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(p)
        out, err = p.communicate()
        timed_out = True
    return {"exit_code": p.returncode, "timed_out": timed_out, "duration_s": round(time.time() - t0, 3)}, out or "", err or ""


def finish_cmd(meta, out, err):
    errors = []
    if meta["timed_out"]:
        errors.append("Command timed out and was killed")
    if meta["exit_code"] != 0 and not meta["timed_out"]:
        errors.append(f"Exit code {meta['exit_code']}")
    if err.strip():
        errors.append(trunc(err.strip()))
    meta["stderr"] = trunc(err)
    if meta["timed_out"] or meta["exit_code"] != 0:
        raise ApiError("; ".join(errors) or "Command failed", 200, meta, out)
    if err.strip():  # success but stderr (warnings)
        meta["warnings"] = trunc(err.strip())
    return meta, out


class BgProc:
    def __init__(self, command, cwd, env):
        self.id = uuid.uuid4().hex[:8]
        self.command, self.cwd, self.started = command, cwd, time.time()
        self.lines, self.lock = [], threading.Lock()
        self.p = subprocess.Popen(command, shell=True, cwd=cwd, env=env, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  encoding="utf-8", errors="replace", bufsize=1,
                                  start_new_session=(os.name == "posix"))
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):
        for line in iter(self.p.stdout.readline, ""):
            with self.lock:
                self.lines.append(line)
        self.p.stdout.close()

    def info(self):
        rc = self.p.poll()
        return {"id": self.id, "pid": self.p.pid, "command": self.command, "cwd": self.cwd,
                "running": rc is None, "exit_code": rc, "uptime_s": round(time.time() - self.started, 1),
                "output_lines": len(self.lines)}


PROCS = {}


def get_proc(p):
    pid = need(p, "id")
    if pid not in PROCS:
        raise ApiError(f"Unknown process id: {pid}", 404)
    return PROCS[pid]


# --------------------------------------------------------------------------- #
# Manual
# --------------------------------------------------------------------------- #
@app.route("/", methods=["GET"])
def manual():
    head = {
        "name": "Agent Tool Server",
        "description": "HTTP tools for a coding agent: files, directories, search, shell, python, "
                       "background processes, git, system info.",
        "how_to_call": "POST JSON body to an endpoint (GET with query params also works). "
                       "Paths may be absolute or relative to the server's current working directory "
                       "(see /system/cwd, /system/cd). Line numbers are 1-based and ranges are inclusive.",
        "response_format": {
            "success": "bool, true if the operation worked",
            "result": "structured data about the operation (or null)",
            "output": "text output (file content, command stdout, diff, ...)",
            "errors": "list of error/warning strings (empty when everything is fine)",
        },
        "tips": [
            "Prefer /file/edit or /file/multi_edit for small changes instead of rewriting whole files.",
            "Use /file/read_range for big files; use /search/grep to locate code first.",
            "Use /process/start for servers or long jobs; /shell/run for short commands.",
            "On error, 'errors' tells you exactly what went wrong; fix and retry.",
        ],
    }
    if request.args.get("format") == "text":
        lines = [head["name"], head["description"], "", head["how_to_call"], "", "RESPONSE FORMAT:"]
        lines += [f"  {k}: {v}" for k, v in head["response_format"].items()]
        lines += ["", "TIPS:"] + [f"  - {t}" for t in head["tips"]] + ["", "ENDPOINTS:"]
        import json
        for e in MANUAL:
            lines.append(f"\n{'/'.join(e['methods'])} {e['path']}\n  {e['summary']}")
            for k, v in e["params"].items():
                lines.append(f"    - {k}: {v}")
            if e["example"]:
                lines.append(f"  example body: {json.dumps(e['example'])}")
        return Response("\n".join(lines), mimetype="text/plain")
    return jsonify({**head, "endpoints": MANUAL})


@app.route("/health", methods=["GET"])
def health():
    return respond(True, {"status": "ok", "time": time.time()})


# --------------------------------------------------------------------------- #
# File endpoints
# --------------------------------------------------------------------------- #
@endpoint("/file/read", "Read a whole text file.",
          {"path": "string | required", "encoding": "string | optional (utf-8)",
           "line_numbers": "bool | optional (false) prefix lines with numbers in 'output'",
           "max_chars": "int | optional (200000)"},
          {"path": "src/main.py", "line_numbers": True})
def file_read(p):
    path = resolve(need(p, "path"))
    text = read_text(path, as_str(p, "encoding", "utf-8"))
    lines = text.splitlines(keepends=True)
    out = numbered(lines, 1) if as_bool(p, "line_numbers") else text
    return {"path": path, "total_lines": len(lines), "size_chars": len(text)}, trunc(out, as_int(p, "max_chars", MAX_OUTPUT))


@endpoint("/file/read_range", "Read a range of lines (1-based, inclusive).",
          {"path": "string | required", "start_line": "int | optional (1)",
           "end_line": "int | optional (last line)", "line_numbers": "bool | optional (true)",
           "encoding": "string | optional (utf-8)"},
          {"path": "src/main.py", "start_line": 10, "end_line": 40})
def file_read_range(p):
    path = resolve(need(p, "path"))
    lines = read_text(path, as_str(p, "encoding", "utf-8")).splitlines(keepends=True)
    total = len(lines)
    start = as_int(p, "start_line", 1)
    end = as_int(p, "end_line", total)
    if start < 1:
        raise ApiError("'start_line' must be >= 1")
    if total == 0:
        return {"path": path, "total_lines": 0, "start_line": 0, "end_line": 0}, ""
    if start > total:
        raise ApiError(f"'start_line' {start} is past end of file ({total} lines)")
    end = min(end, total)
    if end < start:
        raise ApiError("'end_line' must be >= 'start_line'")
    chunk = lines[start - 1:end]
    out = numbered(chunk, start) if as_bool(p, "line_numbers", True) else "".join(chunk)
    return {"path": path, "total_lines": total, "start_line": start, "end_line": end}, out


@endpoint("/file/read_base64", "Read any file (binary ok) as base64.",
          {"path": "string | required"}, {"path": "image.png"})
def file_read_base64(p):
    path = resolve(need(p, "path"))
    must_exist(path, "file")
    with open(path, "rb") as f:
        data = f.read()
    return {"path": path, "size_bytes": len(data), "base64": base64.b64encode(data).decode()}, ""


@endpoint("/file/create", "Create a NEW file; fails if it already exists (use /file/write to overwrite).",
          {"path": "string | required", "content": "string | optional ('')",
           "create_dirs": "bool | optional (true) create parent dirs", "encoding": "string | optional (utf-8)"},
          {"path": "src/new.py", "content": "print('hi')\n"})
def file_create(p):
    path = resolve(need(p, "path"))
    if os.path.exists(path):
        raise ApiError(f"File already exists: {path}. Use /file/write to overwrite or /file/edit to modify.", 409)
    content = as_str(p, "content", "")
    write_text(path, content, as_str(p, "encoding", "utf-8"), as_bool(p, "create_dirs", True))
    return {"path": path, "created": True, "lines": len(content.splitlines()), "bytes": len(content.encode())}, ""


@endpoint("/file/write", "Write a file, creating it or OVERWRITING it.",
          {"path": "string | required", "content": "string | required",
           "create_dirs": "bool | optional (true)", "encoding": "string | optional (utf-8)"},
          {"path": "a.txt", "content": "hello"})
def file_write(p):
    path = resolve(need(p, "path"))
    content = as_str(p, "content", required=True)
    existed = os.path.exists(path)
    if existed and os.path.isdir(path):
        raise ApiError(f"Path is a directory: {path}")
    write_text(path, content, as_str(p, "encoding", "utf-8"), as_bool(p, "create_dirs", True))
    return {"path": path, "created": not existed, "overwritten": existed,
            "lines": len(content.splitlines()), "bytes": len(content.encode())}, ""


@endpoint("/file/append", "Append text to a file (creates it if missing).",
          {"path": "string | required", "content": "string | required",
           "newline": "bool | optional (false) ensure existing content ends with newline first"},
          {"path": "log.txt", "content": "more\n"})
def file_append(p):
    path = resolve(need(p, "path"))
    content = as_str(p, "content", required=True)
    old = read_text(path) if os.path.isfile(path) else ""
    if as_bool(p, "newline"):
        old = ensure_nl(old)
    write_text(path, old + content)
    return {"path": path, "total_lines": len((old + content).splitlines())}, ""


@endpoint("/file/edit", "Replace exact text in a file (str_replace). old_str must match exactly once "
                        "unless replace_all is true. Returns a unified diff.",
          {"path": "string | required", "old_str": "string | required (non-empty)",
           "new_str": "string | required (can be '')", "replace_all": "bool | optional (false)"},
          {"path": "a.py", "old_str": "x = 1", "new_str": "x = 2"})
def file_edit(p):
    path = resolve(need(p, "path"))
    old_str = as_str(p, "old_str", required=True)
    new_str = as_str(p, "new_str", required=True)
    if old_str == "":
        raise ApiError("'old_str' must not be empty")
    text = read_text(path)
    n = text.count(old_str)
    if n == 0:
        raise ApiError("old_str not found in file. Check whitespace/indentation exactly (use /file/read_range).", 404)
    if n > 1 and not as_bool(p, "replace_all"):
        where = [text.count("\n", 0, m.start()) + 1 for m in re.finditer(re.escape(old_str), text)][:10]
        raise ApiError(f"old_str matches {n} times (lines {where}). Add more context or set replace_all=true.", 409)
    new_text = text.replace(old_str, new_str)
    write_text(path, new_text)
    return {"path": path, "replacements": n}, make_diff(text, new_text, os.path.basename(path))


@endpoint("/file/multi_edit", "Apply several str_replace edits atomically (all or nothing), in order.",
          {"path": "string | required",
           "edits": "list of {old_str, new_str, replace_all?} | required"},
          {"path": "a.py", "edits": [{"old_str": "foo", "new_str": "bar"}]})
def file_multi_edit(p):
    path = resolve(need(p, "path"))
    edits = p.get("edits")
    if not isinstance(edits, list) or not edits:
        raise ApiError("'edits' must be a non-empty list")
    text = read_text(path)
    cur, total = text, 0
    for i, e in enumerate(edits):
        if not isinstance(e, dict) or not e.get("old_str") or "new_str" not in e:
            raise ApiError(f"edit #{i}: needs non-empty 'old_str' and 'new_str'")
        n = cur.count(e["old_str"])
        if n == 0:
            raise ApiError(f"edit #{i}: old_str not found (no changes were written)", 404)
        if n > 1 and not e.get("replace_all"):
            raise ApiError(f"edit #{i}: old_str matches {n} times (no changes were written)", 409)
        cur = cur.replace(e["old_str"], e["new_str"])
        total += n
    write_text(path, cur)
    return {"path": path, "edits_applied": len(edits), "replacements": total}, make_diff(text, cur, os.path.basename(path))


@endpoint("/file/replace_range", "Replace lines start_line..end_line (inclusive) with new content.",
          {"path": "string | required", "start_line": "int | required", "end_line": "int | required",
           "content": "string | required (can be '' to delete)"},
          {"path": "a.py", "start_line": 3, "end_line": 5, "content": "new code\n"})
def file_replace_range(p):
    path = resolve(need(p, "path"))
    start, end = as_int(p, "start_line", required=True), as_int(p, "end_line", required=True)
    content = as_str(p, "content", required=True)
    text = read_text(path)
    lines = text.splitlines(keepends=True)
    if start < 1 or end < start or end > len(lines):
        raise ApiError(f"Invalid range {start}-{end}; file has {len(lines)} lines")
    new_lines = lines[:start - 1] + ([ensure_nl(content)] if content else []) + lines[end:]
    new_text = "".join(new_lines)
    write_text(path, new_text)
    return {"path": path, "total_lines": len(new_text.splitlines())}, make_diff(text, new_text, os.path.basename(path))


@endpoint("/file/insert", "Insert content BEFORE a line number (use total_lines+1 to append at end).",
          {"path": "string | required", "line": "int | required (1-based)", "content": "string | required"},
          {"path": "a.py", "line": 1, "content": "import os\n"})
def file_insert(p):
    path = resolve(need(p, "path"))
    line = as_int(p, "line", required=True)
    content = as_str(p, "content", required=True)
    text = read_text(path)
    lines = text.splitlines(keepends=True)
    if line < 1 or line > len(lines) + 1:
        raise ApiError(f"'line' must be between 1 and {len(lines) + 1}")
    if line == len(lines) + 1 and lines:
        lines[-1] = ensure_nl(lines[-1])
    new_text = "".join(lines[:line - 1]) + ensure_nl(content) + "".join(lines[line - 1:])
    write_text(path, new_text)
    return {"path": path, "total_lines": len(new_text.splitlines())}, make_diff(text, new_text, os.path.basename(path))


@endpoint("/file/delete_lines", "Delete lines start_line..end_line (inclusive).",
          {"path": "string | required", "start_line": "int | required", "end_line": "int | optional (= start_line)"},
          {"path": "a.py", "start_line": 4, "end_line": 6})
def file_delete_lines(p):
    path = resolve(need(p, "path"))
    start = as_int(p, "start_line", required=True)
    end = as_int(p, "end_line", start)
    text = read_text(path)
    lines = text.splitlines(keepends=True)
    if start < 1 or end < start or end > len(lines):
        raise ApiError(f"Invalid range {start}-{end}; file has {len(lines)} lines")
    new_text = "".join(lines[:start - 1] + lines[end:])
    write_text(path, new_text)
    return {"path": path, "deleted": end - start + 1, "total_lines": len(new_text.splitlines())}, \
        make_diff(text, new_text, os.path.basename(path))


@endpoint("/file/delete", "Delete a file.", {"path": "string | required"}, {"path": "tmp.txt"})
def file_delete(p):
    path = resolve(need(p, "path"))
    must_exist(path, "file")
    os.remove(path)
    return {"path": path, "deleted": True}, ""


@endpoint("/file/move", "Move or rename a file or directory.",
          {"src": "string | required", "dst": "string | required", "overwrite": "bool | optional (false)"},
          {"src": "a.txt", "dst": "b/a.txt"})
def file_move(p):
    src, dst = resolve(need(p, "src")), resolve(need(p, "dst"))
    must_exist(src)
    if os.path.exists(dst) and not as_bool(p, "overwrite"):
        raise ApiError(f"Destination exists: {dst} (set overwrite=true)", 409)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)
    return {"src": src, "dst": dst}, ""


@endpoint("/file/copy", "Copy a file or directory tree.",
          {"src": "string | required", "dst": "string | required", "overwrite": "bool | optional (false)"},
          {"src": "a.txt", "dst": "a_copy.txt"})
def file_copy(p):
    src, dst = resolve(need(p, "src")), resolve(need(p, "dst"))
    must_exist(src)
    if os.path.exists(dst) and not as_bool(p, "overwrite"):
        raise ApiError(f"Destination exists: {dst} (set overwrite=true)", 409)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.isdir(src):
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)
    return {"src": src, "dst": dst}, ""


@endpoint("/file/info", "Get metadata about a path (exists, type, size, mtime, line count).",
          {"path": "string | required"}, {"path": "a.py"})
def file_info(p):
    path = resolve(need(p, "path"))
    if not os.path.exists(path):
        return {"path": path, "exists": False}, ""
    st = os.stat(path)
    info = {"path": path, "exists": True, "type": "dir" if os.path.isdir(path) else "file",
            "size_bytes": st.st_size, "modified": st.st_mtime, "mode": oct(st.st_mode & 0o777)}
    if os.path.isfile(path):
        try:
            info["lines"] = len(read_text(path).splitlines())
        except ApiError:
            info["binary"] = True
    return info, ""


@endpoint("/file/diff", "Unified diff between two files, or between a file and given 'content'.",
          {"path": "string | required", "other_path": "string | optional", "content": "string | optional"},
          {"path": "a.py", "content": "new version of file"})
def file_diff(p):
    path = resolve(need(p, "path"))
    a = read_text(path)
    if p.get("other_path"):
        other = resolve(p["other_path"])
        b, label = read_text(other), other
    elif "content" in p:
        b, label = as_str(p, "content"), "provided_content"
    else:
        raise ApiError("Provide 'other_path' or 'content'")
    d = make_diff(a, b, "a") if a != b else ""
    return {"identical": a == b}, d


# --------------------------------------------------------------------------- #
# Directory endpoints
# --------------------------------------------------------------------------- #
@endpoint("/dir/list", "List directory contents.",
          {"path": "string | optional (cwd)", "recursive": "bool | optional (false)",
           "max_depth": "int | optional (3, only if recursive)", "show_hidden": "bool | optional (false)",
           "max_entries": "int | optional (2000)"},
          {"path": ".", "recursive": True, "max_depth": 2})
def dir_list(p):
    root = resolve(p.get("path") or ".")
    must_exist(root, "dir")
    recursive, max_depth = as_bool(p, "recursive"), as_int(p, "max_depth", 3)
    hidden, cap = as_bool(p, "show_hidden"), as_int(p, "max_entries", 2000)
    entries, truncated = [], False

    def walk(d, depth):
        nonlocal truncated
        try:
            names = sorted(os.listdir(d))
        except OSError:
            return
        for name in names:
            if truncated:
                return
            if (not hidden and name.startswith(".")) or name in SKIP_DIRS:
                continue
            full = os.path.join(d, name)
            is_dir = os.path.isdir(full)
            try:
                size = None if is_dir else os.path.getsize(full)
            except OSError:
                size = None
            entries.append({"path": os.path.relpath(full, root), "type": "dir" if is_dir else "file", "size": size})
            if len(entries) >= cap:
                truncated = True
                return
            if is_dir and recursive and depth < max_depth:
                walk(full, depth + 1)

    walk(root, 1)
    out = "\n".join(f"{'[d]' if e['type'] == 'dir' else '   '} {e['path']}" +
                    (f"  ({e['size']} B)" if e["size"] is not None else "") for e in entries)
    return {"path": root, "count": len(entries), "truncated": truncated, "entries": entries}, out


@endpoint("/dir/create", "Create a directory (parents included).", {"path": "string | required"}, {"path": "a/b/c"})
def dir_create(p):
    path = resolve(need(p, "path"))
    existed = os.path.isdir(path)
    os.makedirs(path, exist_ok=True)
    return {"path": path, "already_existed": existed}, ""


@endpoint("/dir/delete", "Delete a directory.",
          {"path": "string | required", "recursive": "bool | optional (false) required if not empty"},
          {"path": "build", "recursive": True})
def dir_delete(p):
    path = resolve(need(p, "path"))
    must_exist(path, "dir")
    if as_bool(p, "recursive"):
        shutil.rmtree(path)
    else:
        try:
            os.rmdir(path)
        except OSError:
            raise ApiError(f"Directory not empty: {path} (set recursive=true)", 409)
    return {"path": path, "deleted": True}, ""


# --------------------------------------------------------------------------- #
# Search endpoints
# --------------------------------------------------------------------------- #
@endpoint("/search/grep", "Search file contents (regex or literal) recursively.",
          {"pattern": "string | required", "path": "string | optional (cwd) file or dir",
           "regex": "bool | optional (true)", "ignore_case": "bool | optional (false)",
           "include": "string | optional glob on filename e.g. '*.py'",
           "context": "int | optional (0) lines of context",
           "max_results": "int | optional (200)"},
          {"pattern": "def main", "path": "src", "include": "*.py"})
def search_grep(p):
    pattern = as_str(p, "pattern", required=True)
    root = resolve(p.get("path") or ".")
    must_exist(root)
    flags = re.IGNORECASE if as_bool(p, "ignore_case") else 0
    try:
        rx = re.compile(pattern if as_bool(p, "regex", True) else re.escape(pattern), flags)
    except re.error as e:
        raise ApiError(f"Invalid regex: {e}")
    include, ctx, cap = p.get("include"), as_int(p, "context", 0), as_int(p, "max_results", 200)
    files = [root] if os.path.isfile(root) else []
    if not files:
        for dp, dns, fns in os.walk(root):
            dns[:] = [d for d in dns if d not in SKIP_DIRS]
            files += [os.path.join(dp, f) for f in fns if not include or fnmatch.fnmatch(f, include)]
    matches, out, truncated = [], [], False
    for f in files:
        try:
            if os.path.getsize(f) > 5_000_000:
                continue
            with open(f, "rb") as fh:
                raw = fh.read()
            if b"\x00" in raw[:8192]:
                continue
            lines = raw.decode("utf-8", "replace").splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines):
            if rx.search(line):
                rel = os.path.relpath(f, os.getcwd())
                matches.append({"file": rel, "line": i + 1, "text": line[:500]})
                for j in range(max(0, i - ctx), min(len(lines), i + ctx + 1)):
                    out.append(f"{rel}:{j + 1}{':' if j == i else '-'} {lines[j][:500]}")
                if ctx:
                    out.append("--")
                if len(matches) >= cap:
                    truncated = True
                    break
        if truncated:
            break
    return {"count": len(matches), "truncated": truncated, "matches": matches}, "\n".join(out)


@endpoint("/search/find", "Find files/dirs by name glob (e.g. '*.py', 'test_*').",
          {"pattern": "string | required glob matched on file name", "path": "string | optional (cwd)",
           "type": "string | optional 'file' | 'dir' | 'any' (any)", "max_results": "int | optional (500)"},
          {"pattern": "*.py", "path": "."})
def search_find(p):
    pattern = as_str(p, "pattern", required=True)
    root = resolve(p.get("path") or ".")
    must_exist(root, "dir")
    kind, cap = p.get("type", "any"), as_int(p, "max_results", 500)
    found = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        names = ([(d, "dir") for d in dns] if kind in ("dir", "any") else []) + \
                ([(f, "file") for f in fns] if kind in ("file", "any") else [])
        for n, _ in names:
            if fnmatch.fnmatch(n, pattern):
                found.append(os.path.relpath(os.path.join(dp, n), root))
        if len(found) >= cap:
            break
    return {"count": len(found), "matches": found[:cap]}, "\n".join(found[:cap])


# --------------------------------------------------------------------------- #
# Execution endpoints
# --------------------------------------------------------------------------- #
@endpoint("/shell/run", "Run a shell command and wait. success=false on non-zero exit or timeout "
                        "(result still has exit_code, stderr; output has stdout).",
          {"command": "string | required", "cwd": "string | optional", "timeout": "int seconds | optional (60)",
           "env": "object | optional extra env vars", "stdin": "string | optional"},
          {"command": "ls -la", "cwd": ".", "timeout": 30})
def shell_run(p):
    cmd = as_str(p, "command", required=True)
    cwd = resolve(p["cwd"]) if p.get("cwd") else os.getcwd()
    must_exist(cwd, "dir")
    meta, out, err = run_cmd(cmd, True, cwd, as_int(p, "timeout", DEFAULT_TIMEOUT), build_env(p.get("env")), p.get("stdin"))
    return finish_cmd(meta, out, err)


@endpoint("/python/run", "Execute Python code with the server's interpreter (fresh process).",
          {"code": "string | required", "cwd": "string | optional", "timeout": "int | optional (60)"},
          {"code": "print(2+2)"})
def python_run(p):
    code = as_str(p, "code", required=True)
    cwd = resolve(p["cwd"]) if p.get("cwd") else os.getcwd()
    must_exist(cwd, "dir")
    meta, out, err = run_cmd([sys.executable, "-c", code], False, cwd, as_int(p, "timeout", DEFAULT_TIMEOUT))
    return finish_cmd(meta, out, err)


@endpoint("/process/start", "Start a long-running background command (dev server, watcher, ...). Returns an id.",
          {"command": "string | required", "cwd": "string | optional", "env": "object | optional"},
          {"command": "python -m http.server 8000"})
def process_start(p):
    cmd = as_str(p, "command", required=True)
    cwd = resolve(p["cwd"]) if p.get("cwd") else os.getcwd()
    must_exist(cwd, "dir")
    bp = BgProc(cmd, cwd, build_env(p.get("env")))
    PROCS[bp.id] = bp
    return bp.info(), ""


@endpoint("/process/list", "List background processes.", {})
def process_list(p):
    return [bp.info() for bp in PROCS.values()], ""


@endpoint("/process/status", "Status of a background process.", {"id": "string | required"}, {"id": "ab12cd34"})
def process_status(p):
    return get_proc(p).info(), ""


@endpoint("/process/output", "Read output of a background process (stdout+stderr merged).",
          {"id": "string | required",
           "since_line": "int | optional (0) only return lines after this index; pass back 'next_line'",
           "tail": "int | optional only the last N lines (overrides since_line)"},
          {"id": "ab12cd34", "since_line": 0})
def process_output(p):
    bp = get_proc(p)
    with bp.lock:
        lines = list(bp.lines)
    tail = as_int(p, "tail")
    start = max(0, len(lines) - tail) if tail else as_int(p, "since_line", 0)
    return {**bp.info(), "next_line": len(lines)}, "".join(lines[start:])


@endpoint("/process/stdin", "Send text to a background process's stdin.",
          {"id": "string | required", "data": "string | required (add \\n to submit)"},
          {"id": "ab12cd34", "data": "yes\n"})
def process_stdin(p):
    bp = get_proc(p)
    if bp.p.poll() is not None:
        raise ApiError("Process has already exited", 409)
    try:
        bp.p.stdin.write(as_str(p, "data", required=True))
        bp.p.stdin.flush()
    except OSError as e:
        raise ApiError(f"Could not write to stdin: {e}")
    return {"id": bp.id, "written": True}, ""


@endpoint("/process/kill", "Kill a background process (and its children).",
          {"id": "string | required", "remove": "bool | optional (false) forget it afterwards"},
          {"id": "ab12cd34"})
def process_kill(p):
    bp = get_proc(p)
    if bp.p.poll() is None:
        kill_tree(bp.p)
        try:
            bp.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    info = bp.info()
    if as_bool(p, "remove"):
        PROCS.pop(bp.id, None)
    return info, ""


@endpoint("/git", "Run a git command: pass args as a string, e.g. 'status -s' or 'diff HEAD~1'.",
          {"args": "string | required", "cwd": "string | optional", "timeout": "int | optional (60)"},
          {"args": "status -s"})
def git(p):
    args = as_str(p, "args", required=True)
    if not shutil.which("git"):
        raise ApiError("git is not installed on the server", 500)
    cwd = resolve(p["cwd"]) if p.get("cwd") else os.getcwd()
    must_exist(cwd, "dir")
    meta, out, err = run_cmd("git " + args, True, cwd, as_int(p, "timeout", DEFAULT_TIMEOUT))
    return finish_cmd(meta, out, err)


# --------------------------------------------------------------------------- #
# System endpoints
# --------------------------------------------------------------------------- #
@endpoint("/system/info", "OS, python, user, cwd, and which common tools are installed.", {})
def system_info(p):
    tools = ["git", "python", "python3", "pip", "node", "npm", "yarn", "gcc", "g++", "make", "cargo",
             "go", "java", "docker", "curl", "wget", "rg", "grep"]
    return {"os": platform.platform(), "python": sys.version.split()[0], "user": getpass.getuser(),
            "hostname": platform.node(), "cwd": os.getcwd(), "cpu_count": os.cpu_count(),
            "tools": {t: shutil.which(t) for t in tools if shutil.which(t)}}, ""


@endpoint("/system/cwd", "Get the server's current working directory.", {})
def system_cwd(p):
    return {"cwd": os.getcwd()}, os.getcwd()


@endpoint("/system/cd", "Change the server's working directory (affects relative paths).",
          {"path": "string | required"}, {"path": "~/project"})
def system_cd(p):
    path = resolve(need(p, "path"))
    must_exist(path, "dir")
    os.chdir(path)
    return {"cwd": os.getcwd()}, ""


@endpoint("/system/env", "Read environment variables (all, or one by 'name').",
          {"name": "string | optional"}, {"name": "PATH"})
def system_env(p):
    if p.get("name"):
        return {p["name"]: os.environ.get(p["name"])}, ""
    return dict(os.environ), ""


# --------------------------------------------------------------------------- #
@app.errorhandler(404)
def nf(_):
    return respond(False, None, "", ["Unknown endpoint. GET / for the manual."], 404)


@app.errorhandler(405)
def bad_method(_):
    return respond(False, None, "", ["Method not allowed for this endpoint. GET / for the manual."], 405)


@app.errorhandler(500)
def ise(e):
    return respond(False, None, "", [f"Internal server error: {e}"], 500)


if __name__ == "__main__":
    host, port = os.environ.get("HOST", "0.0.0.0"), int(os.environ.get("PORT", 5000))
    print(f"Agent Tool Server on http://{host}:{port}  (cwd: {os.getcwd()})")
    app.run(host=host, port=port, threaded=True)
