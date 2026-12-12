"use client";
import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ChevronRight, FilePlus2 } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/badge";
import { EmptyState, ErrorState, Loading } from "@/components/ui/feedback";
import { publicationService } from "@/services/api-services";
import { formatDate, platformLabel } from "@/lib/utils";
import type { Platform } from "@/types/api";
import { ProjectSelect } from "@/components/projects/project-select";

function History() {
  const params = useSearchParams(); const [status, setStatus] = useState(params.get("status") ?? ""); const [platform, setPlatform] = useState(""); const [page, setPage] = useState(1); const [projectId, setProjectId] = useState("");
  const queryString = `?page=${page}&per_page=25${status ? `&status=${status}` : ""}${platform ? `&platform=${platform}` : ""}${projectId ? `&project_id=${projectId}` : ""}`;
  const query = useQuery({ queryKey: ["publications", projectId, status, platform, page], queryFn: () => publicationService.list(queryString), refetchInterval: 30_000 });
  return <><PageHeader eyebrow="Suivi persistant" title="Historique des publications" description="Chaque demande et chaque cible conserve son état, ses erreurs et ses transitions dans MySQL." actions={<Link href="/publications/new"><Button><FilePlus2 className="h-4 w-4" />Créer</Button></Link>} />
    <div className="mb-5 flex flex-wrap gap-3"><ProjectSelect value={projectId} onChange={(value) => { setProjectId(value); setPage(1); }} /><select aria-label="Filtrer par statut" className="h-10 rounded-lg border border-line bg-panel px-3 text-sm" value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}><option value="">Tous les statuts</option>{["PENDING", "PROCESSING", "RETRY_PENDING", "PUBLISHED", "FAILED", "CANCELLED"].map((value) => <option key={value}>{value}</option>)}</select><select aria-label="Filtrer par plateforme" className="h-10 rounded-lg border border-line bg-panel px-3 text-sm" value={platform} onChange={(event) => { setPlatform(event.target.value as Platform | ""); setPage(1); }}><option value="">Toutes les plateformes</option><option value="tiktok">TikTok</option><option value="instagram">Instagram</option><option value="facebook">Facebook</option><option value="youtube">YouTube</option><option value="linkedin">LinkedIn</option></select></div>
    {query.isPending ? <Loading /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} /> : !query.data.length ? <EmptyState title="Aucune publication trouvée" description="Créez votre première publication ou modifiez les filtres." /> : <div className="space-y-3">{query.data.map((publication) => <Link href={`/publications/${publication.id}`} key={publication.id}><Card className="group mb-3 p-5 transition hover:border-emerald-500/30"><div className="flex flex-col gap-4 md:flex-row md:items-center"><div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><StatusBadge status={publication.status} /><span className="text-xs text-muted">{formatDate(publication.created_at)}</span>{publication.scheduled_at && publication.status === "PENDING" && <span className="text-xs text-amber-300">Programmée le {formatDate(publication.scheduled_at)}</span>}</div><p className="mt-3 line-clamp-2 text-sm text-slate-200">{publication.global_caption || <span className="italic text-muted">Sans légende globale</span>}</p><div className="mt-3 flex flex-wrap gap-2">{publication.targets.map((target) => <span key={target.id} className="rounded-md bg-white/5 px-2 py-1 text-[11px] text-slate-400">{platformLabel(target.platform)} · {target.status}</span>)}</div></div><ChevronRight className="hidden h-5 w-5 text-slate-600 transition group-hover:text-emerald-400 md:block" /></div></Card></Link>)}</div>}
  </>;
}
export default function PublicationsPage() { return <AppShell><Suspense fallback={<Loading />}><History /></Suspense></AppShell>; }
