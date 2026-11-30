import { AuthPage } from "@/features/auth-page";

export default async function Login({ searchParams }: { searchParams: Promise<{ confirmation?: string }> }) {
  const { confirmation } = await searchParams;
  return <AuthPage mode="login" confirmationFailed={confirmation === "failed"} />;
}
