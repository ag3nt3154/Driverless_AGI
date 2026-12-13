"""dagi_rpa core: locator ladder, safety gates, CLI and halt evidence for agent-written scripts.

Scripts import it (`from dagi_rpa import Ctx, main`). Stdlib only; it imports nothing from dagi's
app packages. Semantics mirror rpa/resolver.py and rpa/safety.py (wiki/design/rpa-scripts.md).
"""

import argparse
import datetime as _dt
import inspect
import json
import os
import pathlib
import re
import sys
import time
import typing
from dataclasses import dataclass

EXIT_OK, EXIT_DEGRADED, EXIT_HALTED, EXIT_USAGE, EXIT_CANCELLED, EXIT_DENIED = 0, 1, 2, 3, 4, 5
_NO_DEFAULT = object()


def _uia_backend():
    from dagi_rpa.uia import UiaBackend
    return UiaBackend()


def _browser_backend():
    from dagi_rpa.browser import BrowserBackend
    return BrowserBackend()


#: Backend factories by root kind; `main` creates one only when the script first uses that kind.
DEFAULT_BACKENDS = {"window": _uia_backend, "browser": _browser_backend}


# -- errors ------------------------------------------------------------------------

class Halt(Exception):
    """The script stops here; evidence is written. Exit code 2."""

    def __init__(self, reason, *, locators=None):
        super().__init__(reason)
        self.reason = reason
        self.locators = locators


class Ambiguous(Halt):
    """More than one element matched a locator: never guess which one."""


class NotFound(Halt):
    """No locator rung matched exactly one element."""


class Denied(Exception):
    """A sensitive action was not confirmed. Exit code 5."""


class Cancelled(Exception):
    """Stopped on purpose (Ctrl+C, mouse-corner failsafe). Exit code 4."""


class UsageError(Exception):
    """Bad arguments or configuration (e.g. a missing secret env var). Exit code 3."""


class Secret(str):
    """A value read from the environment by `Ctx.secret`; the only kind a password field accepts."""

    def __repr__(self):
        return "Secret(***)"


# -- sensitive actions (same keywords as rpa/safety.py) ---------------------------------

GATED_ACTIONS = frozenset({"click", "double_click", "set_value", "type", "key", "select", "upload"})
_SENSITIVE_KEYWORDS = (
    "send", "submit", "delete", "remove", "pay", "purchase", "buy", "transfer", "post",
    "publish", "confirm", "sign out", "log out", "don't save", "don’t save", "do not save",
    "discard",
)
_SENSITIVE_PATTERNS = tuple(
    re.compile(r"\b" + r"\s+".join(re.escape(w) for w in k.split()) + r"\b") for k in _SENSITIVE_KEYWORDS
)
_ALLOW_WORDS = frozenset(
    {"allow", "allowed", "allow once", "yes", "y", "ok", "okay", "approve", "approved"}
)


def is_sensitive(name):
    """True if `name`, lower-cased, contains a sensitive keyword at a word boundary."""
    text = (name or "").lower()
    return any(p.search(text) for p in _SENSITIVE_PATTERNS)


def is_allow_answer(answer, allow_label="Allow once"):
    if not isinstance(answer, str):
        return False
    word = answer.strip().strip(".!").strip().lower()
    return word == allow_label.lower() or word in _ALLOW_WORDS


# -- locator ladder -----------------------------------------------------------------------

def select_matches(elements, spec, match_one):
    """The elements (outline order) that `spec` matches, with `match_one(element, spec)` per backend.

    `after: {<spec>}` keeps only the nearest following sibling of the one anchor element that the
    inner spec matches (same parent path, later in the walk; the anchor's own children are not
    siblings). No anchor -> no match; more than one anchor -> `Ambiguous` (never guess).
    """
    spec = dict(spec)
    after = spec.pop("after", None)
    candidates = [e for e in elements if match_one(e, spec)]
    if after is None:
        return candidates
    anchors = [e for e in elements if match_one(e, after)]
    if len(anchors) > 1:
        raise Ambiguous(f"ambiguous anchor {after!r}: {len(anchors)} matches")
    if not anchors:
        return []
    anchor = anchors[0]
    parent = list(anchor.get("path") or ())
    wanted = {e["index"] for e in candidates}
    # Outline order is a depth-first walk: the parent's subtree ends at the first later element
    # whose path does not start with the parent's path. Path text alone cannot tell two parents
    # with the same "Role:Name" apart, so never search past that point.
    for e in sorted(elements, key=lambda e: e["index"]):
        if e["index"] <= anchor["index"]:
            continue
        path = list(e.get("path") or ())
        if path[:len(parent)] != parent or len(path) < len(parent):
            break
        if path == parent and e["index"] in wanted:
            return [e]
    return []


def find_unique(backend, root, locators, allow_coords=False):
    """Walk `locators` in order; the first rung with exactly one match wins -> (element, rung).

    `ocr` / `image` rungs are skipped (not resolved yet); `coords` only with `allow_coords`.
    More than one match raises `Ambiguous` at once (never falls through); none on every
    rung raises `NotFound`.
    """
    root_id = getattr(root, "id", root)
    for rung, locator in enumerate(locators):
        if "ocr" in locator or "image" in locator:
            continue
        if "coords" in locator and not allow_coords:
            continue
        matches = backend.find(root_id, locator)
        if len(matches) == 1:
            return matches[0], rung
        if len(matches) > 1:
            raise Ambiguous(f"ambiguous locator {locator!r}: {len(matches)} matches", locators=locators)
    raise NotFound(f"no locator matched a single element: {locators!r}", locators=locators)


# -- context ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Root:
    """A window ("window" backend) or browser tab ("browser" backend)."""

    kind: str
    id: str
    title: str
    app: str
    url: typing.Optional[str] = None


def _root(kind, data):
    return Root(kind=kind, id=str(data["id"]), title=data.get("title") or "", app=data.get("app") or "",
                url=data.get("url"))


class Ctx:
    """What `run()` drives the UI with. Every act goes through the ladder and the gates."""

    poll_s = 0.25
    retry_backoff_s = 1.0

    def __init__(self, backends, *, name, confirm_mode="ask", lock=None, stdin=None, stdout=None,
                 factories=None):
        self._backends = dict(backends)
        self._factories = dict(factories or {})
        self.name = name
        self.confirm_mode = confirm_mode
        self._lock = lock
        self._lock_held = False
        self._stdin = stdin if stdin is not None else sys.stdin
        self._stdout = stdout if stdout is not None else sys.stdout
        self._secrets = []
        self.degraded = False
        self.opened = []  # roots this run launched
        self.current = {}  # helper, line, locators, root of the call in progress

    # -- bookkeeping --
    def _mark(self, helper, root=None, locators=None):
        caller = sys._getframe(2)
        self.current = {"helper": helper, "line": caller.f_lineno, "locators": locators, "root": root}

    def _backend(self, kind):
        if kind not in self._backends and kind in self._factories:
            try:
                self._backends[kind] = self._factories[kind]()
            except Exception as exc:
                raise UsageError(f"cannot start the {kind!r} backend: {exc}") from exc
        try:
            return self._backends[kind]
        except KeyError:
            raise UsageError(f"this script has no {kind!r} backend") from None

    def redact(self, text):
        """Hide every secret: raw, and as JSON or repr would escape it (`"`, `'`, backslash, non-ASCII)."""
        text = "" if text is None else str(text)
        forms = set()
        for value in self._secrets:
            if value:
                forms |= {value, json.dumps(value)[1:-1], repr(value)[1:-1],
                          json.dumps(value, ensure_ascii=False)[1:-1]}
        for form in sorted(forms, key=len, reverse=True):
            text = text.replace(form, "***")
        return text

    def redact_obj(self, obj):
        """`redact` applied to every string inside dicts/lists, before any serialisation."""
        if isinstance(obj, str):
            return self.redact(obj)
        if isinstance(obj, dict):
            return {k: self.redact_obj(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [self.redact_obj(v) for v in obj]
        return obj

    @property
    def has_short_secret(self):
        return any(len(v) < 4 for v in self._secrets)

    def _take_lock(self):
        if self._lock is None or self._lock_held:
            return
        try:
            self._lock.acquire(f"script:{self.name}")
        except Exception as exc:  # DesktopBusy or an unreadable lock file
            raise Halt(f"desktop lock: {exc}") from exc
        self._lock_held = True

    def close(self):
        """Release the desktop lock and shut the backends down (always called by `main`)."""
        if self._lock_held:
            try:
                self._lock.release(f"script:{self.name}")
            finally:
                self._lock_held = False
        for backend in self._backends.values():
            try:
                backend.close()
            except Exception:
                pass

    # -- secrets and confirmation --
    def secret(self, env_name):
        value = os.environ.get(env_name)
        if not value:
            raise UsageError(f"secret {env_name} is not set in the environment")
        self._secrets.append(value)
        return Secret(value)

    def confirm(self, question):
        """Raise `Denied` unless the action is confirmed. Modes: ask | deny | allow | dagi."""
        question = self.redact(question)
        mode = self.confirm_mode
        if mode == "allow":
            return
        if mode == "dagi":
            self._stdout.write(json.dumps({"dagi_rpa": "confirm", "question": question}) + "\n")
            self._stdout.flush()
            line = self._stdin.readline().strip()
            try:
                answer = json.loads(line).get("answer") if line.startswith("{") else line
            except (ValueError, AttributeError):
                answer = None
            if is_allow_answer(answer):
                return
        elif mode == "ask":
            isatty = getattr(self._stdin, "isatty", None)
            if isatty is not None and isatty():
                self._stdout.write(f"{question} [allow/deny] ")
                self._stdout.flush()
                if is_allow_answer(self._stdin.readline()):
                    return
        raise Denied(f"not confirmed: {question}")

    # -- roots --
    def _wait_root(self, kind, pred, timeout, desc):
        backend = self._backend(kind)
        deadline = time.monotonic() + timeout
        while True:
            try:
                found = [r for r in backend.roots() if pred(r)]
            except Exception as exc:
                raise Halt(f"listing {kind} roots failed: {exc}") from exc
            if len(found) == 1:
                return _root(kind, found[0])
            if len(found) > 1:
                raise Ambiguous(f"{len(found)} {kind}s match {desc}")
            if time.monotonic() >= deadline:
                raise Halt(f"no {kind} matching {desc} within {timeout}s")
            time.sleep(self.poll_s)

    def window(self, title_re, timeout=10):
        """The one desktop window whose title matches `title_re` (waits up to `timeout`)."""
        self._mark("window")
        pattern = re.compile(title_re)
        return self._wait_root("window", lambda r: pattern.search(r.get("title") or ""), timeout,
                               f"title {title_re!r}")

    def tab(self, url_re, timeout=10):
        """The one browser tab whose URL matches `url_re`."""
        self._mark("tab")
        pattern = re.compile(url_re)
        return self._wait_root("browser", lambda r: pattern.search(r.get("url") or ""), timeout,
                               f"url {url_re!r}")

    def launch(self, target, *, title_re=None, timeout=20):
        """Start an app (exe path) or open a URL in a new tab; returns its root."""
        self._mark("launch")
        kind = "browser" if re.match(r"^(https?|about|file):", target) else "window"
        backend = self._backend(kind)
        try:
            root = _root(kind, backend.launch(target))
        except Exception as exc:
            raise Halt(f"launch {target!r} failed: {exc}") from exc
        self.opened.append(root)
        if title_re:
            pattern = re.compile(title_re)
            deadline = time.monotonic() + timeout
            while not pattern.search(self._refresh(root).title):
                if time.monotonic() >= deadline:
                    raise Halt(f"{target!r}: title did not match {title_re!r} within {timeout}s")
                time.sleep(self.poll_s)
        return root

    def _refresh(self, root):
        for r in self._backend(root.kind).roots():
            if str(r["id"]) == root.id:
                return _root(root.kind, r)
        raise Halt(f"{root.kind} {root.title!r} is gone")

    # -- resolving and acting --
    def _find(self, root, locators, allow_coords):
        backend = self._backend(root.kind)
        try:
            if backend.needs_lock_to_observe(root.id):
                self._take_lock()
            return find_unique(backend, root, locators, allow_coords=allow_coords)
        except (Halt, Denied, Cancelled, UsageError):
            raise
        except Exception as exc:
            if getattr(exc, "dagi_cancel", False):
                raise Cancelled(str(exc)) from exc
            raise Halt(f"finding {locators!r} failed: {exc}", locators=locators) from exc

    def _act(self, root, locators, action, value=None, *, sensitive=False, allow_coords=False, retry=0,
             expect=None, expect_timeout=10):
        """Find, confirm, act once, then optionally wait for `expect`.

        `retry` repeats only attempts whose act was *not sent*: the element was not found yet, or
        the backend refused before any input (`dagi_not_sent`). Once input may have reached the app,
        a failure halts with "outcome unknown" and the act is never repeated (G5). `expect` waits
        for locators to appear after the act; a timeout halts and does not repeat the act either.
        """
        backend = self._backend(root.kind)
        for attempt in range(retry + 1):
            try:
                element, rung = self._find(root, locators, allow_coords)
            except (Ambiguous, Denied, Cancelled, UsageError):
                raise
            except Halt:
                if attempt >= retry:
                    raise
                time.sleep(self.retry_backoff_s)
                continue
            if (element.get("secure") and action in ("set_value", "type")
                    and value is not None and not isinstance(value, Secret)):
                raise Halt("refusing a literal value for a password field; use ctx.secret(...)",
                           locators=locators)
            # An explicit sensitive=True always asks (also for close_window); otherwise gated
            # actions ask when the element's own name is sensitive. Each attempt asks again.
            if sensitive or (action in GATED_ACTIONS and is_sensitive(element.get("name"))):
                self.confirm(f'Confirm: {action} on {element.get("role")} "{element.get("name")}" '
                             f"in {root.app or root.title}?")
            if backend.needs_lock(action):
                self._take_lock()
            try:
                backend.act(root.id, element, action, value)
            except Exception as exc:
                if getattr(exc, "dagi_cancel", False):
                    raise Cancelled(str(exc)) from exc
                if getattr(exc, "dagi_not_sent", False) and attempt < retry:
                    time.sleep(self.retry_backoff_s)
                    continue
                if getattr(exc, "dagi_not_sent", False):
                    raise Halt(f"{action} not sent: {self.redact(exc)}", locators=locators) from exc
                raise Halt(f"{action} sent, outcome unknown: {self.redact(exc)}; not repeated",
                           locators=locators) from exc
            if rung > 0:
                self.degraded = True
            if expect:
                try:
                    self._poll(lambda: self._count(root, expect) > 0, expect_timeout, f"{expect!r} to appear")
                except Halt as exc:
                    raise Halt(f"{action} sent, but {exc.reason}; not repeated", locators=expect) from exc
            return element

    def click(self, root, locators, **kw):
        self._mark("click", root, locators)
        return self._act(root, locators, "click", **kw)

    def double_click(self, root, locators, **kw):
        self._mark("double_click", root, locators)
        return self._act(root, locators, "double_click", **kw)

    def right_click(self, root, locators, **kw):
        self._mark("right_click", root, locators)
        return self._act(root, locators, "right_click", **kw)

    def set_value(self, root, locators, value, **kw):
        self._mark("set_value", root, locators)
        return self._act(root, locators, "set_value", value, **kw)

    def type(self, root, locators, text, **kw):
        self._mark("type", root, locators)
        return self._act(root, locators, "type", text, **kw)

    def key(self, root, locators, chord, **kw):
        self._mark("key", root, locators)
        return self._act(root, locators, "key", chord, **kw)

    def select(self, root, locators, option=None, **kw):
        self._mark("select", root, locators)
        return self._act(root, locators, "select", option, **kw)

    def scroll(self, root, locators, direction="down", **kw):
        self._mark("scroll", root, locators)
        return self._act(root, locators, "scroll", direction, **kw)

    def upload(self, root, locators, path, **kw):
        self._mark("upload", root, locators)
        return self._act(root, locators, "upload", str(path), **kw)

    def focus(self, root, locators, **kw):
        self._mark("focus", root, locators)
        return self._act(root, locators, "focus", **kw)

    def close_window(self, root, locators=None, *, sensitive=False, **kw):
        """Close the window/tab that holds `locators`' element, or `root` itself."""
        self._mark("close_window", root, locators)
        if locators:
            return self._act(root, locators, "close_window", sensitive=sensitive, **kw)
        if sensitive:
            self.confirm(f"Confirm: close {root.title!r}?")
        try:
            self._backend(root.kind).close_root(root.id)
        except Exception as exc:
            raise Halt(f"closing {root.title!r} failed: {exc}") from exc
        return None

    # -- reading, checks and waits --
    def text(self, root, locators, *, default=_NO_DEFAULT, allow_coords=False):
        """The element's value (when it has one, even ""), else its name.

        No match halts `NotFound` unless `default` is given; ambiguity always halts. A password
        field is never read.
        """
        self._mark("text", root, locators)
        try:
            element, rung = self._find(root, locators, allow_coords)
        except NotFound:
            if default is _NO_DEFAULT:
                raise
            return default
        if element.get("secure"):
            raise Halt("refusing to read a password field", locators=locators)
        if rung > 0:
            self.degraded = True
        value = element.get("value")
        return str(value) if value is not None else (element.get("name") or "")

    def exists(self, root, locators, allow_coords=False):
        """True if some rung matches (ambiguous counts as present)."""
        self._mark("exists", root, locators)
        try:
            self._find(root, locators, allow_coords)
        except Ambiguous:
            return True
        except NotFound:
            return False
        return True

    def _poll(self, check, timeout, what):
        deadline = time.monotonic() + timeout
        while True:
            if check():
                return
            if time.monotonic() >= deadline:
                raise Halt(f"timed out after {timeout}s waiting for {what}")
            time.sleep(self.poll_s)

    def _count(self, root, locators):
        backend = self._backend(root.kind)
        try:
            return sum(len(backend.find(root.id, loc)) for loc in locators
                       if not ("ocr" in loc or "image" in loc or "coords" in loc))
        except Exception:
            return 0  # the root is mid-change (e.g. a dialog closing); poll again

    def wait_present(self, root, locators, timeout=10):
        self._mark("wait_present", root, locators)
        self._poll(lambda: self._count(root, locators) > 0, timeout, f"{locators!r} to appear")

    def wait_gone(self, root, locators, timeout=10):
        self._mark("wait_gone", root, locators)
        self._poll(lambda: self._count(root, locators) == 0, timeout, f"{locators!r} to disappear")

    def wait_window(self, title_re, timeout=10):
        return self.window(title_re, timeout=timeout)

    def wait_text(self, root, contains, timeout=10):
        self._mark("wait_text", root)
        backend = self._backend(root.kind)

        def check():
            try:
                return any(contains in (e.get("name") or "") or contains in str(e.get("value") or "")
                           for e in backend.outline(root.id) if not e.get("secure"))
            except Exception:
                return False

        self._poll(check, timeout, f"text {contains!r}")

    def sleep(self, seconds):
        time.sleep(seconds)


# -- halt evidence ------------------------------------------------------------------------

def format_outline(elements, redact=str):
    """One line per element. `redact` runs on each field before formatting (repr escapes)."""
    lines = []
    for e in elements:
        value = "[secure]" if e.get("secure") else e.get("value")
        if value is not None and not isinstance(value, str):
            value = str(value)
        value = None if value is None else redact(value)
        parts = [f'[{e.get("index")}] {e.get("role")} "{redact(e.get("name") or "")}"']
        if e.get("automation_id"):
            parts.append(f'id={e["automation_id"]}')
        if value not in (None, ""):
            parts.append(f"value={value!r}")
        lines.append(" ".join(parts))
    return "\n".join(lines) + "\n"


def write_evidence(ctx, runs_dir, exc):
    """runs/<ts>/halt.json (+ screenshot.png, outline.txt when the root can be read)."""
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    run_dir = pathlib.Path(runs_dir) / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    cur = ctx.current
    root = cur.get("root")
    data = {
        "kind": type(exc).__name__,
        "reason": ctx.redact(getattr(exc, "reason", None) or exc),
        "helper": cur.get("helper"),
        "line": cur.get("line"),
        "locators": getattr(exc, "locators", None) or cur.get("locators"),
        "root": None if root is None else {"kind": root.kind, "title": root.title, "app": root.app,
                                           "url": root.url},
        "time": _dt.datetime.now().isoformat(timespec="seconds"),
    }
    text = json.dumps(ctx.redact_obj(data), indent=2, ensure_ascii=False)
    (run_dir / "halt.json").write_text(ctx.redact(text), encoding="utf-8")
    if root is not None:
        backend = ctx._backends.get(root.kind)
        try:
            image = backend.screenshot(root.id)
            if image is not None:
                image.save(run_dir / "screenshot.png")
        except Exception:
            pass
        try:
            if ctx.has_short_secret:
                text = "[outline withheld: a secret shorter than 4 characters cannot be redacted safely]\n"
            else:
                text = ctx.redact(format_outline(backend.outline(root.id), redact=ctx.redact))
            (run_dir / "outline.txt").write_text(text, encoding="utf-8")
        except Exception:
            pass
    return run_dir


# -- CLI ----------------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


_TYPES = {"str": str, "int": int, "float": float, "bool": bool, "Path": pathlib.Path,
          "pathlib.Path": pathlib.Path}


def _param_type(run, param):
    try:
        hint = typing.get_type_hints(run).get(param.name, str)
    except Exception:
        hint = param.annotation
    if isinstance(hint, str):
        hint = _TYPES.get(hint, str)
    return hint if hint in (str, int, float, bool, pathlib.Path) else str


def build_parser(run):
    doc = (run.__doc__ or inspect.getmodule(run).__doc__ or "").strip()
    parser = _Parser(description=doc.splitlines()[0] if doc else None)
    for param in inspect.signature(run).parameters.values():
        if param.name == "ctx" or param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        flag = "--" + param.name.replace("_", "-")
        kind = _param_type(run, param)
        required = param.default is inspect.Parameter.empty
        if kind is bool:
            action = argparse.BooleanOptionalAction if param.default is True else "store_true"
            parser.add_argument(flag, dest=param.name, action=action, default=bool(param.default is True))
        else:
            parser.add_argument(flag, dest=param.name, type=kind, required=required,
                                default=None if required else param.default,
                                help=None if required else f"default: {param.default!r}")
    parser.add_argument("--confirm", choices=("ask", "deny", "allow", "dagi"), default="ask",
                        help="sensitive actions: ask on the console (default; denies without a TTY), "
                             "deny, allow, or dagi (JSON lines on stdin/stdout)")
    parser.add_argument("--runs-dir", default=None, help="where halt evidence goes (default: runs/ next to the script)")
    return parser


_DEFAULT = object()


def _is_console(stream):
    """True only for a real interactive console. On Windows a redirect from NUL reports
    `isatty() == True`, so a stream with a file descriptor must also pass GetConsoleMode."""
    isatty = getattr(stream, "isatty", None)
    if isatty is None or not isatty():
        return False
    if sys.platform != "win32":
        return True
    try:
        fd = stream.fileno()
    except (AttributeError, OSError, ValueError):
        return True  # an in-memory test double that says it is a TTY
    try:
        import ctypes
        import msvcrt

        mode = ctypes.c_ulong()
        return bool(ctypes.windll.kernel32.GetConsoleMode(msvcrt.get_osfhandle(fd), ctypes.byref(mode)))
    except Exception:
        return False


def main(run, *, argv=None, backends=None, lock=_DEFAULT, stdin=None, stdout=None, name=None):
    """Parse the CLI from `run()`'s signature, run it, and return the exit code.

    0 ok, 1 degraded (a lower locator rung matched), 2 halted, 3 usage/config error,
    4 cancelled, 5 denied (a sensitive action was not confirmed). `backends` (tests) is a
    zero-argument callable returning {kind: backend}; by default backends start on first use.
    `--confirm allow` is refused unless stdin and stdout are a real console: only a person may
    allow every sensitive act; dagi's `rpa_run` uses `--confirm dagi`.
    """
    try:
        args = vars(build_parser(run).parse_args(argv))
    except SystemExit as exc:  # --help (0) or a usage error (3)
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    confirm_mode = args.pop("confirm")
    if confirm_mode == "allow" and not (_is_console(stdin if stdin is not None else sys.stdin)
                                        and _is_console(stdout if stdout is not None else sys.stdout)):
        print("--confirm allow needs a person at an interactive console; refused "
              "(use --confirm ask, or run it from dagi with rpa_run)", file=sys.stderr)
        return EXIT_USAGE
    script_path = pathlib.Path(inspect.getfile(run)).resolve()
    runs_dir = args.pop("runs_dir") or script_path.parent / "runs"
    name = name or script_path.stem
    if lock is _DEFAULT:
        from dagi_rpa.lock import DesktopLock
        lock = DesktopLock()
    out = stdout if stdout is not None else sys.stdout
    ctx = None
    status, reason, run_dir = "ok", None, None
    try:
        ctx = Ctx(backends() if backends else {}, name=name, confirm_mode=confirm_mode, lock=lock,
                  stdin=stdin, stdout=out, factories=None if backends else DEFAULT_BACKENDS)
        run(**args, ctx=ctx)
        status = "degraded" if ctx.degraded else "ok"
    except Halt as exc:
        status, reason = "halted", str(exc)
        try:
            run_dir = write_evidence(ctx, runs_dir, exc)
        except Exception as ev_exc:
            reason += f" (evidence not written: {ev_exc})"
    except Denied as exc:
        status, reason = "denied", str(exc)
    except (Cancelled, KeyboardInterrupt) as exc:
        status, reason = "cancelled", str(exc) or "interrupted"
    except UsageError as exc:
        status, reason = "usage", str(exc)
    except Exception as exc:  # an unexpected bug or backend failure: halt with evidence
        status, reason = "halted", f"{type(exc).__name__}: {exc}"
        if ctx is not None:
            try:
                run_dir = write_evidence(ctx, runs_dir, exc)
            except Exception:
                pass
    finally:
        if ctx is not None:
            ctx.close()
    redact = ctx.redact if ctx is not None else str
    reason = redact(reason) if reason else None
    if confirm_mode == "dagi":
        opened = [{"kind": r.kind, "id": r.id, "title": redact(r.title)} for r in (ctx.opened if ctx else [])]
        out.write(json.dumps({"dagi_rpa": "result", "status": status, "reason": reason,
                              "run_dir": str(run_dir) if run_dir else None, "opened": opened}) + "\n")
        out.flush()
    print(f"{name}: {status}" + (f": {reason}" if reason else "")
          + (f" (evidence: {run_dir})" if run_dir else ""), file=sys.stderr)
    return {"ok": EXIT_OK, "degraded": EXIT_DEGRADED, "halted": EXIT_HALTED, "usage": EXIT_USAGE,
            "cancelled": EXIT_CANCELLED, "denied": EXIT_DENIED}[status]
