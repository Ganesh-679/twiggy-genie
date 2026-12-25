import math
import time

from threading import Lock

from fastapi import HTTPException, Request


class RateLimiter:

    def __init__(self, window_seconds=60):

        self.window_seconds = window_seconds

        self.requests = {}

        self.window_start = time.monotonic()

        self.lock = Lock()

        self.limits = {
            "/api/auth/register": 10,
            "/api/auth/login": 20,
            "/api/eval/token": 120
        }

    def check(self, client_ip: str, endpoint: str):

        limit = self.limits.get(endpoint)

        if limit is None:
            return

        key = (client_ip, endpoint)

        with self.lock:

            now = time.monotonic()

            elapsed = now - self.window_start

            if elapsed >= self.window_seconds:

                self.requests.clear()

                self.window_start = now

                elapsed = 0

            count = self.requests.get(key, 0)

            if count >= limit:

                retry_after = max(
                    1,
                    math.ceil(self.window_seconds - elapsed)
                )

                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please try again later.",
                    headers={
                        "Retry-After": str(retry_after)
                    }
                )

            self.requests[key] = count + 1


limiter = RateLimiter()


def check_rate_limit(request: Request):

    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    endpoint = request.scope["route"].path

    limiter.check(client_ip, endpoint)