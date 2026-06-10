# Screenshots

| File | View |
|------|------|
| `ui_nowplaying.png`   | Main control center (RT touchscreen) — Now Playing |
| `main_downloads2.png` | Main control center — Downloads + Hotspot/Online toggle |
| `ui_settings.png`     | Main control center — Settings & status |
| `remote_phone.png`    | The phone remote **web app** (iPhone 5s size) |

- **Main UI** (`main-ui/`) runs on the RT's screen and has everything: library,
  downloads, the single-radio network toggle, source switching.
- **Remote** (`remote-ui/`) is served by the RT at `/remote/`. On each iPhone:
  Safari → that URL → **Add to Home Screen**. No Mac, no App Store.
