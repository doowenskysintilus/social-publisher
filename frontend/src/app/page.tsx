"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ProjectSelect } from "@/components/projects/project-select";
import { Activity, ArrowUpRight, CheckCircle2, FilePlus2, History, Share2, XCircle } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { ErrorState, Loading } from "@/components/ui/feedback";
import { StatusBadge } from "@/components/ui/badge";
import { dashboardService } from "@/services/api-services";
import { formatDate, platformLabel } from "@/lib/utils";
import type { PublicationStatus } from "@/types/api";

function Dashboard() {
  const [projectId, setProjectId] = useState("");
  const query = useQuery({ queryKey: ["dashboard", projectId], queryFn: () => dashboardService.get(projectId), refetchInterval: 30_000 });
  const live = useQuery({ queryKey: ["health", "live"], queryFn: dashboardService.live, refetchInterval: 30_000 });
  const ready = useQuery({ queryKey: ["health", "ready"], queryFn: dashboardService.ready, retry: false, refetchInterval: 30_000 });
  return <><PageHeader eyebrow="Vue d’ensemble" title="Votre activité de publication" description="Mesures réelles issues de votre base locale et état de chaque cible de publication." actions={<div className="flex flex-wrap gap-3"><ProjectSelect value={projectId} onChange={setProjectId} /><Link href="/publications/new"><Button><FilePlus2 className="h-4 w-4" />Nouvelle publication</Button></Link></div>} />
    <div className="mb-6 grid gap-3 sm:grid-cols-2"><div className="flex items-center gap-3 rounded-lg border border-line bg-panel/70 px-4 py-3"><span className={`h-2 w-2 rounded-full ${live.isSuccess ? "bg-emerald-400" : "bg-rose-400"}`} /><div><p className="text-xs text-muted">API Flask</p><p className="text-sm font-medium">{live.isSuccess ? `Opérationnelle · ${live.data.version}` : live.isLoading ? "Vérification…" : "Indisponible"}</p></div></div><div className="flex items-center gap-3 rounded-lg border border-line bg-panel/70 px-4 py-3"><span className={`h-2 w-2 rounded-full ${ready.isSuccess ? "bg-emerald-400" : "bg-rose-400"}`} /><div><p className="text-xs text-muted">MySQL et stockage</p><p className="text-sm font-medium">{ready.isSuccess ? `Prêts · ${ready.data.checks?.database?.latency_ms ?? "—"} ms` : ready.isLoading ? "Vérification…" : "Non prêts"}</p></div></div></div>
    {query.isPending ? <Loading /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} /> : <><section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[
      { label: "Comptes connectés", value: query.data.connected_accounts, icon: Share2, href: "/accounts" },
      { label: "Publications totales", value: query.data.total_publications, icon: History, href: "/publications" },
      { label: "Publications réussies", value: query.data.successful_publications, icon: CheckCircle2, href: "/publications?status=PUBLISHED" },
      { label: "Publications en échec", value: query.data.failed_publications, icon: XCircle, href: "/publications?status=FAILED" },
    ].map((metric) => <Link href={metric.href} key={metric.label}><Card className="group h-full transition hover:border-emerald-500/30"><CardContent className="flex items-start justify-between"><div><p className="text-sm text-muted">{metric.label}</p><p className="mt-3 text-3xl font-semibold tracking-tight">{metric.value}</p></div><span className="rounded-lg bg-emerald-500/10 p-2 text-emerald-400"><metric.icon className="h-5 w-5" /></span><ArrowUpRight className="h-4 w-4 text-slate-700 transition group-hover:text-emerald-400" /></CardContent></Card></Link>)}</section>
    <section className="mt-6 grid gap-6 xl:grid-cols-3"><Card className="xl:col-span-2"><CardHeader><CardTitle>Activité récente</CardTitle></CardHeader><CardContent>{query.data.recent_activity.length ? <div className="space-y-1">{query.data.recent_activity.map((item) => <div key={item.id} className="flex gap-3 border-b border-line/70 py-3 last:border-0"><span className="mt-1 rounded-md bg-white/5 p-2 text-slate-400"><Activity className="h-4 w-4" /></span><div className="min-w-0 flex-1"><p className="text-sm text-slate-200">{item.message}</p><p className="mt-1 text-xs text-muted">{item.platform ? `${platformLabel(item.platform)} · ` : ""}{formatDate(item.created_at)}</p></div></div>)}</div> : <p className="py-8 text-center text-sm text-muted">Aucune activité. Vos transitions de publication apparaîtront ici.</p>}</CardContent></Card>
    <div className="space-y-6"><Card><CardHeader><CardTitle>Répartition par plateforme</CardTitle></CardHeader><CardContent className="space-y-4">{Object.entries(query.data.platform_distribution).map(([platform, count]) => { const max = Math.max(1, ...Object.values(query.data.platform_distribution)); return <div key={platform}><div className="mb-1.5 flex justify-between text-xs"><span>{platformLabel(platform)}</span><span className="text-muted">{count}</span></div><div className="h-1.5 overflow-hidden rounded-full bg-white/5"><div className="h-full rounded-full bg-emerald-500" style={{ width: `${count ? Math.max(8, count / max * 100) : 0}%` }} /></div></div>; })}</CardContent></Card><Card><CardHeader><CardTitle>Statut des cibles</CardTitle></CardHeader><CardContent className="flex flex-wrap gap-2">{Object.entries(query.data.publication_status).filter(([, count]) => count > 0).map(([status, count]) => <div key={status} className="flex items-center gap-2"><StatusBadge status={status as PublicationStatus} /><span className="text-xs text-muted">{count}</span></div>)}{Object.values(query.data.publication_status).every((count) => count === 0) && <p className="text-sm text-muted">Aucune cible enregistrée.</p>}</CardContent></Card></div></section></>}
  </>;
}
export default function DashboardPage() { return <AppShell><Dashboard /></AppShell>; }
