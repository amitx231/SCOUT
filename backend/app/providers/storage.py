from urllib.parse import quote

import httpx

from app.core.config import settings


class Storage:
    def __init__(self):
        self.remote = bool(settings.supabase_service_role_key and not settings.local_demo)
        self.root = settings.supabase_url.rstrip("/") + "/storage/v1"
        self.headers = {"Authorization": f"Bearer {settings.supabase_service_role_key}",
                        "apikey": settings.supabase_service_role_key}
        self.bucket = "scout-resumes"

    async def request(self, method, path, **kwargs):
        if not settings.supabase_service_role_key or not settings.supabase_url:
            raise RuntimeError("Private storage is not configured")
        async with httpx.AsyncClient(timeout=15) as client:
            result = await client.request(method, self.root + path, headers={**self.headers, **kwargs.pop("headers", {})},
                                          **kwargs)
            result.raise_for_status()
            return result

    async def put(self, path, content, mime):
        await self.request("POST", f"/object/{self.bucket}/{quote(path)}", content=content, headers={"Content-Type": mime})

    async def get(self, path):
        return (await self.request("GET", f"/object/{self.bucket}/{quote(path)}")).content

    async def sign(self, path):
        result = await self.request("POST", f"/object/sign/{self.bucket}/{quote(path)}", json={"expiresIn": 60})
        return self.root + result.json()["signedURL"]

    async def delete(self, paths):
        if paths:
            await self.request("DELETE", f"/object/{self.bucket}", json={"prefixes": paths})
