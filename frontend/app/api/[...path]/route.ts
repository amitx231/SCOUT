import { headers, cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";
import { createClient } from "@/utils/supabase/server";
import { hasSupabaseSession } from "@/utils/supabase/config";

const forwarded = ["content-type", "origin", "x-scout-request", "x-scout-workspace"];
const responseHeaders = ["content-type", "content-disposition", "retry-after", "x-content-type-options"];
const hosted = Boolean(process.env.VERCEL || process.env.VERCEL_ENV);

async function requestApi(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const api = process.env.API_INTERNAL_URL ?? (hosted ? null : "http://127.0.0.1:8000");
  if (!api) {
    return NextResponse.json({ detail: "Scout's hosted database API is being connected." }, { status: 503 });
  }
  const { path } = await context.params;
  const url = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, api);
  url.search = request.nextUrl.search;
  const requestHeaders = await headers();
  const outgoing = new Headers();
  for (const key of forwarded) {
    const value = requestHeaders.get(key);
    if (value) outgoing.set(key, value);
  }
  const store = await cookies();
  const scoutCookies = store.getAll().filter(({ name }) => name === "scout_session" || name === "scout_refresh");
  if (scoutCookies.length) outgoing.set("cookie", scoutCookies.map(({ name, value }) => `${name}=${encodeURIComponent(value)}`).join("; "));
  if (hosted && hasSupabaseSession(store.getAll())) {
    const client = createClient(store);
    // The API verifies this token with Supabase before assigning any workspace identity.
    const session = (await client?.auth.getSession())?.data.session;
    if (session) outgoing.set("authorization", `Bearer ${session.access_token}`);
  }
  const write = !["GET", "HEAD"].includes(request.method);
  if (Number(requestHeaders.get("content-length") ?? 0) > 9 * 1024 * 1024) {
    return NextResponse.json({ detail: "Request is too large" }, { status: 413 });
  }
  try {
    const body = write ? await request.arrayBuffer() : undefined;
    if (body) outgoing.set("content-length", String(body.byteLength));
    const response = await fetch(url, {
      method: request.method, headers: outgoing, body, redirect: "manual", cache: "no-store",
    });
    const responseInit = new Headers({ "cache-control": "no-store" });
    for (const key of responseHeaders) {
      const value = response.headers.get(key);
      if (value) responseInit.set(key, value);
    }
    for (const cookie of response.headers.getSetCookie()) responseInit.append("set-cookie", cookie);
    return new Response(response.body, { status: response.status, headers: responseInit });
  } catch {
    return NextResponse.json({ detail: "Scout's API is unavailable." }, { status: 503 });
  }
}

export { requestApi as GET, requestApi as POST, requestApi as PUT, requestApi as PATCH, requestApi as DELETE };
