# -*- coding: utf-8 -*-
"""上线最小安全集：来源白名单、请求体上限、per-IP 限流。

设计原则：本地开发零配置可用（同源访问不受 CORS 限制），生产通过
环境变量收紧 CORS、写保护与限流额度；所有开关默认关闭，不破坏
开箱即用与回归测试。
"""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

# 默认只放行本机开发源；生产用 APP_ALLOWED_ORIGINS 改成自己的域名。
# 前后端同源部署时浏览器不发 Origin 头，CORS 规则根本不参与。
DEFAULT_DEV_ORIGINS = (
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
)



def allowed_origins() -> list[str]:
    raw = os.environ.get("APP_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return list(DEFAULT_DEV_ORIGINS)
    return [o.strip() for o in raw.split(",") if o.strip()]


def max_body_bytes() -> int:
    try:
        return max(1024, int(os.environ.get("APP_MAX_BODY_BYTES", str(4 * 1024 * 1024))))
    except ValueError:
        return 4 * 1024 * 1024


def rate_limit_per_min() -> int:
    try:
        return max(1, int(os.environ.get("APP_RATE_LIMIT_PER_MIN", "120")))
    except ValueError:
        return 120


class SlidingWindowLimiter:
    """单进程内存滑动窗口。

    当前部署形态是单机单进程，没必要为此引入 Redis；多 worker 部署时
    每个进程各自计数，等价于上限乘以进程数，README 里如实写明。
    """

    def __init__(self, window: float = 60.0) -> None:
        self.window = window
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        # 每次读配置：测试可用环境变量放宽额度，不用为了改配置重启进程
        limit = rate_limit_per_min()
        now = time.monotonic()
        cutoff = now - self.window
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] < cutoff:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            # 长期运行后清理冷 key，避免字典无界增长
            if len(self._hits) > 4096:
                stale = [k for k, v in self._hits.items() if not v or v[-1] < cutoff]
                for k in stale:
                    self._hits.pop(k, None)
            return True


limiter = SlidingWindowLimiter()
