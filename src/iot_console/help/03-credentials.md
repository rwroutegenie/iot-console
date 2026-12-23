# Credentials

Many devices protect their web UI with HTTP basic authentication. The console can answer that prompt for you.

Credentials are encrypted at rest. On first start you choose a **vault passphrase**. A key is derived from it with PBKDF2-HMAC-SHA256 (600,000 iterations) and every entry is encrypted with Fernet (AES-128-CBC with HMAC). Only the encrypted vault file is written to disk. If you forget the passphrase the stored passwords cannot be recovered; delete `vault.json` and enter them again.

Choosing **Continue without vault** disables stored credentials. The browser then asks for a user name and password when a device requires one.

Set per-device credentials in the device dialog. **Settings** holds default credentials for devices without their own.

## Limits

Only HTTP basic authentication is supported. Devices that use a login form keep their own session cookie in the browser.
