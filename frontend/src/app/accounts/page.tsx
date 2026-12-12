"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, RotateCcw, Share2, Trash2 } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState, ErrorState, Loading } from "@/components/ui/feedback";
import { accountService } from "@/services/api-services";
import { formatDate, platformLabel } from "@/lib/utils";
import type { Platform, SocialAccount } from "@/types/api";

const platforms: Array<{ id: Platform; color: string; note: string }> = [
  { id: "tiktok", color: "from-cyan-400 to-fuchsia-500", note: "video.publish · audit requis pour le public" },
  { id: "instagram", color: "from-fuchsia-500 to-orange-400", note: "Compte professionnel · Unified Login" },
  { id: "facebook", color: "from-blue-500 to-blue-700", note: "Pages avec tâche CREATE_CONTENT" },
  { id: "youtube", color: "from-rose-500 to-red-700", note: "Chaîne · youtube.upload" },
  { id: "linkedin", color: "from-sky-500 to-sky-800", note: "Profil · pages entreprise sur autorisation" },
];
function Accounts() {
  const client = useQueryClient(); const params = useSearchParams(); const [actionId, setActionId] = useState(""); const [message, setMessage] = useState(params.get("oauth") === "connected" ? `Connexion ${platformLabel(params.get("platform") ?? "")} réussie.` : params.get("oauth") === "error" ? `Échec OAuth : ${params.get("code")}.` : "");
  const query = useQuery({ queryKey: ["accounts"], queryFn: accountService.list });
  const invalidate = () => { void client.invalidateQueries({ queryKey: ["accounts"] }); void client.invalidateQueries({ queryKey: ["dashboard"] }); };
  const mutation = useMutation({ mutationFn: async ({ action, account }: { action: "refresh" | "sync" | "disconnect"; account: SocialAccount }) => { setActionId(account.id); if (action === "refresh") return accountService.refresh(account.id); if (action === "sync") return accountService.sync(account.id); return accountService.disconnect(account.id); }, onSuccess: (_, variables) => { setMessage(variables.action === "disconnect" ? "Compte déconnecté localement." : "Synchronisation terminée."); invalidate(); }, onError: (error) => setMessage(error instanceof Error ? error.message : "Action impossible."), onSettled: () => setActionId("") });
  async function connect(platform: Platform) { setMessage(""); try { window.location.assign(await accountService.authorize(platform)); } catch (error) { setMessage(error instanceof Error ? error.message : "OAuth indisponible."); } }
  return <><PageHeader eyebrow="Connexions OAuth" title="Comptes sociaux" description="Connectez vos propres comptes professionnels. Les jetons restent chiffrés côté backend et ne sont jamais envoyés au navigateur." />
    {message && <div className="mb-5 rounded-lg border border-sky-500/20 bg-sky-500/5 p-3 text-sm text-sky-200" role="status">{message}</div>}
    <section className="mb-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-5">{platforms.map((platform) => <Card key={platform.id}><CardContent><span className={`mb-4 flex h-10 w-10 items-center justify-center rounded-lg bg-gradient-to-br ${platform.color} text-sm font-bold text-white`}>{platformLabel(platform.id).slice(0, 2)}</span><h2 className="font-semibold">{platformLabel(platform.id)}</h2><p className="mt-1 min-h-10 text-xs leading-5 text-muted">{platform.note}</p><Button variant="secondary" className="mt-4 w-full" onClick={() => connect(platform.id)}>Connecter</Button></CardContent></Card>)}</section>
    <h2 className="mb-4 text-lg font-semibold">Comptes connectés</h2>{query.isPending ? <Loading /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} /> : !query.data.length ? <EmptyState title="Aucun compte connecté" description="Utilisez une carte ci-dessus pour démarrer le flux OAuth officiel correspondant." /> : <div className="grid gap-4 lg:grid-cols-2">{query.data.map((account) => <Card key={account.id}><CardContent><div className="flex items-start gap-4">{account.avatar_url ? <img src={account.avatar_url} alt="" className="h-12 w-12 rounded-full object-cover" referrerPolicy="no-referrer" /> : <span className="flex h-12 w-12 items-center justify-center rounded-full bg-white/5"><Share2 /></span>}<div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><h3 className="truncate font-medium">{account.display_name}</h3><Badge className={account.status === "CONNECTED" ? "text-emerald-300" : "text-amber-300"}>{account.status}</Badge></div><p className="mt-1 text-sm text-muted">{platformLabel(account.platform)}{account.username ? ` · ${account.username}` : ""}</p><p className="mt-2 text-xs text-slate-600">ID : {account.platform_account_id}</p><p className="mt-1 text-xs text-muted">Connecté le {formatDate(account.connected_at)}</p></div></div>{account.last_error && <p className="mt-3 text-xs text-rose-300">{account.last_error}</p>}<div className="mt-4 flex flex-wrap gap-2 border-t border-line pt-4"><Button size="sm" variant="secondary" loading={actionId === account.id && mutation.isPending} onClick={() => mutation.mutate({ action: "sync", account })}><RefreshCw className="h-3.5 w-3.5" />Synchroniser</Button><Button size="sm" variant="secondary" onClick={() => connect(account.platform)}><RotateCcw className="h-3.5 w-3.5" />Réautoriser</Button><Button size="sm" variant="secondary" onClick={() => mutation.mutate({ action: "refresh", account })}>Rafraîchir le jeton</Button><Button size="sm" variant="destructive" onClick={() => { if (window.confirm("Déconnecter ce compte et supprimer ses jetons locaux ?")) mutation.mutate({ action: "disconnect", account }); }}><Trash2 className="h-3.5 w-3.5" />Déconnecter</Button></div></CardContent></Card>)}</div>}
  </>;
}
export default function AccountsPage() { return <AppShell><Suspense fallback={<Loading />}><Accounts /></Suspense></AppShell>; }
