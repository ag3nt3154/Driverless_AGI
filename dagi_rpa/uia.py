"""dagi_rpa Windows desktop backend (UI Automation via `uiautomation`).

Ported from rpa/drivers/uia.py. Elements are plain dicts; `act` re-walks the window and
refuses (raises) unless the live element at that index is still the same one, so it never
acts on whatever has moved into its place. Real mouse/keyboard input first checks the
mouse-corner failsafe and that the root (or a window it owns) is in the foreground.
"""

import ctypes
import os
import re
import subprocess
import time

from dagi_rpa.core import select_matches

UIA_MAX_DEPTH = 30
UIA_MAX_NODES = 1500
UIA_KEY_INTERVAL_S = 0.04  # Win11 Notepad garbled text sent at 0.01 s
UIA_ELECTRON_APPS = {"code.exe", "claude.exe", "slack.exe", "discord.exe", "teams.exe"}
UIA_INTERACTIVE_ROLES = {
    "Button", "Edit", "CheckBox", "ComboBox", "RadioButton", "MenuItem", "ListItem", "TabItem",
    "Hyperlink", "Slider", "Spinner", "TreeItem", "DataItem", "SplitButton",
}
_UIA_LOCK_ACTIONS = {"click", "type", "key", "double_click", "right_click"}
_UIA_TRANSIENT_HRESULTS = {-2147220991}  # EVENT_E_ALL_SUBSCRIBERS_FAILED
_UIA_MODIFIERS = {"ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "win": "Win"}
_UIA_NAMED_KEYS = {
    "enter": "Enter", "tab": "Tab", "escape": "Esc", "esc": "Esc", "backspace": "Back",
    "delete": "Delete", "insert": "Insert", "space": "Space", "home": "Home", "end": "End",
    "pageup": "PageUp", "pagedown": "PageDown", "up": "Up", "down": "Down",
    "left": "Left", "right": "Right", **{f"f{n}": f"F{n}" for n in range(1, 13)},
}


class UiaWrongElement(Exception):
    """The UI changed between finding an element and acting on it (raised before any input)."""

    dagi_not_sent = True


class UiaFailsafe(Exception):
    """The mouse cursor sat in a screen corner: stop on purpose."""

    dagi_cancel = True


def _uia_escape_text(text):
    return "".join("{" + ch + "}" if ch in "{}" else ch for ch in text)


def to_uia_keys(chord):
    """`ctrl+shift+s` -> `{Ctrl}{Shift}s` (same chord syntax as rpa/keys.py)."""
    text = (chord or "").strip().lower()
    if text == "+" or text.endswith("++"):
        parts = [*(p.strip() for p in text[:-2].split("+") if text != "+"), "+"]
    else:
        parts = [p.strip() for p in text.split("+")]
    if not parts or not parts[-1]:
        raise ValueError(f"empty key chord {chord!r}")
    *mods, key = parts
    if any(m not in _UIA_MODIFIERS for m in mods) or len(set(mods)) != len(mods):
        raise ValueError(f"bad modifiers in key chord {chord!r}")
    if key not in _UIA_NAMED_KEYS and len(key) != 1:
        raise ValueError(f"unknown key {key!r} in {chord!r}")
    keypart = "{" + _UIA_NAMED_KEYS[key] + "}" if key in _UIA_NAMED_KEYS else _uia_escape_text(key)
    return "".join("{" + _UIA_MODIFIERS[m] + "}" for m in mods) + keypart


def match_uia(element, spec):
    """Exact match on `automation_id`, `role`, `name`; full-match regex `name_re`; ancestors in `within`.

    `after` is handled by `select_matches`, not here."""
    if "automation_id" in spec and element.get("automation_id") != spec["automation_id"]:
        return False
    if "role" in spec and element.get("role") != spec["role"]:
        return False
    if "name" in spec and element.get("name") != spec["name"]:
        return False
    if "name_re" in spec and not re.fullmatch(spec["name_re"], element.get("name") or ""):
        return False
    within = spec.get("within")
    if within is not None:
        wanted = [within] if isinstance(within, str) else list(within)
        if not all(w in element.get("path", ()) for w in wanted):
            return False
    return True


def _uia_identity(element):
    return (element.get("role"), element.get("name"), element.get("automation_id"),
            tuple(element.get("path") or ()))


class UiaBackend:
    kind = "window"

    def __init__(self, exclude_pids=()):
        import uiautomation as auto

        self._auto = auto
        self._exclude = set(exclude_pids) | {os.getpid()}
        try:  # per-monitor DPI awareness so UIA rects, the cursor and mss agree
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass

    # -- read-only calls retry one transient COM error --
    def _retry(self, fn, *args):
        try:
            return fn(*args)
        except Exception as exc:
            if exc.args and exc.args[0] in _UIA_TRANSIENT_HRESULTS:
                time.sleep(0.5)
                return fn(*args)
            raise

    def _process_name(self, pid):
        try:
            import psutil

            return psutil.Process(pid).name()
        except Exception:
            return ""

    def _windows(self):
        for ctrl in self._auto.GetRootControl().GetChildren():
            if ctrl.ControlTypeName != "WindowControl":
                continue
            try:
                pid, handle = ctrl.ProcessId, ctrl.NativeWindowHandle
            except Exception:
                continue
            if handle and pid not in self._exclude:
                yield ctrl, pid, handle

    def roots(self):
        return self._retry(lambda: [
            {"id": str(h), "title": c.Name or "", "app": self._process_name(p), "url": None, "pid": p}
            for c, p, h in self._windows()
        ])

    def launch(self, target):
        before = {str(h) for _c, _p, h in self._windows()}
        args = ["--force-renderer-accessibility"] if os.path.basename(target).lower() in UIA_ELECTRON_APPS else []
        proc = subprocess.Popen([target, *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, close_fds=True)
        stem = os.path.splitext(os.path.basename(target))[0].lower()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            for ctrl, pid, handle in self._windows():
                title = ctrl.Name or ""
                if str(handle) not in before and (pid == proc.pid or stem in title.lower()):
                    return {"id": str(handle), "title": title, "app": self._process_name(pid), "url": None}
            time.sleep(0.2)
        proc.kill()
        raise RuntimeError(f"no window appeared for {target!r} within 20s")

    def _window(self, root_id):
        window = self._auto.ControlFromHandle(int(root_id))
        if window is None:
            raise RuntimeError(f"window {root_id} no longer exists")
        return window

    def _minimized(self, window):
        wp = window.GetPattern(self._auto.PatternId.WindowPattern)
        return wp is not None and wp.WindowVisualState == self._auto.WindowVisualState.Minimized

    def _walk(self, root_id):
        auto = self._auto
        window = self._window(root_id)
        if self._minimized(window):  # minimized windows expose ~nothing
            window.GetPattern(auto.PatternId.WindowPattern).SetWindowVisualState(auto.WindowVisualState.Normal)
            time.sleep(0.3)
        wr = window.BoundingRectangle
        elements, controls, ancestors = [], {}, {}
        for ctrl, level in auto.WalkControl(window, includeTop=True, maxDepth=UIA_MAX_DEPTH):
            if level == 0:
                continue
            if len(elements) >= UIA_MAX_NODES:
                break
            for stale in [d for d in ancestors if d >= level]:
                del ancestors[stale]
            path = [f"{self._role(ancestors[d])}:{ancestors[d].Name or ''}" for d in sorted(ancestors)]
            ancestors[level] = ctrl
            role = self._role(ctrl)
            try:
                secure = bool(ctrl.IsPassword)
            except Exception:
                secure = False
            try:
                r = ctrl.BoundingRectangle
                bbox = (r.left - wr.left, r.top - wr.top, r.right - wr.left, r.bottom - wr.top)
            except Exception:
                bbox = (0, 0, 0, 0)
            value = "[secure]" if secure else self._value(ctrl)
            index = len(elements)
            elements.append({"index": index, "role": role, "name": ctrl.Name or "",
                             "automation_id": ctrl.AutomationId or None, "bbox": bbox, "value": value,
                             "secure": secure, "interactive": role in UIA_INTERACTIVE_ROLES, "path": path})
            controls[index] = ctrl
        return elements, controls

    @staticmethod
    def _role(ctrl):
        name = ctrl.ControlTypeName
        return name[: -len("Control")] if name.endswith("Control") else name

    def _value(self, ctrl):
        vp = ctrl.GetPattern(self._auto.PatternId.ValuePattern)
        if vp is None:
            return None
        try:
            return vp.Value
        except Exception:
            return None

    def outline(self, root_id):
        return self._retry(lambda: self._walk(root_id)[0])

    def find(self, root_id, locator):
        kind, spec = next(iter(locator.items()))
        elements = self._retry(lambda: self._walk(root_id)[0])
        if kind == "uia":
            return select_matches(elements, spec, match_uia)
        if kind == "coords":
            x, y = spec["x"], spec["y"]
            return [e for e in elements if e["bbox"][0] <= x <= e["bbox"][2] and e["bbox"][1] <= y <= e["bbox"][3]]
        return []  # css/aria belong to the browser backend; ocr/image are not resolved

    def needs_lock(self, action):
        return action in _UIA_LOCK_ACTIONS

    def needs_lock_to_observe(self, root_id):
        return self._retry(lambda: self._minimized(self._window(root_id)))

    # -- real input gate --
    def _failsafe(self):
        class _Point(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        user32 = ctypes.windll.user32
        pt = _Point()
        user32.GetCursorPos(ctypes.byref(pt))
        w, h = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        if any(abs(pt.x - cx) <= 2 and abs(pt.y - cy) <= 2 for cx, cy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))):
            raise UiaFailsafe("cursor is in a screen corner; stopping")

    def _before_real_input(self, root_id):
        self._failsafe()
        self._window(root_id).SetActive()
        user32 = ctypes.windll.user32
        fg = user32.GetForegroundWindow()
        if fg != int(root_id) and user32.GetAncestor(fg, 3) != int(root_id):  # GA_ROOTOWNER
            raise UiaWrongElement("the target window is not in the foreground; refusing real input")

    def act(self, root_id, element, action, value=None):
        if self.needs_lock(action):
            self._failsafe()
        elements, controls = self._walk(root_id)
        ctrl = controls.get(element["index"])
        live = elements[element["index"]] if element["index"] < len(elements) else None
        if ctrl is None or live is None or _uia_identity(live) != _uia_identity(element):
            raise UiaWrongElement(f'the UI changed: {element.get("role")} {element.get("name")!r} moved')
        auto = self._auto
        if action == "click":
            for pattern, call in ((auto.PatternId.InvokePattern, "Invoke"), (auto.PatternId.TogglePattern, "Toggle"),
                                  (auto.PatternId.SelectionItemPattern, "Select")):
                p = ctrl.GetPattern(pattern)
                if p is not None:
                    getattr(p, call)()
                    return
            self._before_real_input(root_id)
            ctrl.Click()
        elif action in ("double_click", "right_click"):
            self._before_real_input(root_id)
            ctrl.DoubleClick() if action == "double_click" else ctrl.RightClick()
        elif action == "set_value":
            vp = ctrl.GetPattern(auto.PatternId.ValuePattern)
            if vp is None:
                raise RuntimeError("set_value needs a ValuePattern")
            vp.SetValue(value or "")
        elif action in ("type", "key"):
            keys = _uia_escape_text(value or "") if action == "type" else to_uia_keys(value)
            self._before_real_input(root_id)
            ctrl.SetFocus()
            self._before_real_input(root_id)
            ctrl.SendKeys(keys, interval=UIA_KEY_INTERVAL_S)
        elif action == "scroll":
            sp = ctrl.GetPattern(auto.PatternId.ScrollPattern)
            if sp is None:
                raise RuntimeError("scroll needs a ScrollPattern")
            amount = auto.ScrollAmount.SmallIncrement if (value or "down") == "down" else auto.ScrollAmount.SmallDecrement
            sp.Scroll(auto.ScrollAmount.NoAmount, amount)
        elif action == "select":
            sip = ctrl.GetPattern(auto.PatternId.SelectionItemPattern)
            if sip is None:
                raise RuntimeError("select needs a SelectionItemPattern")
            sip.Select()
        elif action == "focus":
            ctrl.SetFocus()
        elif action == "close_window":
            target = ctrl
            while target is not None and target.ControlTypeName != "WindowControl":
                target = target.GetParentControl()
            wp = target.GetPattern(auto.PatternId.WindowPattern) if target is not None else None
            if wp is None:
                raise RuntimeError("close_window found no closable window")
            wp.Close()
        else:
            raise RuntimeError(f"action {action!r} is not supported on the desktop")

    def close_root(self, root_id):
        wp = self._window(root_id).GetPattern(self._auto.PatternId.WindowPattern)
        if wp is None:
            raise RuntimeError("the window has no WindowPattern")
        wp.Close()

    def screenshot(self, root_id):
        import mss
        from PIL import Image

        r = self._window(root_id).BoundingRectangle
        box = {"left": r.left, "top": r.top, "width": max(1, r.right - r.left), "height": max(1, r.bottom - r.top)}
        with mss.mss() as sct:
            shot = sct.grab(box)
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def close(self):
        pass
