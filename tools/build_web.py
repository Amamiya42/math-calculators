# -*- coding: utf-8 -*-
"""把 <项目>/android/www 里的页面、样式、内核、交互脚本内联成一个单文件网页。

用法：
    python tools/build_web.py linalg
    python tools/build_web.py calculus

输出：
    linalg/web/线代计算器.html
    calculus/web/微积分计算器.html
"""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROJECTS = {
    "linalg": ("linalg", "线代计算器.html"),
    "calculus": ("calculus", "微积分计算器.html"),
}


def build(key):
    proj, out_name = PROJECTS[key]
    src_dir = os.path.join(ROOT, proj, "android", "www")
    out_dir = os.path.join(ROOT, proj, "web")

    with io.open(os.path.join(src_dir, "index.html"), encoding="utf-8") as f:
        html = f.read()

    # 内联 CSS
    def inline_css(m):
        name = m.group(1)
        with io.open(os.path.join(src_dir, name), encoding="utf-8") as f:
            return "<style>\n" + f.read() + "\n</style>"

    html = re.sub(r'<link[^>]+href="([^"]+\.css)"[^>]*>', inline_css, html)

    # 内联 JS（保持原有顺序）
    def inline_js(m):
        name = m.group(1)
        with io.open(os.path.join(src_dir, name), encoding="utf-8") as f:
            return "<script>\n" + f.read() + "\n</script>"

    html = re.sub(r'<script[^>]+src="([^"]+\.js)"[^>]*></script>', inline_js, html)

    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, out_name)
    with io.open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print("wrote %s (%.1f KB)" % (out_path, os.path.getsize(out_path) / 1024.0))


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in PROJECTS:
        raise SystemExit("用法：python tools/build_web.py [linalg|calculus]")
    build(sys.argv[1])


if __name__ == "__main__":
    main()
