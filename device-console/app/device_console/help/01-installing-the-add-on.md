# Installing the add-on

Device Web Console installs from a GitHub repository added to Home Assistant as a custom add-on repository.

1. In Home Assistant open **Settings → Add-ons → Add-on Store**.
2. Click the **⋮** menu (top right) and choose **Repositories**.
3. Paste the repository URL (for example `https://github.com/rwroutegenie/device-console`) and click **Add**, then **Close**.
4. Reload the store page. **Device Web Console** appears under the new repository.
5. Open it, click **Install**, then **Start**. Enable **Start on boot**.
6. Enable **Show in sidebar**. The console opens inside Home Assistant through ingress.

The add-on runs as a supervised service. The container has a Docker health check on its `/health` endpoint, and s6 restarts the service if it exits. (Home Assistant's own `watchdog` option is obsolete, so it is not used.) Supported architectures are amd64 and aarch64; Home Assistant dropped armv7 in 2025.12.

## Add-on options

| Option | Meaning |
| --- | --- |
| `log_level` | `debug`, `info`, `warning` or `error`. |
| `log_file` | Optional file path for JSON log lines with rotation. Empty means the add-on log only. |
| `proxy_timeout` | Seconds to wait for a device before the proxy gives up (5 to 300). |
| `default_username` / `default_password` | Credentials for devices that have no entry of their own. |
| `device_credentials` | List of `name`, `username`, `password`. A device uses the entry whose name equals its **credentials reference**. |
| `discovery` | Reserved for mDNS discovery. Not implemented in version 0.1. |

Passwords live in the add-on options managed by Home Assistant. They are never written to the device database.
