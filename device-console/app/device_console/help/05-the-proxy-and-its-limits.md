# The proxy and its limits

Home Assistant is normally served over HTTPS, while most devices speak plain HTTP on the LAN. Browsers block that mixed content inside an HTTPS page. So, in add-on mode, every device is proxied through the add-on under `/device/<id>/` (behind the ingress prefix).

## What the proxy does

* Forwards requests and streams large or long-lived responses.
* Forwards WebSocket upgrades (WLED and ESPHome use them for live state).
* Rewrites root-relative URLs in HTML and CSS, quoted paths in JavaScript, redirects and cookie paths.
* Injects a small script that fixes `fetch`, `XMLHttpRequest`, `WebSocket`, `EventSource` and `history` URLs created at runtime.
* Removes `X-Frame-Options` and the `frame-ancestors` part of `Content-Security-Policy`, and removes `integrity` attributes that rewriting would break.
* Adds HTTP basic credentials when configured.
* Does not verify certificates of `https` devices, because LAN devices use self-signed certificates.

## Limits

* Rewriting is best effort. A page that builds URLs in unusual ways, for example from a hard-coded absolute address or a Service Worker, may not work.
* Only devices already in your tree can be reached through the proxy.
* Cookies are not shared between devices or with Home Assistant.
* WebSocket and streaming pages stop when the add-on stops.
* Compressed responses are requested uncompressed so they can be rewritten, which uses a little more bandwidth.
* Firmware uploads up to 64 MiB are accepted.
* Only tested end to end with WLED in version 0.1. Tasmota, ESPHome and Shelly use the same proxy but have had less testing.

## Fallback

If a device still fails to render, choose **Open in new tab** in the toolbar. That opens the proxied page in its own tab. If that fails too, open the device directly at its own address.

## Desktop mode

The desktop app loads devices directly. There is no mixed-content problem and no proxy.
