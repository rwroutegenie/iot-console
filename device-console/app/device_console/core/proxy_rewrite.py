"""Pure functions that make a device page work under a proxy path prefix.

Nothing here does I/O, so it is easy to test. The add-on server calls these
for every proxied response.

Limits: URL rewriting is regex based and best effort. A script that builds
URLs in unusual ways is only covered by the injected runtime shim.
"""

from __future__ import annotations

import functools
import json
import re
from typing import Iterable, List, Pattern, Tuple

SHIM_MARKER = "data-device-console-shim"

HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailer",
        "trailers",
        "transfer-encoding",
        "upgrade",
    }
)

REWRITABLE_TYPES = (
    "text/html",
    "application/xhtml+xml",
    "text/css",
    "text/javascript",
    "application/javascript",
    "application/x-javascript",
    "application/ecmascript",
    "text/ecmascript",
)


def join_prefix(prefix: str, path: str) -> str:
    """Put prefix in front of a root-relative path, once."""
    if path == prefix or path.startswith(prefix + "/"):
        return path
    return prefix + path


def kind_of(content_type: str) -> str:
    """Classify a Content-Type as html, css, js or other."""
    base = content_type.split(";")[0].strip().lower()
    if base in ("text/html", "application/xhtml+xml"):
        return "html"
    if base == "text/css":
        return "css"
    if base in REWRITABLE_TYPES:
        return "js"
    return "other"


@functools.lru_cache(maxsize=64)
def _html_attr_pattern(origin: str) -> Pattern[str]:
    names = r"(?:href|src|action|formaction|poster|data-src)"
    return re.compile(
        r"(?P<head>\b" + names + r"\s*=\s*)(?P<q>[\"'])"
        r"(?P<url>(?:" + re.escape(origin) + r")?/(?!/)[^\"']*)(?P=q)",
        re.IGNORECASE,
    )


_INTEGRITY = re.compile(r"""\s+integrity\s*=\s*(["'])[^"']*\1""", re.IGNORECASE)
_CSS_URL = re.compile(r"""(url\(\s*["']?)(/(?!/)[^)"']*)""", re.IGNORECASE)
_CSS_IMPORT = re.compile(r"""(@import\s+["'])(/(?!/)[^"']*)""", re.IGNORECASE)
_JS_STRING = re.compile(r"""(?P<q>["'])(?P<p>/(?!/)[A-Za-z0-9_][A-Za-z0-9_.\-/]*(?:\?[A-Za-z0-9_=&.%\-]*)?)(?P=q)""")
_HEAD_OPEN = re.compile(r"<head(\s[^>]*)?>", re.IGNORECASE)
_HTML_OPEN = re.compile(r"<html(\s[^>]*)?>", re.IGNORECASE)


def rewrite_css(text: str, prefix: str) -> str:
    def url_repl(match: "re.Match[str]") -> str:
        return match.group(1) + join_prefix(prefix, match.group(2))

    text = _CSS_URL.sub(url_repl, text)
    return _CSS_IMPORT.sub(url_repl, text)


def rewrite_js(text: str, prefix: str) -> str:
    """Prefix quoted root-relative paths such as "/json/state"."""

    def repl(match: "re.Match[str]") -> str:
        quote = match.group("q")
        return quote + join_prefix(prefix, match.group("p")) + quote

    return _JS_STRING.sub(repl, text)


def build_shim(prefix: str) -> str:
    """Script that fixes URLs created at runtime (fetch, XHR, WebSocket...)."""
    script = _SHIM_TEMPLATE.replace("__PREFIX__", json.dumps(prefix))
    return "<script " + SHIM_MARKER + ">" + script + "</script>"


def rewrite_html(text: str, prefix: str, origin: str) -> str:
    pattern = _html_attr_pattern(origin)

    def attr_repl(match: "re.Match[str]") -> str:
        url = match.group("url")
        if url.startswith(origin):
            url = url[len(origin) :]
        quote = match.group("q")
        return match.group("head") + quote + join_prefix(prefix, url) + quote

    text = _INTEGRITY.sub("", text)
    text = pattern.sub(attr_repl, text)
    text = rewrite_css(text, prefix)
    if SHIM_MARKER in text:
        return text
    shim = build_shim(prefix)
    head = _HEAD_OPEN.search(text)
    if head is not None:
        return text[: head.end()] + shim + text[head.end() :]
    html = _HTML_OPEN.search(text)
    if html is not None:
        return text[: html.end()] + shim + text[html.end() :]
    return shim + text


def rewrite_body(text: str, kind: str, prefix: str, origin: str) -> str:
    if kind == "html":
        return rewrite_html(text, prefix, origin)
    if kind == "css":
        return rewrite_css(text, prefix)
    if kind == "js":
        return rewrite_js(text, prefix)
    return text


def rewrite_location(location: str, prefix: str, origin: str) -> str:
    if location.startswith(origin):
        location = location[len(origin) :] or "/"
    if location.startswith("/") and not location.startswith("//"):
        return join_prefix(prefix, location)
    return location


def rewrite_set_cookie(value: str, prefix: str) -> str:
    """Scope a device cookie to the proxy prefix and drop its Domain."""
    parts = [part.strip() for part in value.split(";")]
    kept: List[str] = [parts[0]]
    has_path = False
    for part in parts[1:]:
        lower = part.lower()
        if lower.startswith("domain="):
            continue
        if lower.startswith("path="):
            has_path = True
            kept.append("Path=" + join_prefix(prefix, part[5:] or "/"))
            continue
        if part:
            kept.append(part)
    if not has_path:
        kept.append("Path=" + prefix + "/")
    return "; ".join(kept)


def strip_frame_ancestors(policy: str) -> str:
    """Remove the frame-ancestors directive from a CSP header value."""
    kept = [
        directive.strip()
        for directive in policy.split(";")
        if directive.strip() and not directive.strip().lower().startswith("frame-ancestors")
    ]
    return "; ".join(kept)


def transform_response_headers(
    headers: Iterable[Tuple[str, str]],
    prefix: str,
    origin: str,
    body_rewritten: bool,
) -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    for name, value in headers:
        lower = name.lower()
        if lower in HOP_BY_HOP or lower == "x-frame-options":
            continue
        if body_rewritten and lower in ("content-length", "content-encoding", "etag", "content-md5"):
            continue
        if lower == "content-security-policy" or lower == "content-security-policy-report-only":
            cleaned = strip_frame_ancestors(value)
            if cleaned and lower == "content-security-policy":
                out.append((name, cleaned))
            continue
        if lower == "location":
            out.append((name, rewrite_location(value, prefix, origin)))
            continue
        if lower == "set-cookie":
            out.append((name, rewrite_set_cookie(value, prefix)))
            continue
        out.append((name, value))
    return out


def build_upstream_headers(
    headers: Iterable[Tuple[str, str]],
    origin: str,
    netloc: str,
) -> List[Tuple[str, str]]:
    """Headers to send to the device for a browser request."""
    out: List[Tuple[str, str]] = []
    for name, value in headers:
        lower = name.lower()
        if lower in HOP_BY_HOP:
            continue
        if lower in ("host", "accept-encoding", "origin", "referer", "content-length"):
            continue
        if lower.startswith("sec-websocket-") or lower.startswith("x-ingress") or lower.startswith("x-hass"):
            continue
        if lower in ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip"):
            continue
        out.append((name, value))
    out.append(("Host", netloc))
    out.append(("Accept-Encoding", "identity"))
    out.append(("Origin", origin))
    out.append(("Referer", origin + "/"))
    return out


_SHIM_TEMPLATE = r"""
(function () {
  var P = __PREFIX__;
  function has(p) { return p === P || p.indexOf(P + '/') === 0; }
  function fix(u) {
    if (typeof u !== 'string') { return u; }
    if (u.charAt(0) === '/' && u.charAt(1) !== '/') { return has(u) ? u : P + u; }
    var m = /^(https?|wss?):\/\/([^\/?#]+)(.*)$/i.exec(u);
    if (m && m[2] === location.host) {
      var rest = m[3] || '/';
      if (rest.charAt(0) !== '/') { rest = '/' + rest; }
      return m[1] + '://' + m[2] + (has(rest) ? rest : P + rest);
    }
    return u;
  }
  if (window.fetch) {
    var f = window.fetch;
    window.fetch = function (input, init) {
      return f.call(this, typeof input === 'string' ? fix(input) : input, init);
    };
  }
  var xo = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (method, url) {
    var args = Array.prototype.slice.call(arguments);
    args[1] = fix(String(url));
    return xo.apply(this, args);
  };
  if (window.WebSocket) {
    var WS = window.WebSocket;
    var W = function (url, protocols) {
      return protocols === undefined ? new WS(fix(String(url))) : new WS(fix(String(url)), protocols);
    };
    W.prototype = WS.prototype;
    W.CONNECTING = WS.CONNECTING; W.OPEN = WS.OPEN; W.CLOSING = WS.CLOSING; W.CLOSED = WS.CLOSED;
    window.WebSocket = W;
  }
  if (window.EventSource) {
    var ES = window.EventSource;
    var E = function (url, conf) { return new ES(fix(String(url)), conf); };
    E.prototype = ES.prototype;
    window.EventSource = E;
  }
  ['pushState', 'replaceState'].forEach(function (name) {
    var orig = history[name];
    history[name] = function (state, title, url) {
      return orig.call(this, state, title, typeof url === 'string' ? fix(url) : url);
    };
  });
  var wo = window.open;
  window.open = function (url) {
    var args = Array.prototype.slice.call(arguments);
    if (typeof url === 'string') { args[0] = fix(url); }
    return wo.apply(this, args);
  };
})();
"""
