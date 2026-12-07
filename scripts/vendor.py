"""Download the front-end libraries into web/vendor/ so the demo runs offline. index.html falls back to these copies."""
import urllib.request
from pathlib import Path

VENDOR = Path(__file__).resolve().parent.parent / "web" / "vendor"
LIBS = {
    "tailwind.js": "https://cdn.tailwindcss.com/3.4.5",
    "echarts.min.js": "https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js",
    "alpine.min.js": "https://cdn.jsdelivr.net/npm/alpinejs@3.14.1/dist/cdn.min.js",
}

if __name__ == "__main__":
    VENDOR.mkdir(parents=True, exist_ok=True)
    for name, url in LIBS.items():
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (crucible-vendor)"}), timeout=30).read()
        (VENDOR / name).write_bytes(data)
        print(f"{name:16} {len(data) / 1024:7.0f} KB  <- {url}")
