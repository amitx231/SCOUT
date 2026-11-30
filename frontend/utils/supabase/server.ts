import { createServerClient } from "@supabase/ssr";
import type { cookies } from "next/headers";
import { supabaseKey, supabaseUrl } from "./config";

export function createClient(store: Awaited<ReturnType<typeof cookies>>) {
  if (!supabaseUrl || !supabaseKey) return null;
  return createServerClient(supabaseUrl, supabaseKey, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: (values) => {
        try {
          values.forEach(({ name, value, options }) => store.set(name, value, options));
        } catch {
          // Server components read cookies. Proxy and route handlers persist refreshed sessions.
        }
      },
    },
  });
}
