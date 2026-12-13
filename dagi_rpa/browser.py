"""dagi_rpa browser backend (Firefox via geckodriver + Selenium).

Ported from rpa/drivers/browser.py. The page outline is computed by the embedded copy of
rpa/drivers/outline.js, not by WebDriver's computed roles (they are empty for date and
password inputs). Each walk tags elements with `data-dagi-i`. `act` re-walks the page and
refuses (raises) unless the live element is still the same role, name and id.
"""

import io
import os
import pathlib
import re
import sys
import tempfile
from urllib.parse import urlsplit

from dagi_rpa.core import select_matches

_BR_NAMED_KEYS = (
    "enter", "tab", "escape", "esc", "backspace", "delete", "insert", "space", "home", "end",
    "pageup", "pagedown", "up", "down", "left", "right", *[f"f{n}" for n in range(1, 13)],
)
_BR_SELENIUM_KEY = {"esc": "ESCAPE", "escape": "ESCAPE", "pageup": "PAGE_UP", "pagedown": "PAGE_DOWN",
                    "up": "ARROW_UP", "down": "ARROW_DOWN", "left": "ARROW_LEFT", "right": "ARROW_RIGHT"}
_BR_MODIFIERS = {"ctrl": "CONTROL", "shift": "SHIFT", "alt": "ALT", "win": "META"}


class BrowserWrongElement(Exception):
    """The page changed between finding an element and acting on it (raised before any input)."""

    dagi_not_sent = True


def to_element(node):
    """outline.js node -> element dict (automation_id is a ready CSS token)."""
    if node.get("id"):
        automation_id = f'#{node["id"]}'
    elif node.get("testid"):
        automation_id = f'[data-testid="{node["testid"]}"]'
    else:
        automation_id = None
    secure = bool(node.get("secure"))
    return {"index": node["i"], "role": node.get("role") or "", "name": node.get("name") or "",
            "automation_id": automation_id, "bbox": tuple(int(v) for v in node["bbox"]),
            "value": "[secure]" if secure else node.get("value"), "secure": secure,
            "interactive": bool(node.get("interactive")), "path": list(node.get("path") or ())}


def match_aria(element, spec):
    """Role (case-insensitive) + exact name or full-match `name_re`, with optional ancestor `within`.

    `after` is handled by `select_matches`, not here."""
    if spec.get("role") is not None and element["role"].lower() != spec["role"].lower():
        return False
    if "name" in spec and element["name"] != spec["name"]:
        return False
    if "name_re" in spec and not re.fullmatch(spec["name_re"], element["name"] or ""):
        return False
    within = spec.get("within")
    if within:
        wanted = [within] if isinstance(within, str) else list(within)
        if not all(w in element["path"] for w in wanted):
            return False
    return True


def _br_parse_chord(chord):
    parts = [p.strip() for p in (chord or "").strip().lower().split("+")]
    *mods, key = parts
    if not key or any(m not in _BR_MODIFIERS for m in mods):
        raise ValueError(f"bad key chord {chord!r}")
    if key not in _BR_NAMED_KEYS and len(key) != 1:
        raise ValueError(f"unknown key {key!r} in {chord!r}")
    return mods, key


class BrowserBackend:
    kind = "browser"

    def __init__(self, *, profile_dir=None, firefox=None, geckodriver=None, headless=False):
        """Defaults: binaries from the running conda env if present, else Selenium Manager;
        profile from `DAGI_RPA_FIREFOX_PROFILE`, else a fresh temporary one."""
        prefix = pathlib.Path(sys.prefix)
        self._firefox = firefox or next((str(p) for p in (prefix / "Library" / "bin" / "firefox.exe",
                                                          prefix / "bin" / "firefox") if p.exists()), None)
        self._gecko = geckodriver or next((str(p) for p in (prefix / "Scripts" / "geckodriver.exe",
                                                            prefix / "bin" / "geckodriver") if p.exists()), None)
        self._profile = profile_dir or os.environ.get("DAGI_RPA_FIREFOX_PROFILE")
        self._headless = headless
        self._driver = None

    def _wd(self):
        if self._driver is None:
            from selenium import webdriver
            from selenium.webdriver.firefox.options import Options
            from selenium.webdriver.firefox.service import Service

            options = Options()
            if self._firefox:
                options.binary_location = self._firefox
            profile = self._profile or tempfile.mkdtemp(prefix="dagi-rpa-ff-")
            options.add_argument("-profile")
            options.add_argument(str(profile))
            if self._headless:
                options.add_argument("-headless")
            service = Service(self._gecko) if self._gecko else Service()
            self._driver = webdriver.Firefox(options=options, service=service)
        return self._driver

    @staticmethod
    def _origin(url):
        p = urlsplit(url or "")
        return f"{p.scheme}://{p.netloc}" if p.netloc else (url or "")

    def _switch(self, root_id):
        wd = self._wd()
        if wd.current_window_handle != root_id:
            wd.switch_to.window(root_id)
        return wd

    def roots(self):
        wd = self._wd()
        current, out = wd.current_window_handle, []
        for handle in wd.window_handles:
            wd.switch_to.window(handle)
            out.append({"id": handle, "title": wd.title, "url": wd.current_url, "app": self._origin(wd.current_url)})
        if current in wd.window_handles:
            wd.switch_to.window(current)
        return out

    def launch(self, target):
        wd = self._wd()
        if not (len(wd.window_handles) == 1 and wd.current_url == "about:blank"):
            wd.switch_to.new_window("tab")
        wd.get(target)
        return {"id": wd.current_window_handle, "title": wd.title, "url": wd.current_url,
                "app": self._origin(wd.current_url)}

    def outline(self, root_id):
        return [to_element(n) for n in self._switch(root_id).execute_script(_DAGI_OUTLINE_JS)]

    def find(self, root_id, locator):
        from selenium.webdriver.common.by import By

        kind, spec = next(iter(locator.items()))
        if kind not in ("css", "aria", "coords"):
            return []
        elements = self.outline(root_id)  # refresh the data-dagi-i tags first
        if kind == "aria":
            return select_matches(elements, spec, match_aria)
        if kind == "coords":
            x, y = spec["x"], spec["y"]
            return [e for e in elements if e["bbox"][0] <= x <= e["bbox"][2] and e["bbox"][1] <= y <= e["bbox"][3]]
        by_index = {e["index"]: e for e in elements}
        found = []
        for we in self._driver.find_elements(By.CSS_SELECTOR, spec):
            tag = we.get_attribute("data-dagi-i")
            if tag is not None and int(tag) in by_index:
                found.append(by_index[int(tag)])
        return found

    def needs_lock(self, action):
        return False  # WebDriver input never touches the real mouse/keyboard

    def needs_lock_to_observe(self, root_id):
        return False

    def _webelement(self, root_id, element):
        from selenium.webdriver.common.by import By

        live = {e["index"]: e for e in self.outline(root_id)}
        matches = self._driver.find_elements(By.CSS_SELECTOR, f'[data-dagi-i="{element["index"]}"]')
        current = live.get(element["index"])
        if len(matches) != 1 or current is None or (current["role"], current["name"], current["automation_id"]) != (
                element["role"], element["name"], element["automation_id"]):
            raise BrowserWrongElement(f'the page changed: {element["role"]} {element["name"]!r} moved')
        return matches[0]

    def act(self, root_id, element, action, value=None):
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import Select

        if action == "close_window":
            return self.close_root(root_id)
        we = self._webelement(root_id, element)
        wd = self._driver
        if action == "click":
            we.click()
        elif action == "double_click":
            ActionChains(wd).double_click(we).perform()
        elif action == "right_click":
            ActionChains(wd).context_click(we).perform()
        elif action == "set_value":
            we.clear()
            if value is not None:
                we.send_keys(value)
        elif action == "type":
            we.send_keys(value or "")
        elif action == "key":
            mods, key = _br_parse_chord(value)
            name = _BR_SELENIUM_KEY.get(key, key.upper())
            keyval = getattr(Keys, name) if key in _BR_NAMED_KEYS else key
            if not mods:
                we.send_keys(keyval)
            else:
                chain = ActionChains(wd).click(we)
                for m in mods:
                    chain = chain.key_down(getattr(Keys, _BR_MODIFIERS[m]))
                chain = chain.send_keys(keyval)
                for m in reversed(mods):
                    chain = chain.key_up(getattr(Keys, _BR_MODIFIERS[m]))
                chain.perform()
        elif action == "scroll":
            wd.execute_script("arguments[0].scrollIntoView();", we)
        elif action == "select":
            Select(we).select_by_visible_text(value)
        elif action == "upload":
            we.send_keys(value)
        elif action == "focus":
            wd.execute_script("arguments[0].focus();", we)
        else:
            raise RuntimeError(f"action {action!r} is not supported in the browser")

    def close_root(self, root_id):
        wd = self._switch(root_id)
        wd.close()
        try:
            remaining = wd.window_handles
        except Exception:
            remaining = []
        if remaining:
            wd.switch_to.window(remaining[0])
        else:
            self.close()

    def screenshot(self, root_id):
        from PIL import Image

        return Image.open(io.BytesIO(self._switch(root_id).get_screenshot_as_png()))

    def close(self):
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:
                pass
            finally:
                self._driver = None


# Copy of rpa/drivers/outline.js (Selenium wraps it in a function body; it ends in `return out;`).
_DAGI_OUTLINE_JS = r'''
// rpa/drivers/outline.js — dagi's own page outline, injected via execute_script.
//
// Returns a flat array of {i, role, name, id, testid, value, bbox, secure,
// interactive, path}. Firefox's WebDriver-computed aria_role/accessible_name
// are empty for date/password inputs, so this walk computes its own role and
// name instead of relying on the browser's accessibility tree (S0 finding).
//
// bbox is [left, top, right, bottom], viewport-relative (same frame the
// browser driver's bbox matching and click-by-coords use).
//
// Side effect: every element included in the output is tagged with
// data-dagi-i="<i>" so the driver can map a WebElement (from find_element(s))
// or a freshly re-run outline back to the exact Element this script produced
// at index i, without relying on bbox/role re-matching (which breaks on
// duplicate elements, e.g. two identical "OK" buttons).
//
// Selenium's execute_script wraps this whole file's text in its own function
// body, so a top-level `return out;` (no IIFE) is what hands the array back.
var IMPLICIT = {
  A: "link", BUTTON: "button", SELECT: "combobox", TEXTAREA: "textbox",
  H1: "heading", H2: "heading", H3: "heading", NAV: "navigation",
  FORM: "form", OPTION: "option", IMG: "img",
};
var INTERACTIVE_ROLES = {
  link: 1, button: 1, textbox: 1, password: 1, file: 1, date: 1,
  combobox: 1, checkbox: 1, radio: 1, option: 1,
};

function dagiRole(el) {
  var r = el.getAttribute("role");
  if (r) return r;
  if (el.tagName === "INPUT") {
    var t = el.type || "text";
    return (
      { checkbox: "checkbox", radio: "radio", button: "button", submit: "button",
        file: "file", password: "password", date: "date" }[t] || "textbox"
    );
  }
  return IMPLICIT[el.tagName] || null;
}

function dagiFileInputName(el) {
  // S0 gap: plain <input type=file> gets no accessible name from the generic
  // rules below (no innerText, no useful attrs) — fall back through
  // aria-label -> associated <label> -> name attr -> "Browse…".
  var a = el.getAttribute("aria-label");
  if (a) return a;
  if (el.id) {
    var l = document.querySelector('label[for="' + el.id + '"]');
    if (l) return l.innerText.trim();
  }
  var pl = el.closest("label");
  if (pl && pl !== el) return pl.innerText.trim();
  if (el.name) return el.name;
  return "Browse…";
}

function dagiName(el) {
  if (el.tagName === "INPUT" && el.type === "file") return dagiFileInputName(el);
  var a = el.getAttribute("aria-label");
  if (a) return a;
  var lb = el.getAttribute("aria-labelledby");
  if (lb) {
    return lb
      .split(" ")
      .map(function (id) {
        var t = document.getElementById(id);
        return t ? t.innerText : "";
      })
      .join(" ")
      .trim();
  }
  if (el.id) {
    var l = document.querySelector('label[for="' + el.id + '"]');
    if (l) return l.innerText.trim();
  }
  var pl = el.closest("label");
  if (pl && pl !== el) return pl.innerText.trim();
  if (["BUTTON", "A", "H1", "H2", "H3", "OPTION"].indexOf(el.tagName) !== -1) {
    return el.innerText.trim();
  }
  return (
    el.getAttribute("title") ||
    el.getAttribute("alt") ||
    el.getAttribute("placeholder") ||
    ""
  );
}

function dagiAncestorPath(el) {
  var parts = [];
  var node = el.parentElement;
  while (node) {
    var r = dagiRole(node);
    if (r) parts.push(r + ":" + dagiName(node));
    node = node.parentElement;
  }
  parts.reverse();
  return parts;
}

var out = [];
var i = 0;
var all = document.querySelectorAll("*");
for (var idx = 0; idx < all.length; idx++) {
  var el = all[idx];
  var r = dagiRole(el);
  if (!r) continue;
  var b = el.getBoundingClientRect();
  var cs = getComputedStyle(el);
  if (cs.visibility === "hidden" || cs.display === "none") continue;
  // Not checked (v1): aria-hidden="true"; ancestors with display:none are caught by zero size.
  if (b.width === 0 && b.height === 0 && r !== "file") continue;

  var secure = el.type === "password";
  var hasChildElements = r === "button" || r === "link" ? false : el.children && el.children.length > 0;
  var interactive = !!INTERACTIVE_ROLES[r] && !hasChildElements;

  var elemIndex = i++;
  el.setAttribute("data-dagi-i", String(elemIndex));
  out.push({
    i: elemIndex,
    role: r,
    name: dagiName(el).slice(0, 60),
    id: el.id || null,
    testid: el.dataset ? el.dataset.testid || null : null,
    value: secure
      ? "[secure]"
      : el.value !== undefined && el.tagName !== "BUTTON"
      ? String(el.value).slice(0, 40)
      : null,
    bbox: [Math.round(b.left), Math.round(b.top), Math.round(b.right), Math.round(b.bottom)],
    secure: secure,
    interactive: interactive,
    path: dagiAncestorPath(el),
  });
}
return out;
'''
