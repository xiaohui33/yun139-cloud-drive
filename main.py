# -*- coding: utf-8 -*-
"""yun139-cloud-drive: China Mobile Cloud Drive (yun.139.com) tools for QwenPaw.

Public-SDK plugin, stdlib only (zero third-party dependencies).
Auth: user-supplied `Authorization: Basic <token>` value, configured in the
plugin settings (password field on yun139_ls) or env Y139_TOKEN for headless use.
Only operates on the token owner's own drive. No delete / public-share actions.
"""

import asyncio
import base64
import hashlib
import json
import os
import secrets
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from qwenpaw.plugins import PluginContext
from qwenpaw.plugins.tools import ToolContext, ToolResult, ToolSpec

ROUTE = "https://user-njs.yun.139.com/user/route/qryRoutePolicy"
_HOST_CACHE: dict = {}
_NET_RETRY = 3


def _enc_uri(s: str) -> str:
    r = urllib.parse.quote(s, safe="")
    for a, b in (("%21", "!"), ("%27", "'"), ("%28", "("), ("%29", ")"), ("%2A", "*")):
        r = r.replace(a, b)
    return r


def _md5(s: str) -> str:
    return hashlib.md5(s.encode()).hexdigest()


def _sign(body: str, ts: str, rand: str) -> str:
    b = "".join(sorted(_enc_uri(body)))
    b = base64.b64encode(b.encode()).decode()
    return _md5(_md5(b) + _md5(ts + ":" + rand)).upper()


class Client:
    def __init__(self, token: str):
        self.token = token.strip()
        self.account = base64.b64decode(self.token + "==").decode().split("|")[0].split(":")[1]

    def _headers(self, body: str) -> dict:
        ts = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y-%m-%d %H:%M:%S")
        rand = "".join(secrets.choice(
            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") for _ in range(16))
        return {
            "Accept": "application/json, text/plain, */*",
            "Authorization": "Basic " + self.token,
            "Caller": "web",
            "Cms-Device": "default",
            "Content-Type": "application/json",
            "Mcloud-Channel": "1000101",
            "Mcloud-Client": "10701",
            "Mcloud-Route": "001",
            "Mcloud-Sign": f"{ts},{rand},{_sign(body, ts, rand)}",
            "Mcloud-Version": "7.14.0",
            "Origin": "https://yun.139.com",
            "Referer": "https://yun.139.com/w/",
            "x-DeviceInfo": "||9|7.14.0|chrome|120.0.0.0|||windows 10|||",
            "x-huawei-channelSrc": "10000034",
            "x-inner-ntwk": "2",
            "x-m4c-caller": "PC",
            "x-m4c-src": "10002",
            "x-SvcType": "1",
            "X-Yun-Api-Version": "v1",
            "X-Yun-App-Channel": "10000034",
            "X-Yun-Channel-Source": "10000034",
            "X-Yun-Client-Info": "||9|7.14.0|chrome|120.0.0.0|||windows 10||zh-CN|||dW5kZWZpbmVk||",
            "X-Yun-Module-Type": "100",
            "X-Yun-Svc-Type": "1",
        }

    def _post(self, url: str, data: dict, timeout: float = 90) -> dict:
        body = json.dumps(data, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
        last = None
        for attempt in range(_NET_RETRY):
            try:
                req = urllib.request.Request(
                    url, data=body.encode(), headers=self._headers(body), method="POST")
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    d = json.loads(r.read().decode())
                break
            except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
                last = e
                if attempt == _NET_RETRY - 1:
                    raise RuntimeError(f"network failed after {_NET_RETRY} tries: {e}") from e
        else:  # pragma: no cover
            raise RuntimeError(f"network failed: {last}")
        if not d.get("success", False):
            raise RuntimeError(f"API failed code={d.get('code')} msg={d.get('message')}")
        return d

    def host(self) -> str:
        key = hashlib.sha256(self.token.encode()).hexdigest()[:16]
        if key not in _HOST_CACHE:
            d = self._post(ROUTE, {"userInfo": {"userType": 1, "accountType": 1,
                                                "accountName": self.account},
                                   "modAddrType": 1})
            h = None
            for p in d["data"]["routePolicyList"]:
                if p["modName"] == "personal":
                    h = p["httpsUrl"]
            if not h:
                raise RuntimeError("route policy has no personal host")
            _HOST_CACHE[key] = h
        return _HOST_CACHE[key]

    def api(self, path: str, data: dict, timeout: float = 90) -> dict:
        return self._post(self.host() + path, data, timeout)

    def ls(self, parent: str = "/") -> list:
        out, cursor = [], ""
        while True:
            d = self.api("/file/list", {
                "imageThumbnailStyleList": ["Small", "Large"],
                "orderBy": "updated_at", "orderDirection": "DESC",
                "pageInfo": {"pageCursor": cursor, "pageSize": 100},
                "parentFileId": parent})
            out += d["data"]["items"]
            cursor = d["data"].get("nextPageCursor") or ""
            if not cursor:
                return out

    def resolve(self, path: str):
        """'/a/b.mp4' -> item dict; '/' -> None (root). Raises if missing."""
        path = (path or "/").strip()
        if path in ("", "/"):
            return None
        parts = [p for p in path.split("/") if p]
        cur = "/"
        item = None
        for i, name in enumerate(parts):
            items = self.ls(cur)
            hit = [x for x in items if x["name"] == name]
            if not hit:
                raise RuntimeError(f"path not found: /{'/'.join(parts[:i + 1])}")
            item = hit[0]
            if i < len(parts) - 1:
                if item["type"] != "folder":
                    raise RuntimeError(f"not a folder: /{'/'.join(parts[:i + 1])}")
                cur = item["fileId"]
        return item

    def mkdir(self, parent: str, name: str) -> dict:
        return self.api("/file/create", {
            "parentFileId": parent, "name": name, "description": "",
            "type": "folder", "fileRenameMode": "force_rename"})

    def upload(self, parent: str, path: str, name: str = None) -> dict:
        name = name or os.path.basename(path)
        with open(path, "rb") as f:
            blob = f.read()
        size = len(blob)
        h = hashlib.sha256(blob).hexdigest()
        d = self.api("/file/create", {
            "contentHash": h, "contentHashAlgorithm": "SHA256",
            "contentType": "application/octet-stream", "parallelUpload": False,
            "partInfos": [{"partNumber": 1, "partSize": size,
                           "parallelHashCtx": {"partOffset": 0}}],
            "size": size, "parentFileId": parent, "name": name,
            "type": "file", "fileRenameMode": "auto_rename"}, timeout=120)
        dd = d["data"]
        if dd.get("exist"):
            return {"exist": True, "fileId": dd.get("fileId"),
                    "fileName": dd.get("fileName"), "size": size, "sha256": h}
        if not dd.get("partInfos"):
            return {"rapidUpload": True, "fileId": dd.get("fileId"),
                    "fileName": dd.get("fileName"), "size": size, "sha256": h}
        for pi in dd["partInfos"]:
            last = None
            for attempt in range(_NET_RETRY):
                try:
                    req = urllib.request.Request(
                        pi["uploadUrl"], data=blob, method="PUT",
                        headers={"Content-Type": "application/octet-stream",
                                 "Origin": "https://yun.139.com",
                                 "Referer": "https://yun.139.com/"})
                    with urllib.request.urlopen(req, timeout=600) as r:
                        if r.status != 200:
                            raise RuntimeError(f"part upload HTTP {r.status}")
                    last = None
                    break
                except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
                    last = e
            if last is not None:
                raise RuntimeError(f"part upload failed after {_NET_RETRY} tries: {last}")
        self.api("/file/complete", {
            "contentHash": h, "contentHashAlgorithm": "SHA256",
            "fileId": dd["fileId"], "uploadId": dd["uploadId"]}, timeout=120)
        return {"fileId": dd["fileId"], "fileName": dd.get("fileName"),
                "size": size, "sha256": h}

    def link(self, file_id: str) -> str:
        dd = self.api("/file/getDownloadUrl", {"fileId": file_id})["data"]
        if dd.get("cdnUrl") and dd.get("cdnSwitch"):
            return dd["cdnUrl"]
        return dd.get("url")

    def download(self, file_id: str, dest: str) -> dict:
        url = self.link(file_id)
        os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
        h = hashlib.sha256()
        n = 0
        req = urllib.request.Request(url, headers={"User-Agent": "qwenpaw-yun139/1.0"})
        with urllib.request.urlopen(req, timeout=600) as r, open(dest, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                n += len(chunk)
        return {"dest": dest, "size": n, "sha256": h.hexdigest(), "fileId": file_id}


def _client(context: ToolContext) -> Client:
    try:
        tok = context.config.secret("token")
    except Exception:  # host snapshot without secret declarations (e.g. bare test harness)
        tok = context.config.get("token")
    tok = tok or os.environ.get("Y139_TOKEN")
    if not tok:
        raise RuntimeError(
            "missing credential: set the password field 'token' in plugin settings "
            "(yun139_ls tool config), or env Y139_TOKEN. Value = the Basic token "
            "from yun.139.com web Authorization header.")
    return Client(tok)


def _fmt_items(items: list, prefix: str = "") -> str:
    lines = [f'{x["type"]:6s} {(x.get("size") or 0):>12d}  {x["fileId"]}  {prefix}{x["name"]}'
             for x in items]
    return "\n".join(lines) if lines else "(empty)"


async def _run(context: ToolContext, fn, *a, **kw) -> ToolResult:
    try:
        client = _client(context)
        out = await asyncio.to_thread(fn, client, *a, **kw)
        return ToolResult.text(out if isinstance(out, str)
                               else json.dumps(out, ensure_ascii=False, indent=2))
    except Exception as e:  # noqa: BLE001 - surface API/network errors to the agent
        context.logger.info("yun139 tool error", fields={"error": str(e)})
        return ToolResult.text(f"yun139 error: {e}", is_error=True)


def _id_or_path(client: Client, path, file_id):
    if file_id:
        return file_id
    item = client.resolve(path)
    if item is None:
        raise RuntimeError("root has no fileId; give a file path or file_id")
    return item["fileId"]


class Plugin:
    def register(self, context: PluginContext) -> None:
        token_field = {
            "name": "token",
            "label": "yun139 Authorization token",
            "type": "password",
            "required": False,
            "help": "The Basic token from yun.139.com web requests (Authorization header, "
                    "without the 'Basic ' prefix). Stored as a secret. Headless alternative: "
                    "env Y139_TOKEN.",
            "placeholder": "base64 token",
        }

        async def ls(context: ToolContext, arguments: dict) -> ToolResult:
            def work(c: Client) -> str:
                path = arguments.get("path", "/") or "/"
                if path in ("", "/"):
                    return _fmt_items(c.ls("/"))
                item = c.resolve(path)
                if item is None or item["type"] != "folder":
                    raise RuntimeError(f"not a folder: {path}")
                return _fmt_items(c.ls(item["fileId"]), prefix=path.rstrip("/") + "/")
            return await _run(context, work)

        async def find(context: ToolContext, arguments: dict) -> ToolResult:
            def work(c: Client) -> str:
                kw = arguments["keyword"].lower()
                root = arguments.get("path", "/")
                depth_max = int(arguments.get("max_depth", 3))
                start = c.resolve(root)
                queue = [(root.rstrip("/") or "/", (start or {}).get("fileId", "/"), 0)]
                hits, folders = [], 0
                while queue and folders < 200:
                    path, fid, depth = queue.pop(0)
                    items = c.ls(fid)
                    folders += 1
                    for x in items:
                        full = f"{path}/{x['name']}"
                        if kw in x["name"].lower():
                            hits.append(f'{x["type"]:6s} {(x.get("size") or 0):>12d}  '
                                        f'{x["fileId"]}  {full}')
                        if x["type"] == "folder" and depth < depth_max:
                            queue.append((full, x["fileId"], depth + 1))
                head = f"{len(hits)} hit(s) for '{arguments['keyword']}' under {root} " \
                       f"(depth<={depth_max}, {folders} folder(s) scanned)"
                return head + "\n" + ("\n".join(hits[:200]) if hits else "(none)")
            return await _run(context, work)

        async def mkdir(context: ToolContext, arguments: dict) -> ToolResult:
            def work(c: Client) -> str:
                parent = c.resolve(arguments.get("parent_path", "/"))
                pid = (parent or {}).get("fileId", "/")
                d = c.mkdir(pid, arguments["name"])
                return json.dumps({"fileId": d["data"].get("fileId"),
                                   "name": arguments["name"]}, ensure_ascii=False)
            return await _run(context, work)

        async def upload(context: ToolContext, arguments: dict) -> ToolResult:
            def work(c: Client) -> str:
                parent = c.resolve(arguments.get("parent_path", "/"))
                pid = (parent or {}).get("fileId", "/")
                return json.dumps(c.upload(pid, arguments["local_path"],
                                           arguments.get("name")), ensure_ascii=False)
            return await _run(context, work)

        async def download(context: ToolContext, arguments: dict) -> ToolResult:
            def work(c: Client) -> str:
                fid = _id_or_path(c, arguments.get("path"), arguments.get("file_id"))
                return json.dumps(c.download(fid, arguments["dest_path"]), ensure_ascii=False)
            return await _run(context, work)

        async def link(context: ToolContext, arguments: dict) -> ToolResult:
            def work(c: Client) -> str:
                fid = _id_or_path(c, arguments.get("path"), arguments.get("file_id"))
                return c.link(fid)
            return await _run(context, work)

        specs = [
            ToolSpec(name="yun139_ls", icon="☁️", timeout=120,
                     description="List a folder on China Mobile Cloud Drive (yun.139.com). "
                                 "path like /芦溪电瓷; '/' = root. Returns type/size/fileId/name.",
                     input_schema={"type": "object", "properties": {
                         "path": {"type": "string", "default": "/"}},
                         "additionalProperties": False},
                     handler=ls, enabled=True, config_fields=(token_field,)),
            ToolSpec(name="yun139_find", icon="🔍", timeout=300,
                     description="Recursively find files/folders by name keyword under a cloud "
                                 "path (bounded depth, max 200 folders scanned).",
                     input_schema={"type": "object", "properties": {
                         "keyword": {"type": "string"},
                         "path": {"type": "string", "default": "/"},
                         "max_depth": {"type": "integer", "default": 3}},
                         "required": ["keyword"], "additionalProperties": False},
                     handler=find, enabled=True),
            ToolSpec(name="yun139_mkdir", icon="📁", timeout=120,
                     description="Create a folder on China Mobile Cloud Drive under parent_path.",
                     input_schema={"type": "object", "properties": {
                         "parent_path": {"type": "string", "default": "/"},
                         "name": {"type": "string"}},
                         "required": ["name"], "additionalProperties": False},
                     handler=mkdir, enabled=True),
            ToolSpec(name="yun139_upload", icon="⬆️", timeout=900,
                     description="Upload a local file to China Mobile Cloud Drive with SHA-256 "
                                 "content hash; retries network failures 3x; returns "
                                 "fileId/size/sha256 for round-trip verification.",
                     input_schema={"type": "object", "properties": {
                         "local_path": {"type": "string"},
                         "parent_path": {"type": "string", "default": "/"},
                         "name": {"type": "string"}},
                         "required": ["local_path"], "additionalProperties": False},
                     handler=upload, enabled=True),
            ToolSpec(name="yun139_download", icon="⬇️", timeout=900,
                     description="Download a cloud file (by path or file_id) to dest_path; "
                                 "returns size and sha256 of the downloaded bytes.",
                     input_schema={"type": "object", "properties": {
                         "path": {"type": "string"},
                         "file_id": {"type": "string"},
                         "dest_path": {"type": "string"}},
                         "required": ["dest_path"], "additionalProperties": False},
                     handler=download, enabled=True),
            ToolSpec(name="yun139_link", icon="🔗", timeout=120,
                     description="Get a private download direct link (CDN when available) for a "
                                 "cloud file by path or file_id. Not a public share.",
                     input_schema={"type": "object", "properties": {
                         "path": {"type": "string"},
                         "file_id": {"type": "string"}},
                         "additionalProperties": False},
                     handler=link, enabled=True),
        ]
        for s in specs:
            context.register_tool(s)


plugin = Plugin()