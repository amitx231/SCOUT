import type { NextRequest } from "next/server";
import { updateSession } from "@/utils/supabase/middleware";

export const config = { matcher: ["/", "/login", "/register", "/api/:path*"] };

export function proxy(request: NextRequest) {
  return updateSession(request);
}
