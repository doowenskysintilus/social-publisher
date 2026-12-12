"use client";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Clock3, RotateCcw } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/badge";
import { ErrorState, Loading } from "@/components/ui/feedback";
import { publicationService } from "@/services/api-services";
import { formatDate, platformLabel } from "@/lib/utils";
import type { PublicationTarget } from "@/types/api";

function Details() {
  const params = useParams<{ id: string }>(); const id = params.id; const client = useQueryClient();
  const publication = useQuery({ queryKey: ["publication", id], queryFn: () => publicationService.get(id), refetchInterval: (query) => query.state.data?.status === "PUBLISHED" || query.state.data?.status === "FAILED" || query.state.data?.status === "CANCELLED" ? false : 10_000 });
  const logs = useQuery({ queryKey: ["publication", id, "logs"], queryFn: () => publicationService.logs(id), refetchInterval: 15_000 });
  const refresh = () => { void client.invalidateQueries({ queryKey: ["publication", id] }); void client.invalidateQueries({ queryKey: ["publications"] }); void client.invalidateQueries({ queryKey: ["dashboard"] }); };
  const cancel = useMutation({ mutationFn: () => publicationService.cancel(id), onSuccess: refresh });
  const retry = useMutation({ mutationFn: (target: PublicationTarget) => publicationService.retry(id, target.id), onSuccess: refresh });
  if (publication.isPending) return <Loading />;
  if (publication.isError) return <ErrorState error={publication.error} retry={publication.refetch} />;
  const data = publication.data;
  return <><PageHeader eyebrow="Publication" title={`Détails · ${id.slice(0, 8)}`} description={`Créée le ${formatDate(data.created_at)} · clé ${data.idempotency_key}`} actions={<Button variant="secondary" onClick={() => { if (window.confirm("Annuler les cibles encore en file ? Les opérations distantes déjà initiées ne sont pas annulées.")) cancel.mutate(); }} loading={cancel.isPending}><Ban className="h-4 w-4" />Annuler les cibles en file</Button>} />
    {cancel.isError && <div className="mb-4"><ErrorState error={cancel.error} /></div>}{retry.isError && <div className="mb-4"><ErrorState error={retry.error} /></div>}
    <div className="mb-6 grid gap-6 lg:grid-cols-[1fr_320px]"><Card><CardHeader className="flex flex-row items-center justify-between"><CardTitle>Contenu global</CardTitle><StatusBadge status={data.status} /></CardHeader><CardContent><p className="whitespace-pre-wrap text-sm leading-6 text-slate-300">{data.global_caption || "Aucune légende globale."}</p><p className="mt-3 text-sm text-emerald-400">{data.hashtags.map((tag) => `#${tag}`).join(" ")}</p></CardContent></Card><Card><CardHeader><CardTitle>Suivi</CardTitle></CardHeader><CardContent className="space-y-3 text-sm"><div className="flex justify-between"><span className="text-muted">Cibles</span><span>{data.targets.length}</span></div><div className="flex justify-between"><span className="text-muted">Création</span><span>{formatDate(data.created_at)}</span></div><div className="flex justify-between"><span className="text-muted">Fin</span><span>{formatDate(data.completed_at)}</span></div></CardContent></Card></div>
    <section className="space-y-4"><h2 className="text-lg font-semibold">Statut indépendant des plateformes</h2>{data.targets.map((target) => <Card key={target.id}><CardContent><div className="flex flex-col gap-4 lg:flex-row lg:items-start"><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><h3 className="font-medium">{target.account?.display_name ?? platformLabel(target.platform)}</h3><StatusBadge status={target.status} /></div><p className="mt-1 text-xs text-muted">{platformLabel(target.platform)} · tentative {target.attempt_count}/{target.max_attempts}</p><p className="mt-3 whitespace-pre-wrap text-sm text-slate-300">{target.caption || target.title || "—"}</p>{target.last_error_message && <div className="mt-3 rounded-lg border border-rose-500/20 bg-rose-500/5 p-3 text-sm text-rose-300"><strong>{target.last_error_code}</strong> · {target.last_error_message}</div>}<dl className="mt-4 grid gap-3 text-xs sm:grid-cols-3"><div><dt className="text-slate-600">Statut distant</dt><dd className="mt-1 text-slate-300">{target.remote_status ?? "—"}</dd></div><div><dt className="text-slate-600">ID distant</dt><dd className="mt-1 break-all text-slate-300">{target.remote_post_id ?? "Non disponible"}</dd></div><div><dt className="text-slate-600">Prochaine action</dt><dd className="mt-1 text-slate-300">{formatDate(target.next_retry_at)}</dd></div></dl></div>{target.status === "FAILED" && <Button variant="secondary" size="sm" onClick={() => { if (window.confirm("Créer une nouvelle tentative pour cette seule cible ? Les autres plateformes ne seront pas rejouées.")) retry.mutate(target); }} loading={retry.isPending}><RotateCcw className="h-4 w-4" />Retenter</Button>}</div></CardContent></Card>)}</section>
    <Card className="mt-8"><CardHeader><CardTitle className="flex items-center gap-2"><Clock3 className="h-4 w-4" />Journal des transitions</CardTitle></CardHeader><CardContent>{logs.isPending ? <Loading /> : logs.isError ? <ErrorState error={logs.error} retry={logs.refetch} /> : <ol className="relative ml-2 space-y-5 border-l border-line pl-5">{logs.data.map((log) => <li key={log.id} className="relative"><span className={`absolute -left-[27px] top-1 h-2.5 w-2.5 rounded-full ${log.level === "WARNING" || log.level === "ERROR" ? "bg-amber-400" : "bg-emerald-400"}`} /><p className="text-sm text-slate-200">{log.message}</p><p className="mt-1 text-xs text-muted">{log.event} · {formatDate(log.created_at)}</p>{Object.keys(log.details).length > 0 && <pre className="mt-2 max-w-full overflow-auto rounded bg-black/30 p-2 text-[11px] text-slate-500">{JSON.stringify(log.details, null, 2)}</pre>}</li>)}</ol>}</CardContent></Card>
  </>;
}
export default function PublicationDetailsPage() { return <AppShell><Details /></AppShell>; }
