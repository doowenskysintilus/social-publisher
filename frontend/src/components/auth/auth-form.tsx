"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { BarChart3 } from "lucide-react";
import { authService } from "@/services/api-services";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ApiError } from "@/lib/api";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter(); const client = useQueryClient(); const [error, setError] = useState(""); const [loading, setLoading] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) { event.preventDefault(); setError(""); setLoading(true); const form = new FormData(event.currentTarget); try { const email = String(form.get("email")); const password = String(form.get("password")); const session = mode === "login" ? await authService.login({ email, password }) : await authService.register({ email, password, display_name: String(form.get("display_name")) }); client.setQueryData(["auth", "me"], session.user); router.replace("/"); } catch (reason) { setError(reason instanceof ApiError ? reason.message : "Connexion impossible."); } finally { setLoading(false); } }
  return <main className="flex min-h-screen items-center justify-center bg-dashboard-glow p-4"><div className="w-full max-w-md"><div className="mb-8 text-center"><span className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-500 text-slate-950"><BarChart3 /></span><h1 className="text-2xl font-semibold">Social Publisher</h1><p className="mt-2 text-sm text-muted">{mode === "login" ? "Accédez à votre espace de publication." : "Créez votre compte local sécurisé."}</p></div><form onSubmit={submit} className="space-y-5 rounded-2xl border border-line bg-panel p-6 shadow-panel">{mode === "register" && <Field label="Nom affiché"><Input name="display_name" minLength={2} maxLength={100} required autoComplete="name" /></Field>}<Field label="Adresse e-mail"><Input name="email" type="email" required autoComplete="email" /></Field><Field label="Mot de passe" hint={mode === "register" ? "12 caractères minimum, avec lettres et chiffres." : undefined}><Input name="password" type="password" minLength={mode === "register" ? 12 : 1} maxLength={128} required autoComplete={mode === "login" ? "current-password" : "new-password"} /></Field>{error && <p className="rounded-lg border border-rose-500/20 bg-rose-500/10 p-3 text-sm text-rose-300" role="alert">{error}</p>}<Button type="submit" className="w-full" loading={loading}>{mode === "login" ? "Se connecter" : "Créer le compte"}</Button><p className="text-center text-sm text-muted">{mode === "login" ? <>Pas encore de compte ? <Link className="text-emerald-400 hover:underline" href="/register">Inscription</Link></> : <>Déjà inscrit ? <Link className="text-emerald-400 hover:underline" href="/login">Connexion</Link></>}</p></form><p className="mt-5 text-center text-xs leading-5 text-slate-600">Vos comptes sociaux sont ensuite reliés exclusivement via leurs flux OAuth officiels.</p></div></main>;
}
