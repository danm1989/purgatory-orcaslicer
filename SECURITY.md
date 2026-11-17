# Security

The printer link stores its host and access code or API key in `printer_link.json` in Purgatory's data folder, in plain text. Keep that file private and never share it.

Purgatory only reads from your printer on your local network. It doesn't send commands or contact any other server.

If you find a security issue, please don't open a public issue. Use GitHub's **Report a vulnerability** button on the Security tab of this repository instead.
