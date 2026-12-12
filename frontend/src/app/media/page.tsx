"use client";
import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileUp, Film, Search, Trash2, UploadCloud } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, ErrorState, Loading } from "@/components/ui/feedback";
import { Input } from "@/components/ui/input";
import { mediaService } from "@/services/api-services";
import { mediaUrl } from "@/lib/api";
import { formatBytes, formatDate, formatDuration } from "@/lib/utils";
import type { MediaType } from "@/types/api";

function MediaLibrary() {
  const client = useQueryClient(); const input = useRef<HTMLInputElement>(null); const [search, setSearch] = useState(""); const [type, setType] = useState<MediaType | "">(""); const [message, setMessage] = useState("");
  const queryString = `?page=1&per_page=60${search ? `&search=${encodeURIComponent(search)}` : ""}${type ? `&type=${type}` : ""}`;
  const query = useQuery({ queryKey: ["media", search, type], queryFn: () => mediaService.list(queryString) });
  const upload = useMutation({ mutationFn: mediaService.upload, onSuccess: () => { setMessage("Média inspecté et ajouté à la bibliothèque."); void client.invalidateQueries({ queryKey: ["media"] }); }, onError: (error) => setMessage(error instanceof Error ? error.message : "Upload impossible.") });
  const remove = useMutation({ mutationFn: mediaService.remove, onSuccess: (result) => { setMessage(result.warnings.length ? "Média supprimé ; le fichier local était déjà absent." : "Média supprimé."); void client.invalidateQueries({ queryKey: ["media"] }); }, onError: (error) => setMessage(error instanceof Error ? error.message : "Suppression impossible.") });
  return <><PageHeader eyebrow="Stockage local" title="Médiathèque" description="Images et vidéos inspectées, mesurées et dotées d’une miniature. Les fichiers originaux restent sur votre stockage local." actions={<Button onClick={() => input.current?.click()} loading={upload.isPending}><UploadCloud className="h-4 w-4" />Uploader</Button>} />
    <input ref={input} type="file" className="hidden" accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.webm" onChange={(event) => { const file = event.target.files?.[0]; if (file) upload.mutate(file); event.target.value = ""; }} />
    <div className="mb-5 flex flex-col gap-3 sm:flex-row"><div className="relative flex-1"><Search className="absolute left-3 top-3 h-4 w-4 text-slate-600" /><Input className="pl-9" placeholder="Rechercher un fichier…" value={search} onChange={(event) => setSearch(event.target.value)} /></div><select aria-label="Filtrer par type" className="h-10 rounded-lg border border-line bg-panel px-3 text-sm" value={type} onChange={(event) => setType(event.target.value as MediaType | "")}><option value="">Tous les types</option><option value="IMAGE">Images</option><option value="VIDEO">Vidéos</option></select></div>
    {message && <p className="mb-5 rounded-lg border border-line bg-panel p-3 text-sm text-slate-300" role="status">{message}</p>}
    {query.isPending ? <Loading /> : query.isError ? <ErrorState error={query.error} retry={query.refetch} /> : !query.data.length ? <EmptyState title="Aucun média" description="Ajoutez une image JPEG, PNG, WebP ou une vidéo MP4, MOV, WebM." action={<Button onClick={() => input.current?.click()}><FileUp className="h-4 w-4" />Choisir un fichier</Button>} /> : <div className="grid gap-5 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">{query.data.map((media) => <Card key={media.id} className="overflow-hidden"><div className="relative aspect-video bg-black">{media.media_type === "VIDEO" ? <video className="h-full w-full object-contain" src={mediaUrl(media.url)} poster={mediaUrl(media.thumbnail_url)} controls preload="metadata" crossOrigin="use-credentials" /> : <img className="h-full w-full object-cover" src={mediaUrl(media.thumbnail_url ?? media.url)} alt={media.original_filename} loading="lazy" crossOrigin="use-credentials" />}<span className="absolute left-2 top-2 rounded bg-black/70 px-2 py-1 text-[10px] font-medium">{media.media_type === "VIDEO" ? <Film className="mr-1 inline h-3 w-3" /> : null}{media.media_type}</span></div><CardContent className="space-y-3"><div><h2 className="truncate text-sm font-medium" title={media.original_filename}>{media.original_filename}</h2><p className="mt-1 text-xs text-muted">{formatDate(media.created_at)}</p></div><dl className="grid grid-cols-3 gap-2 text-xs"><div><dt className="text-slate-600">Taille</dt><dd className="mt-1 text-slate-300">{formatBytes(media.byte_size)}</dd></div><div><dt className="text-slate-600">Dimensions</dt><dd className="mt-1 text-slate-300">{media.width && media.height ? `${media.width}×${media.height}` : "—"}</dd></div><div><dt className="text-slate-600">Durée</dt><dd className="mt-1 text-slate-300">{formatDuration(media.duration_ms)}</dd></div></dl><div className="flex items-center justify-between border-t border-line pt-3"><span className="text-xs text-muted">{media.mime_type}</span><Button size="icon" variant="ghost" aria-label={`Supprimer ${media.original_filename}`} onClick={() => { if (window.confirm("Supprimer ce média de la bibliothèque ?")) remove.mutate(media.id); }}><Trash2 className="h-4 w-4 text-rose-400" /></Button></div></CardContent></Card>)}</div>}
  </>;
}
export default function MediaPage() { return <AppShell><MediaLibrary /></AppShell>; }
