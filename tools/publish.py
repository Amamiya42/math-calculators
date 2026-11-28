# -*- coding: utf-8 -*-
"""把本仓库发布到 GitHub 或 Gitee：建仓库（若不存在）→ push → 建两个 Release → 上传安装包。

用法（PowerShell，任选一个平台）：

    # GitHub
    python tools\\publish.py github

    # Gitee
    python tools\\publish.py gitee

需要提前准备（脚本只读、不打印、不写进 .git/config）：
    C:\\Users\\<你>\\gh_token.txt      GitHub 的 classic PAT（勾 repo）
    C:\\Users\\<你>\\gitee_token.txt   Gitee 的私人令牌（勾 projects）

或者用环境变量：GH_TOKEN / GITEE_TOKEN，以及 GH_OWNER、GITEE_OWNER（默认 Amamiya42）、
GH_REPO、GITEE_REPO（默认 math-calculators）。

两个 Release：
    linalg-v1.6     线代计算器：exe / apk / html
    calculus-v1.1   微积分计算器：exe / apk / html
安装包从 %USERPROFILE%\\Desktop\\release\\ 读，缺了会提示但不会中断其它上传。
"""
import json
import mimetypes
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.expanduser("~")
DESKTOP = os.path.join(HOME, "Desktop")
RELEASE_DIR = os.path.join(DESKTOP, "release")

DESC = ("离线的线代 / 微积分计算器：矩阵与行列式、含参数矩阵、零空间、特征值；"
        "求导、积分（含反常积分敛散性）、极限、泰勒展开、函数图像。"
        "Windows / Android / 网页单文件三端，支持 LaTeX 输入与深色模式。")

MIRROR_KEY = "url.https://ghfast.top/https://github.com/.insteadof"

RELEASES = [
    {
        "tag": "linalg-v1.6",
        "name": "线代计算器 v1.6",
        "body": "矩阵运算、行列式、逆、秩、行最简形（含参数阶梯形）、解 Ax=b、零空间、"
                "增广矩阵、含参数矩阵、特征值、LU / QR / SVD；LaTeX 输入；深色模式跟随系统。",
        "assets": [
            ("线代计算器-windows-x64.exe", "线代：Windows 免安装版（x64）"),
            ("线代计算器-android.apk", "线代：Android 版（API 24+）"),
            ("线代计算器-web.html", "线代：网页单文件版"),
        ],
    },
    {
        "tag": "calculus-v1.1",
        "name": "微积分计算器 v1.1",
        "body": "求导、不定/定积分、反常积分（含敛散性判定）、极限、泰勒展开、"
                "化简/展开/因式分解/数值求根、函数图像；LaTeX 输入；深色模式跟随系统。",
        "assets": [
            ("微积分计算器-windows-x64.exe", "微积分：Windows 免安装版（x64）"),
            ("微积分计算器-android.apk", "微积分：Android 版（API 24+）"),
            ("微积分计算器-web.html", "微积分：网页单文件版"),
        ],
    },
]


# ---------------------------------------------------------------- 小工具

SECRETS = []


def scrub(text):
    """把输出里可能出现的令牌替换成星号。"""
    if not text:
        return text
    for sec in SECRETS:
        if sec and len(sec) >= 8:
            text = text.replace(sec, sec[:4] + "***" + sec[-2:])
    return text


def run(args, check=True):
    p = subprocess.run(args, cwd=ROOT, text=True, encoding="utf-8", errors="replace",
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if check and p.returncode != 0:
        print(scrub(p.stdout.strip()[-800:]))
        raise SystemExit("命令失败：%s" % " ".join(args))
    return p


def read_token(env_name, file_name):
    v = os.environ.get(env_name, "").strip()
    if v:
        SECRETS.append(v)
        return v
    path = os.path.join(HOME, file_name)
    if os.path.exists(path):
        # utf-8-sig：记事本另存时可能带 BOM
        with open(path, "r", encoding="utf-8-sig") as f:
            tok = f.read().strip().lstrip("\ufeff").strip()
        SECRETS.append(tok)
        return tok
    return ""


def asset_path(name):
    p = os.path.join(RELEASE_DIR, name)
    return p if os.path.exists(p) else None


def http(method, url, token=None, data=None, headers=None, raw=None, timeout=600):
    body = raw
    hdrs = {"User-Agent": "math-calculators-publisher"}
    if token:
        hdrs["Authorization"] = "Bearer " + token
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        hdrs["Content-Type"] = "application/json"
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=body, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode("utf-8", "replace").strip()
            try:
                return r.status, (json.loads(text) if text else None)
            except Exception:
                return r.status, text
    except urllib.error.HTTPError as e:
        text = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(text)
        except Exception:
            return e.code, text[:400]


# ---------------------------------------------------------------- git

def ensure_repo():
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        run(["git", "init", "-b", "main"])
        run(["git", "config", "user.name", "math-calculators"])
        run(["git", "config", "user.email", "dev@example.com"])
    run(["git", "add", "-A"])
    p = run(["git", "commit", "-m", "更新：线代 v1.6 / 微积分 v1.0"], check=False)
    if p.returncode == 0:
        print("已提交本地改动")


def push_github(owner, repo, token):
    saved = run(["git", "config", "--global", "--get-all", MIRROR_KEY], check=False).stdout.strip()
    try:
        if saved:
            run(["git", "config", "--global", "--unset-all", MIRROR_KEY], check=False)
        url = "https://x-access-token:%s@github.com/%s/%s.git" % (token, owner, repo)
        run(["git", "remote", "remove", "origin"], check=False)
        run(["git", "remote", "add", "origin", url])
        print("推送到 GitHub ...")
        print(scrub(run(["git", "push", "-u", "origin", "main", "--force"], check=False).stdout.strip()[-300:]))
    finally:
        run(["git", "remote", "set-url", "origin",
             "https://github.com/%s/%s.git" % (owner, repo)], check=False)
        if saved:
            for line in saved.splitlines():
                run(["git", "config", "--global", "--add", MIRROR_KEY, line], check=False)


def push_gitee(owner, repo, token):
    # Gitee 的 HTTPS 推送要求用户名写 oauth2，密码用令牌
    url = "https://oauth2:%s@gitee.com/%s/%s.git" % (
        urllib.parse.quote(token), owner, repo)
    run(["git", "remote", "remove", "origin"], check=False)
    run(["git", "remote", "add", "origin", url])
    print("推送到 Gitee ...")
    print(scrub(run(["git", "push", "-u", "origin", "main", "--force"], check=False).stdout.strip()[-300:]))
    run(["git", "remote", "set-url", "origin",
         "https://gitee.com/%s/%s.git" % (owner, repo)], check=False)


# ---------------------------------------------------------------- GitHub

def gh_ensure_repo(owner, repo, token):
    st, _ = http("GET", "https://api.github.com/repos/%s/%s" % (owner, repo), token)
    if st == 200:
        print("GitHub 仓库已存在：%s/%s" % (owner, repo))
        return
    print("创建 GitHub 仓库 %s/%s ..." % (owner, repo))
    st, body = http("POST", "https://api.github.com/user/repos", token,
                    data={"name": repo, "description": DESC, "private": False,
                          "has_issues": True, "has_wiki": False, "auto_init": False})
    if st not in (200, 201):
        raise SystemExit("创建仓库失败：%s %s" % (st, body))


def gh_asset_name(name):
    """GitHub 会把 asset 名里的非 ASCII 字符抹掉，所以这里换成纯英文名。"""
    out = name.replace("线代计算器", "linalg").replace("微积分计算器", "calculus")
    return "".join(ch for ch in out if ord(ch) < 128)


def gh_release(owner, repo, token, rel):
    base = "https://api.github.com/repos/%s/%s" % (owner, repo)
    st, body = http("GET", base + "/releases/tags/" + rel["tag"], token)
    found = (st == 200 and isinstance(body, dict) and body.get("id"))
    if not found:
        st, body = http("POST", base + "/releases", token,
                        data={"tag_name": rel["tag"], "name": rel["name"],
                              "body": rel["body"], "draft": False, "prerelease": False})
        if st not in (200, 201):
            raise SystemExit("创建 Release 失败：%s %s" % (st, body))
        print("已创建 Release " + rel["tag"])
    else:
        print("Release " + rel["tag"] + " 已存在")
    if not isinstance(body, dict) or "id" not in body:
        raise SystemExit("Release 响应异常：%s" % body)
    rel_id = body["id"]

    st, assets = http("GET", base + "/releases/%d/assets" % rel_id, token)
    have = {a["name"] for a in assets} if isinstance(assets, list) else set()
    for name, label in rel["assets"]:
        path = asset_path(name)
        if not path:
            print("  [缺] " + name)
            continue
        up_name = gh_asset_name(name)
        if up_name in have:
            print("  已存在，跳过：" + up_name)
            continue
        with open(path, "rb") as f:
            raw = f.read()
        ctype = mimetypes.guess_type(up_name)[0] or "application/octet-stream"
        url = ("https://uploads.github.com/repos/%s/%s/releases/%d/assets?name=%s"
               % (owner, repo, rel_id, urllib.parse.quote(up_name)))
        st, _ = http("POST", url, token, raw=raw, headers={"Content-Type": ctype})
        print("  上传 %s → %s" % (up_name, "OK" if st in (200, 201) else str(st)))


# ---------------------------------------------------------------- Gitee

def gitee_api(method, path, token, data=None, raw=None, headers=None):
    url = "https://gitee.com/api/v5" + path
    if method == "GET":
        sep = "&" if "?" in url else "?"
        url += sep + "access_token=" + urllib.parse.quote(token)
        return http(method, url, None, headers=headers)
    if data is not None:
        data = dict(data)
        data["access_token"] = token
        return http(method, url, None, data=data, headers=headers)
    return http(method, url, None, raw=raw, headers=headers)


def gitee_ensure_repo(owner, repo, token):
    st, _ = gitee_api("GET", "/repos/%s/%s" % (owner, repo), token)
    if st == 200:
        print("Gitee 仓库已存在：%s/%s" % (owner, repo))
        return
    print("创建 Gitee 仓库 %s/%s ..." % (owner, repo))
    st, body = gitee_api("POST", "/user/repos", token,
                         data={"name": repo, "description": DESC, "private": "false",
                               "auto_init": "false", "has_issues": "true", "has_wiki": "false"})
    if st not in (200, 201):
        raise SystemExit("创建仓库失败：%s %s" % (st, body))


def gitee_release(owner, repo, token, rel):
    base = "/repos/%s/%s" % (owner, repo)
    st, body = gitee_api("GET", base + "/releases/tags/" + rel["tag"], token)
    found = (st == 200 and isinstance(body, dict) and body.get("id"))
    if not found:
        st, body = gitee_api("POST", base + "/releases", token,
                             data={"tag_name": rel["tag"], "name": rel["name"],
                                   "body": rel["body"], "target_commitish": "main",
                                   "prerelease": "false"})
        if st not in (200, 201):
            raise SystemExit("创建 Release 失败：%s %s" % (st, body))
        print("已创建 Release " + rel["tag"])
    else:
        print("Release " + rel["tag"] + " 已存在")
    if not isinstance(body, dict) or "id" not in body:
        raise SystemExit("Release 响应异常：%s" % body)
    rel_id = body["id"]

    st, data = gitee_api("GET", base + "/releases/%d/attach_files" % rel_id, token)
    have = {a.get("name") for a in data} if isinstance(data, list) else set()
    for name, label in rel["assets"]:
        path = asset_path(name)
        if not path:
            print("  [缺] " + name)
            continue
        if name in have:
            print("  已存在，跳过：" + name)
            continue
        with open(path, "rb") as f:
            content = f.read()
        boundary = "----mc%d" % os.getpid()
        parts = [
            ("--%s\r\n" % boundary).encode(),
            b'Content-Disposition: form-data; name="access_token"\r\n\r\n',
            token.encode() + b"\r\n",
            ("--%s\r\n" % boundary).encode(),
            ('Content-Disposition: form-data; name="file"; filename="%s"\r\n' % name).encode("utf-8"),
            b"Content-Type: application/octet-stream\r\n\r\n",
            content + b"\r\n",
            ("--%s--\r\n" % boundary).encode(),
        ]
        raw = b"".join(parts)
        url = "https://gitee.com/api/v5%s/releases/%d/attach_files" % (base, rel_id)
        st, _ = http("POST", url, None, raw=raw,
                     headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
        print("  上传 %s → %s" % (name, "OK" if st in (200, 201) else str(st)))


# ---------------------------------------------------------------- 入口

def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("github", "gitee"):
        raise SystemExit(__doc__)
    target = sys.argv[1]
    ensure_repo()

    if target == "github":
        token = read_token("GH_TOKEN", "gh_token.txt")
        owner = os.environ.get("GH_OWNER", "Amamiya42").strip()
        repo = os.environ.get("GH_REPO", "math-calculators").strip()
        if not token:
            raise SystemExit("没找到 token：把 PAT 写进 ~/gh_token.txt，或设置 GH_TOKEN")
        gh_ensure_repo(owner, repo, token)
        push_github(owner, repo, token)
        for rel in RELEASES:
            gh_release(owner, repo, token, rel)
        print("\n完成：https://github.com/%s/%s/releases" % (owner, repo))
    else:
        token = read_token("GITEE_TOKEN", "gitee_token.txt")
        owner = os.environ.get("GITEE_OWNER", "Amamiya42").strip()
        repo = os.environ.get("GITEE_REPO", "math-calculators").strip()
        if not token:
            raise SystemExit("没找到 token：把私人令牌写进 ~/gitee_token.txt，或设置 GITEE_TOKEN")
        gitee_ensure_repo(owner, repo, token)
        push_gitee(owner, repo, token)
        for rel in RELEASES:
            gitee_release(owner, repo, token, rel)
        print("\n完成：https://gitee.com/%s/%s/releases" % (owner, repo))


if __name__ == "__main__":
    main()
