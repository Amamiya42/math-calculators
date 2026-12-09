# -*- coding: utf-8 -*-
"""把 <项目>/android/www 里的页面、样式、内核、交互脚本内联成一个单文件网页。

KaTeX 的字体在单文件网页里没法走相对路径，这里换成 base64 数据 URI。

用法：
    python tools/build_web.py linalg
    python tools/build_web.py calculus

输出：
    linalg/web/线代计算器.html
    calculus/web/微积分计算器.html
"""
import base64
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PROJECTS = {
    "linalg": ("linalg", "线代计算器.html"),
    "calculus": ("calculus", "微积分计算器.html"),
}


def read(src_dir, name):
    with io.open(os.path.join(src_dir, name), encoding="utf-8") as f:
        return f.read()


def read_bytes(src_dir, name):
    with open(os.path.join(src_dir, name), "rb") as f:
        return f.read()


def inline_katex_css(src_dir):
    """KaTeX 的 css 里字体走相对路径，单文件网页要换成 base64 数据 URI。"""
    css = read(src_dir, "katex/katex.min.css")

    def repl(m):
        fname = m.group(1)
        data = base64.b64encode(read_bytes(src_dir, "katex/fonts/" + fname)).decode("ascii")
        return 'url("data:font/woff2;base64,%s") format("woff2")' % data

    return re.sub(r'url\(fonts/([^)]+\.woff2)\) format\("woff2"\)', repl, css)


def build(key):
    proj, out_name = PROJECTS[key]
    src_dir = os.path.join(ROOT, proj, "android", "www")
    out_dir = os.path.join(ROOT, proj, "web")

    html = read(src_dir, "index.html")

    # 先替换 KaTeX（css 内联 base64 字体），再处理其余 style.css / 业务 js。
    if os.path.isdir(os.path.join(src_dir, "katex")):
        html = html.replace(
            '<link rel="stylesheet" href="katex/katex.min.css">',
            "<style>\n" + inline_katex_css(src_dir) + "\n</style>",
        )
        html = re.sub(
            r'<script src="katex/katex\.min\.js"></script>',
            lambda m: "<script>\n" + read(src_dir, "katex/katex.min.js") + "\n</script>",
            html,
        )

    # 内联 CSS
    def inline_css(m):
        name = m.group(1)
        return "<style>\n" + read(src_dir, name) + "\n</style>"

    html = re.sub(r'<link[^>]+href="([^"]+\.css)"[^>]*>', inline_css, html)

    # 内联 JS（保持原有顺序）
    def inline_js(m):
        name = m.group(1)
        return "<script>\n" + read(src_dir, name) + "\n</script>"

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
