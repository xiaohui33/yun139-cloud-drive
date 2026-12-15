# -*- coding: utf-8 -*-
"""Run the 3 reproducible cases for yun139-cloud-drive against the real drive.
Credentials decrypted in-memory only; never written to disk by this script."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

from qwenpaw.plugins.testing import PluginTestHost

HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parent / "marketplace" / "yun139-cloud-drive"
SECRETS = HERE.parent / ".secrets"
FOLDER = "yun139-plugin-test"
OUT = {}
TS = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def token():
    r = subprocess.run(
        ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", "200000",
         "-in", str(SECRETS / "y139.tok.enc"), "-pass", f"file:{SECRETS / 'y139.key'}"],
        capture_output=True, check=True)
    return r.stdout.decode().strip()


def txt(res):
    return "\n".join(b.text for b in res.content if getattr(b, "type", "") == "text")


async def main():
    tok = token()
    c1 = HERE / "case1.bin"
    c1.write_bytes(os.urandom(300_000))
    c2 = HERE / "case2.bin"
    c2.write_bytes(os.urandom(24_000_000))
    async with PluginTestHost(HERE / "host_root") as host:
        await host.load(PLUGIN, config={"token": tok})

        async def call(n, **a):
            r = await host.call_tool(n, a)
            if r.is_error:
                raise RuntimeError(f"{n}: {txt(r)}")
            return txt(r)

        # ensure test folder exists (idempotent across runs)
        hits = await call("yun139_find", keyword=FOLDER, path="/", max_depth=1)
        OUT["case3_find_folder"] = hits
        rows = [l for l in hits.splitlines()[1:] if l.strip()]
        exists = any(l.split()[0] == "folder" and l.rstrip().endswith("/" + FOLDER)
                     for l in rows)
        if not exists:
            OUT["mkdir"] = await call("yun139_mkdir", parent_path="/", name=FOLDER)
        # case 1: upload -> ls -> download -> MATCH
        up1 = json.loads(await call("yun139_upload", local_path=str(c1),
                                    parent_path="/" + FOLDER, name=f"case1_roundtrip_{TS}.bin"))
        OUT["case1_upload"] = up1
        OUT["case1_ls"] = await call("yun139_ls", path="/" + FOLDER)
        back1 = HERE / "case1_back.bin"
        dn1 = json.loads(await call("yun139_download", path=f"/{FOLDER}/case1_roundtrip_{TS}.bin",
                                    dest_path=str(back1)))
        OUT["case1_download"] = dn1
        OUT["case1_match"] = (up1["sha256"] == dn1["sha256"] == sha(c1))
        # case 2: large file + dedup branch
        up2 = json.loads(await call("yun139_upload", local_path=str(c2),
                                    parent_path="/" + FOLDER, name=f"case2_large_{TS}.bin"))
        OUT["case2_upload"] = up2
        back2 = HERE / "case2_back.bin"
        dn2 = json.loads(await call("yun139_download", path=f"/{FOLDER}/case2_large_{TS}.bin",
                                    dest_path=str(back2)))
        OUT["case2_download"] = dn2
        OUT["case2_match"] = (up2["sha256"] == dn2["sha256"] == sha(c2))
        up1b = json.loads(await call("yun139_upload", local_path=str(c1),
                                     parent_path="/" + FOLDER, name=f"case1_roundtrip_{TS}.bin"))
        OUT["case2_dedup"] = up1b
        # case 3: find + anonymous link download
        OUT["case3_find"] = await call("yun139_find", keyword="case1_roundtrip",
                                       path="/" + FOLDER, max_depth=1)
        url = await call("yun139_link", path=f"/{FOLDER}/case1_roundtrip_{TS}.bin")
        OUT["case3_link_head"] = url[:60] + "..."
        req = urllib.request.Request(url, headers={"User-Agent": "anonymous-case-check"})
        with urllib.request.urlopen(req, timeout=300) as r:
            blob = r.read()
        OUT["case3_anon_sha"] = hashlib.sha256(blob).hexdigest()
        OUT["case3_match"] = (OUT["case3_anon_sha"] == up1["sha256"])
    (HERE / "cases_result.json").write_text(json.dumps(OUT, ensure_ascii=False, indent=2))
    print(json.dumps({k: v for k, v in OUT.items()
                      if k.endswith(("match", "dedup")) or k in ("case1_upload", "case2_upload")},
                     ensure_ascii=False, indent=2))


asyncio.run(main())