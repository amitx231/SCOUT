import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { Scout } from "@/features/scout";
import { hasSupabaseSession } from "@/utils/supabase/config";

export default async function Home() {
  const hosted = Boolean(process.env.VERCEL || process.env.VERCEL_ENV);
  if (hosted) {
    const store = await cookies();
    if (!store.has("scout_session") && !hasSupabaseSession(store.getAll())) redirect("/login");
  }
  return <Scout hosted={hosted} />;
}
