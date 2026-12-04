"""Browser policy for the same-origin release artifact."""

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' blob: data:; font-src 'self'; connect-src 'self'; "
    "worker-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


class SecurityHeaders:
    def __init__(self, app, enforce_csp=False):
        self.app = app
        self.enforce_csp = enforce_csp

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def with_headers(message):
            if message["type"] == "http.response.start":
                policy = {
                    b"x-content-type-options": b"nosniff",
                    b"x-frame-options": b"DENY",
                    b"referrer-policy": b"no-referrer",
                    b"permissions-policy": b"camera=(), microphone=(), geolocation=()",
                }
                if scope["path"].startswith("/api/"):
                    policy[b"cache-control"] = b"no-store"
                if self.enforce_csp:
                    policy[b"content-security-policy"] = CSP.encode("ascii")
                message["headers"] = [(key, value) for key, value in message.get("headers", []) if key not in policy]
                message["headers"].extend(policy.items())
            await send(message)

        await self.app(scope, receive, with_headers)
