import { createBrowserClient } from "@supabase/ssr";
import { supabaseKey, supabaseUrl } from "./config";

export function createClient() {
  if (!supabaseUrl || !supabaseKey) throw new Error("Supabase Auth is not configured.");
  return createBrowserClient(supabaseUrl, supabaseKey);
}
