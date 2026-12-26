"""Small read-only smoke test for the combined service, no credentials required."""
import argparse
from urllib.parse import urlsplit
import httpx


def main():
    p = argparse.ArgumentParser()
    p.add_argument("origin")
    origin = p.parse_args().origin.rstrip("/")
    url = urlsplit(origin)
    if not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
        raise SystemExit("Use the service origin only")
    if url.scheme != "https" and not (url.scheme == "http" and url.hostname in {"127.0.0.1","localhost"}):
        raise SystemExit("Use HTTPS outside localhost")
    with httpx.Client(base_url=origin, timeout=60, trust_env=False) as c:
        for path in ("/", "/health", "/ready", "/biryani.webp", "/plates/1.webp"):
            response = c.get(path)
            response.raise_for_status()
            if path == "/" and 'id="root"' not in response.text:
                raise SystemExit("Expected the React page")
            if path == "/ready" and response.json().get("status") != "ready":
                raise SystemExit("Database readiness check failed")
            print(path, response.status_code)
        for path in ("/api/cart", "/api/chat", "/mcp"):
            r = c.get(path) if path == "/api/cart" else c.post(path, json={"message":"hello"})
            if r.status_code not in (401, 403) or "no-store" not in r.headers.get("cache-control",""):
                raise SystemExit(f"Unexpected authentication or cache response at {path}: {r.status_code}")
            print(path, r.status_code, "access denied as expected")


if __name__ == "__main__":
    main()
