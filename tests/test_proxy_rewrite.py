from device_console.core import proxy_rewrite as pr

PREFIX = "/api/hassio_ingress/TOKEN/device/abc"
ORIGIN = "http://10.0.0.5"


def test_html_attributes_rewritten():
    html = '<html><head></head><body><a href="/settings">s</a><script src="/index.js" integrity="sha256-x"></script>' \
        '<img src="//cdn.example/x.png"><a href="http://10.0.0.5/abs">abs</a><a href="rel.html">r</a></body></html>'
    out = pr.rewrite_html(html, PREFIX, ORIGIN)
    assert 'href="' + PREFIX + '/settings"' in out
    assert 'src="' + PREFIX + '/index.js"' in out
    assert "integrity" not in out
    assert 'src="//cdn.example/x.png"' in out
    assert 'href="' + PREFIX + '/abs"' in out
    assert 'href="rel.html"' in out


def test_no_double_prefix():
    html = '<head></head><a href="' + PREFIX + '/x">x</a>'
    assert pr.rewrite_html(html, PREFIX, ORIGIN).count(PREFIX + "/x") == 1


def test_shim_injected_once_after_head():
    out = pr.rewrite_html("<html><head><title>t</title></head></html>", PREFIX, ORIGIN)
    assert out.count(pr.SHIM_MARKER) == 1
    assert out.index(pr.SHIM_MARKER) < out.index("<title>")
    assert pr.rewrite_html(out, PREFIX, ORIGIN).count(pr.SHIM_MARKER) == 1


def test_shim_injected_without_head():
    assert pr.rewrite_html("<p>hi</p>", PREFIX, ORIGIN).startswith("<script")


def test_css():
    css = "a{background:url(/img/a.png)} b{background:url('/b.png')} @import '/c.css'; i{background:url(//x/y.png)}"
    out = pr.rewrite_css(css, PREFIX)
    assert "url(" + PREFIX + "/img/a.png)" in out
    assert "url('" + PREFIX + "/b.png')" in out
    assert "@import '" + PREFIX + "/c.css'" in out
    assert "url(//x/y.png)" in out


def test_js_strings():
    js = 'fetch("/json/si"); var a = "/"; var b = "text/html"; var c = \'/presets.json\'; var d = "//host/x";'
    out = pr.rewrite_js(js, PREFIX)
    assert '"' + PREFIX + '/json/si"' in out
    assert 'var a = "/"' in out
    assert '"text/html"' in out
    assert "'" + PREFIX + "/presets.json'" in out
    assert '"//host/x"' in out


def test_location():
    assert pr.rewrite_location("/x", PREFIX, ORIGIN) == PREFIX + "/x"
    assert pr.rewrite_location("http://10.0.0.5/y?q=1", PREFIX, ORIGIN) == PREFIX + "/y?q=1"
    assert pr.rewrite_location("http://other.example/z", PREFIX, ORIGIN) == "http://other.example/z"
    assert pr.rewrite_location("http://10.0.0.5", PREFIX, ORIGIN) == PREFIX + "/"


def test_set_cookie():
    out = pr.rewrite_set_cookie("sid=1; Path=/; Domain=10.0.0.5; HttpOnly", PREFIX)
    assert "Domain" not in out
    assert "Path=" + PREFIX + "/" in out
    assert "HttpOnly" in out
    assert pr.rewrite_set_cookie("sid=1", PREFIX).endswith("Path=" + PREFIX + "/")


def test_frame_headers_removed():
    headers = [
        ("X-Frame-Options", "DENY"),
        ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'"),
        ("Content-Security-Policy", "frame-ancestors 'none'"),
        ("Content-Type", "text/html"),
        ("Content-Length", "10"),
        ("Transfer-Encoding", "chunked"),
        ("Location", "/next"),
    ]
    out = dict(pr.transform_response_headers(headers, PREFIX, ORIGIN, body_rewritten=True))
    assert "X-Frame-Options" not in out
    assert out["Content-Security-Policy"] == "default-src 'self'"
    assert "Content-Length" not in out
    assert "Transfer-Encoding" not in out
    assert out["Location"] == PREFIX + "/next"
    kept = dict(pr.transform_response_headers(headers, PREFIX, ORIGIN, body_rewritten=False))
    assert kept["Content-Length"] == "10"


def test_kind_of():
    assert pr.kind_of("text/html; charset=utf-8") == "html"
    assert pr.kind_of("text/css") == "css"
    assert pr.kind_of("application/javascript") == "js"
    assert pr.kind_of("image/png") == "other"


def test_upstream_headers():
    out = dict(
        pr.build_upstream_headers(
            [("Host", "ha.local"), ("Cookie", "a=b"), ("X-Ingress-Path", "/x"), ("Origin", "https://ha.local")],
            ORIGIN,
            "10.0.0.5",
        )
    )
    assert out["Host"] == "10.0.0.5"
    assert out["Origin"] == ORIGIN
    assert out["Cookie"] == "a=b"
    assert "X-Ingress-Path" not in out
