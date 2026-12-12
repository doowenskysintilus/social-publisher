"use client";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { ErrorState, Loading } from "@/components/ui/feedback";
import { settingsService } from "@/services/api-services";

function ApplicationSettings() {
  const client = useQueryClient(); const [draft, setName] = useState<string | null>(null); const [message, setMessage] = useState(""); const query = useQuery({ queryKey: ["settings", "application"], queryFn: settingsService.application });
  const name = draft ?? query.data?.display_name ?? "";
  const save = useMutation({ mutationFn: () => settingsService.updateApplication(name), onSuccess: () => { setMessage("Réglages enregistrés."); void client.invalidateQueries({ queryKey: ["auth", "me"] }); }, onError: (error) => setMessage(error instanceof Error ? error.message : "Enregistrement impossible.") });
  if (query.isPending) return <Loading />;
  if (query.isError) return <ErrorState error={query.error} retry={query.refetch} />;
  return <><PageHeader eyebrow="Préférences" title="Paramètres de l’application" description="Informations du compte local. Les secrets applicatifs et clés API restent exclusivement dans le fichier d’environnement du serveur." /><Card className="max-w-2xl"><CardHeader><CardTitle>Profil local</CardTitle></CardHeader><CardContent><form className="space-y-5" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}><Field label="Adresse e-mail" hint="L’adresse de connexion n’est pas modifiable dans cette version."><Input value={query.data.email} disabled /></Field><Field label="Nom affiché"><Input value={name} onChange={(event) => setName(event.target.value)} minLength={2} maxLength={100} required /></Field>{message && <p className="text-sm text-slate-300" role="status">{message}</p>}<Button type="submit" loading={save.isPending}><Save className="h-4 w-4" />Enregistrer</Button></form></CardContent></Card><Card className="mt-6 max-w-2xl"><CardHeader><CardTitle>Sécurité opérationnelle</CardTitle></CardHeader><CardContent className="text-sm leading-6 text-muted"><p>Les cookies JWT sont HttpOnly et protégés par CSRF. Les jetons sociaux sont chiffrés avec Fernet dans MySQL. En production, activez HTTPS, des cookies Secure et une URL de média publique dédiée.</p></CardContent></Card></>;
}
export default function ApplicationSettingsPage() { return <AppShell><ApplicationSettings /></AppShell>; }
