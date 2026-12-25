# -*- coding: utf-8 -*-
"""并行拉取 Kaggle 内核输出（绕开单连接限速）。

用法：
    cd backend && python training/kaggle_fetch.py <kernel> <output_dir>
例：
    python training/kaggle_fetch.py explorerclien/chinese-ie-rbt3-marker-train training/kaggle_out_rbt3v2

说明：
* 通过 Kaggle API 取到每个输出文件的签名 URL，再用多线程 Range 分片下载；
* 代理地址按环境变量 HTTPS_PROXY 读取（也支持 --proxy 覆盖）；
* 每个文件先写 <name>.dlpart，全部完成后改名，失败分片自动重试；
* 仅用于训练产物下载，不参与线上服务。
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import requests

CHUNK = 1024 * 1024
THREADS = 32
RETRIES = 5


def list_outputs(kernel: str) -> dict[str, str]:
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

    owner, slug = kernel.split("/", 1)
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        req = ApiListKernelSessionOutputRequest()
        req.user_name = owner
        req.kernel_slug = slug
        resp = client.kernels.kernels_api_client.list_kernel_session_output(req)
        return {f.file_name: f.url for f in resp.files}


def total_size(url: str, proxies: dict | None) -> int:
    r = requests.get(url, headers={"Range": "bytes=0-0"}, proxies=proxies, timeout=30)
    r.raise_for_status()
    cr = r.headers.get("Content-Range", "")
    if "/" in cr:
        return int(cr.rsplit("/", 1)[1])
    return int(r.headers.get("Content-Length", "0"))


def fetch_file(url: str, dest: Path, proxies: dict | None, threads: int) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    size = total_size(url, proxies)
    if size <= 0:
        raise RuntimeError(f"bad size for {dest}")
    if dest.exists() and dest.stat().st_size == size:
        print(f"[skip] {dest} ({size / 1048576:.1f} MB)")
        return
    part = dest.with_suffix(dest.suffix + ".dlpart")
    ranges = [(s, min(s + CHUNK - 1, size - 1)) for s in range(0, size, CHUNK)]
    with open(part, "wb") as fh:
        try:
            fh.truncate(size)
        except OSError:
            pass
    lock = threading.Lock()
    done = {"n": 0}
    started = time.time()

    def one(idx: int) -> None:
        s, e = ranges[idx]
        for attempt in range(RETRIES):
            try:
                r = requests.get(url, headers={"Range": f"bytes={s}-{e}"},
                                 proxies=proxies, timeout=60)
                if r.status_code not in (200, 206) or len(r.content) != e - s + 1:
                    raise RuntimeError(f"status={r.status_code} len={len(r.content)}")
                with open(part, "r+b") as fh:
                    fh.seek(s)
                    fh.write(r.content)
                with lock:
                    done["n"] += 1
                    if done["n"] % 20 == 0 or done["n"] == len(ranges):
                        el = max(time.time() - started, 1e-3)
                        mb = min(done["n"] * CHUNK, size) / 1048576
                        print(f"  {dest.name}: {done['n']}/{len(ranges)} chunks "
                              f"{mb:.1f} MB {mb / el:.2f} MB/s", flush=True)
                return
            except Exception as exc:  # noqa: BLE001
                if attempt == RETRIES - 1:
                    raise
                time.sleep(1.5 * (attempt + 1))

    with ThreadPoolExecutor(threads) as ex:
        list(ex.map(one, range(len(ranges))))
    if part.stat().st_size != size:
        raise RuntimeError(f"size mismatch for {dest}: {part.stat().st_size} != {size}")
    part.replace(dest)
    print(f"[done] {dest} ({size / 1048576:.1f} MB)", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("kernel")
    ap.add_argument("out_dir")
    ap.add_argument("--proxy", default="")
    ap.add_argument("--threads", type=int, default=THREADS)
    args = ap.parse_args()
    proxy = args.proxy or os.environ.get("HTTPS_PROXY", "")
    proxies = {"http": proxy, "https": proxy} if proxy else None
    print(f"[info] proxy={urlparse(proxy).netloc or 'direct'} threads={args.threads}")
    outputs = list_outputs(args.kernel)
    out_root = Path(args.out_dir)
    for name, url in outputs.items():
        fetch_file(url, out_root / name, proxies, args.threads)
    print("[all done]", len(outputs), "files")


if __name__ == "__main__":
    sys.exit(main())
