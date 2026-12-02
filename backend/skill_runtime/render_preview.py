"""Offline Chrome rendering of PPTX-derived preview SVGs; no model-generated HTML."""
import base64
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image
from ..artifact_preview import preview_slide


def chrome_path():
    configured = os.getenv("SLIDE_PREVIEW_BROWSER", "")
    candidates = [configured, shutil.which("google-chrome"), shutil.which("chromium"),
                  shutil.which("chromium-browser"),
                  "C:/Program Files/Google/Chrome/Application/chrome.exe",
                  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"]
    return next((str(p) for p in candidates if p and Path(p).is_file()), None)


def render_pages(path, pages):
    browser = chrome_path()
    if not browser:
        raise RuntimeError("课件画面渲染需要安装 Chrome/Chromium/Edge")
    images = []
    with TemporaryDirectory(prefix="science-preview-") as directory:
        temp = Path(directory)
        for number in pages:
            svg, _ = preview_slide(path, number)
            html = temp / "slide.html"
            png = temp / "slide.png"
            # SVG is reconstructed from our PPTX exporter, never executable model output.
            html.write_text(
                '<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" '
                'content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
                '<style>html,body{margin:0;width:1600px;height:900px;overflow:hidden}svg{position:absolute;top:0;left:0;display:block;width:1600px;height:900px}</style>'
                + "</head><body>" + svg + "</body></html>", encoding="utf-8")
            png.unlink(missing_ok=True)
            # Docker already isolates this offline, CSP-restricted document renderer.
            container_flags = ["--no-sandbox"] if os.getenv("SLIDE_PREVIEW_NO_SANDBOX", "").lower() in {"1", "true"} else []
            subprocess.run([browser, *container_flags, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
                            "--disable-extensions", "--force-device-scale-factor=1", "--window-size=1600,1000",
                            "--user-data-dir=" + str(temp / "profile"),
                            "--screenshot=" + str(png), html.as_uri()],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=30)
            with Image.open(png) as image:
                if image.width != 1600 or image.height < 900:
                    raise RuntimeError("投影片预览尺寸异常")
                image.crop((0, 0, 1600, 900)).save(temp / "frame.png")
            images.append("data:image/png;base64," + base64.b64encode((temp / "frame.png").read_bytes()).decode())
    return images
