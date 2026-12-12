"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { z } from "zod";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Eye, Send, ShieldCheck } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/input";
import { ErrorState, Loading } from "@/components/ui/feedback";
import { Badge } from "@/components/ui/badge";
import { accountService, mediaService, projectService, publicationService, settingsService } from "@/services/api-services";
import { ProjectSelect } from "@/components/projects/project-select";
import { mediaUrl } from "@/lib/api";
import { parseTags, platformLabel } from "@/lib/utils";
import type { PlatformSetting, PublicationInput, SocialAccount, ValidationResult } from "@/types/api";

const targetSchema = z.object({ selected: z.boolean(), caption: z.string().max(20000), title: z.string().max(500), description: z.string().max(20000), hashtags: z.string(), privacy: z.string(), categoryId: z.string(), madeForKids: z.boolean(), disableComments: z.boolean(), disableDuet: z.boolean(), disableStitch: z.boolean(), mediaType: z.string(), carouselMediaIds: z.array(z.string()) });
const schema = z.object({ mediaId: z.string(), globalCaption: z.string().max(20000), globalHashtags: z.string(), targets: z.record(targetSchema) });
type FormValues = z.infer<typeof schema>;
type TargetValues = z.infer<typeof targetSchema>;
const emptyTarget = (): TargetValues => ({ selected: false, caption: "", title: "", description: "", hashtags: "", privacy: "SELF_ONLY", categoryId: "22", madeForKids: false, disableComments: false, disableDuet: false, disableStitch: false, mediaType: "REELS", carouselMediaIds: [] });

/** Starting values of a destination, taken from the saved platform settings. */
function targetDefaults(account: SocialAccount, settings: PlatformSetting[]): TargetValues {
  const saved = settings.find((item) => item.platform === account.platform)?.settings ?? {};
  const base = emptyTarget();
  return {
    ...base,
    privacy: String(saved.privacyStatus ?? saved.privacy_level ?? saved.visibility ?? (account.platform === "youtube" ? "private" : account.platform === "linkedin" ? "PUBLIC" : base.privacy)),
    categoryId: String(saved.categoryId ?? base.categoryId),
    madeForKids: Boolean(saved.madeForKids),
    disableComments: Boolean(saved.disable_comment),
    disableDuet: Boolean(saved.disable_duet),
    disableStitch: Boolean(saved.disable_stitch),
    mediaType: String(saved.media_type ?? base.mediaType),
  };
}

/** YouTube needs a short title: use the first line of the caption when none is typed. */
const titleFrom = (caption: string) => (caption.trim().split("\n")[0] ?? "").slice(0, 100);

function payloadFor(values: FormValues, accounts: SocialAccount[]): PublicationInput {
  const selected = accounts.filter((account) => values.targets[account.id]?.selected);
  const carouselFirst = selected.flatMap((account) => values.targets[account.id]?.carouselMediaIds ?? [])[0];
  const mediaId = values.mediaId || carouselFirst || null;
  return { media_id: mediaId, global_caption: values.globalCaption, hashtags: parseTags(values.globalHashtags), targets: selected.map((account) => {
    const target = values.targets[account.id]!;
    const metadata: Record<string, unknown> = {};
    if (account.platform === "youtube") Object.assign(metadata, { privacyStatus: target.privacy === "SELF_ONLY" ? "private" : target.privacy, categoryId: target.categoryId, madeForKids: target.madeForKids });
    if (account.platform === "linkedin") metadata.visibility = target.privacy;
    if (account.platform === "tiktok") Object.assign(metadata, { privacy_level: target.privacy, disable_comment: target.disableComments, disable_duet: target.disableDuet, disable_stitch: target.disableStitch });
    if (account.platform === "instagram") { metadata.media_type = target.mediaType; const ids = [...new Set([mediaId, ...target.carouselMediaIds].filter((id): id is string => Boolean(id)))]; if (target.carouselMediaIds.length) metadata.carousel_media_ids = ids; }
    return { social_account_id: account.id, caption: target.caption || values.globalCaption, title: target.title || (account.platform === "youtube" ? titleFrom(target.caption || values.globalCaption) || undefined : undefined), description: target.description || undefined, hashtags: target.hashtags.trim() ? parseTags(target.hashtags) : parseTags(values.globalHashtags), platform_metadata: metadata };
  }) };
}

function Composer() {
  const router = useRouter(); const idempotencyKey = useRef(crypto.randomUUID()); const [validation, setValidation] = useState<ValidationResult | null>(null); const [formError, setFormError] = useState("");
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: accountService.list });
  const projects = useQuery({ queryKey: ["projects"], queryFn: projectService.list });
  const settings = useQuery({ queryKey: ["settings", "platforms"], queryFn: settingsService.platforms });
  const [projectId, setProjectId] = useState("");
  const [scheduledAt, setScheduledAt] = useState("");
  const project = projects.data?.find((item) => item.id === projectId);
  const pages = useMemo(() => (accounts.data ?? []).filter((account) => !project || project.accounts.some((page) => page.id === account.id)), [accounts.data, project]);
  const connected = pages.filter((account) => account.status === "CONNECTED");
  const payloadWithOptions = (formValues: FormValues): PublicationInput => ({
    ...payloadFor(formValues, pages),
    ...(projectId ? { project_id: projectId } : {}),
    // The input is local time; the API expects UTC.
    ...(scheduledAt ? { scheduled_at: new Date(scheduledAt).toISOString() } : {}),
  });
  const media = useQuery({ queryKey: ["media", "composer"], queryFn: () => mediaService.list("?per_page=100") });
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { mediaId: "", globalCaption: "", globalHashtags: "", targets: {} } });
  const { register, setValue, watch, handleSubmit } = form;
  useEffect(() => { if (!settings.data) return; accounts.data?.forEach((account) => { if (!watch(`targets.${account.id}`)?.privacy) setValue(`targets.${account.id}`, { ...targetDefaults(account, settings.data), selected: Boolean(watch(`targets.${account.id}`)?.selected) }); }); }, [accounts.data, settings.data, setValue, watch]);
  const values = watch();
  // Not memoized: react-hook-form mutates values.targets in place, so a cache would never refresh.
  const selectedAccounts = pages.filter((account) => values.targets[account.id]?.selected);
  const selectedMedia = media.data?.find((item) => item.id === values.mediaId);
  const validateMutation = useMutation({ mutationFn: (payload: PublicationInput) => publicationService.validate(payload), onSuccess: setValidation, onError: (error) => setFormError(error instanceof Error ? error.message : "Validation impossible.") });
  const createMutation = useMutation({ mutationFn: (payload: PublicationInput) => publicationService.create(payload, idempotencyKey.current), onSuccess: (publication) => { idempotencyKey.current = crypto.randomUUID(); router.push(`/publications/${publication.id}`); }, onError: (error) => setFormError(error instanceof Error ? error.message : "Création impossible.") });
  function ensureSelection(payload: PublicationInput) { if (!payload.targets.length) throw new Error("Sélectionnez au moins un compte connecté."); return payload; }
  const validate = handleSubmit((values) => { setFormError(""); setValidation(null); try { validateMutation.mutate(ensureSelection(payloadWithOptions(values))); } catch (error) { setFormError(error instanceof Error ? error.message : "Sélection invalide."); } });
  const submit = handleSubmit((values) => { setFormError(""); try { const payload = ensureSelection(payloadWithOptions(values)); const when = payload.scheduled_at ? `programmée le ${new Date(payload.scheduled_at).toLocaleString("fr-FR")}` : "immédiate"; if (!window.confirm(`Confirmez-vous la publication réelle (${when}) sur ${payload.targets.length} compte(s) via les API officielles ?`)) return; createMutation.mutate(payload); } catch (error) { setFormError(error instanceof Error ? error.message : "Publication invalide."); } });

  if (accounts.isLoading || media.isLoading) return <Loading />;
  if (accounts.isError) return <ErrorState error={accounts.error} retry={accounts.refetch} />;
  return <><PageHeader eyebrow="Composer" title="Nouvelle publication" description="Une demande, des cibles indépendantes : la réussite d’une plateforme n’est jamais rejouée à cause de l’échec d’une autre." />
    <form onSubmit={submit} className="grid gap-6 xl:grid-cols-[1fr_340px]"><div className="space-y-6">
      <Card><CardHeader><CardTitle>1. Contenu principal</CardTitle></CardHeader><CardContent className="space-y-5"><Field label="Média principal" hint="Le texte seul est accepté pour Facebook et LinkedIn. Les carrousels Instagram peuvent utiliser plusieurs médias."><select className="h-10 w-full rounded-lg border border-line bg-[#090e15] px-3 text-sm" {...register("mediaId")}><option value="">Aucun média</option>{media.data?.filter((item) => item.status === "READY").map((item) => <option value={item.id} key={item.id}>{item.media_type === "VIDEO" ? "🎬" : "🖼️"} {item.original_filename}</option>)}</select></Field><Field label="Légende globale"><Textarea rows={4} maxLength={20000} placeholder="Texte à partager…" {...register("globalCaption")} /></Field><Field label="Hashtags globaux" hint="Séparez-les par des virgules ou des retours à la ligne."><Input placeholder="produit, tutoriel, actualité" {...register("globalHashtags")} /></Field></CardContent></Card>
      <Card><CardHeader><CardTitle>2. Comptes de destination</CardTitle></CardHeader><CardContent><div className="mb-4 flex flex-wrap items-center gap-3"><ProjectSelect value={projectId} onChange={(value) => { setProjectId(value); setValidation(null); }} allLabel="Sans projet (toutes les pages)" /><Button type="button" variant="secondary" size="sm" disabled={!connected.length} onClick={() => connected.forEach((account) => setValue(`targets.${account.id}.selected`, true))}>Tous les réseaux</Button><Button type="button" variant="ghost" size="sm" disabled={!selectedAccounts.length} onClick={() => connected.forEach((account) => setValue(`targets.${account.id}.selected`, false))}>Tout désélectionner</Button></div>{connected.length ? <div className="grid gap-3 sm:grid-cols-2">{connected.map((account) => <label key={account.id} className={`flex cursor-pointer items-center gap-3 rounded-lg border p-3 transition ${values.targets[account.id]?.selected ? "border-emerald-500/50 bg-emerald-500/5" : "border-line bg-panel-raised"}`}><input type="checkbox" className="h-4 w-4 accent-emerald-500" {...register(`targets.${account.id}.selected`)} /><div className="min-w-0"><p className="truncate text-sm font-medium">{account.display_name}</p><p className="text-xs text-muted">{platformLabel(account.platform)}</p></div></label>)}</div> : <p className="text-sm text-muted">Connectez d’abord un compte depuis la page Comptes sociaux.</p>}</CardContent></Card>
      {selectedAccounts.map((account) => { const target = values.targets[account.id]!; const result = validation?.targets.find((item) => item.social_account_id === account.id); return <Card key={account.id} className={result ? result.valid ? "border-emerald-500/30" : "border-rose-500/30" : ""}><CardHeader className="flex flex-row items-center justify-between"><CardTitle>Personnalisation · {account.display_name}</CardTitle><Badge>{platformLabel(account.platform)}</Badge></CardHeader><CardContent className="space-y-4"><Field label="Légende personnalisée"><Textarea rows={3} maxLength={20000} {...register(`targets.${account.id}.caption`)} /></Field><Field label="Hashtags personnalisés" hint="Laissez vide pour reprendre les hashtags globaux."><Input {...register(`targets.${account.id}.hashtags`)} /></Field>
        {(account.platform === "youtube" || account.platform === "facebook") && <div className="grid gap-4 sm:grid-cols-2"><Field label="Titre"><Input {...register(`targets.${account.id}.title`)} /></Field><Field label={account.platform === "youtube" ? "Catégorie ID" : "Description"}>{account.platform === "youtube" ? <Input {...register(`targets.${account.id}.categoryId`)} /> : <Input {...register(`targets.${account.id}.description`)} />}</Field></div>}
        {account.platform === "youtube" && <><Field label="Description YouTube"><Textarea rows={3} maxLength={5000} {...register(`targets.${account.id}.description`)} /></Field><div className="grid gap-4 sm:grid-cols-2"><Field label="Confidentialité"><select className="h-10 w-full rounded-lg border border-line bg-[#090e15] px-3 text-sm" {...register(`targets.${account.id}.privacy`)}><option value="private">Privée</option><option value="unlisted">Non répertoriée</option><option value="public">Publique</option></select></Field><label className="mt-7 flex items-center gap-2 text-sm"><input type="checkbox" className="accent-emerald-500" {...register(`targets.${account.id}.madeForKids`)} />Contenu conçu pour les enfants</label></div></>}
        {account.platform === "linkedin" && <Field label="Visibilité"><select className="h-10 w-full rounded-lg border border-line bg-[#090e15] px-3 text-sm" {...register(`targets.${account.id}.privacy`)}><option value="PUBLIC">Publique</option><option value="CONNECTIONS">Relations uniquement</option></select></Field>}
        {account.platform === "tiktok" && <><Field label="Confidentialité"><select className="h-10 w-full rounded-lg border border-line bg-[#090e15] px-3 text-sm" {...register(`targets.${account.id}.privacy`)}><option value="SELF_ONLY">Privée · SELF_ONLY</option><option value="MUTUAL_FOLLOW_FRIENDS">Amis</option><option value="FOLLOWER_OF_CREATOR">Abonnés</option><option value="PUBLIC_TO_EVERYONE">Publique · audit approuvé requis</option></select></Field><div className="flex flex-wrap gap-4 text-sm"><label><input type="checkbox" className="mr-2 accent-emerald-500" {...register(`targets.${account.id}.disableComments`)} />Désactiver commentaires</label><label><input type="checkbox" className="mr-2 accent-emerald-500" {...register(`targets.${account.id}.disableDuet`)} />Désactiver duos</label><label><input type="checkbox" className="mr-2 accent-emerald-500" {...register(`targets.${account.id}.disableStitch`)} />Désactiver collages</label></div></>}
        {account.platform === "instagram" && <><Field label="Format vidéo"><select className="h-10 w-full rounded-lg border border-line bg-[#090e15] px-3 text-sm" {...register(`targets.${account.id}.mediaType`)}><option value="REELS">Reel</option><option value="VIDEO">Vidéo</option></select></Field><Field label="Médias supplémentaires du carrousel" hint="Sélection multiple. Le média principal est inclus automatiquement ; 2 à 20 éléments au total."><select multiple className="min-h-28 w-full rounded-lg border border-line bg-[#090e15] p-2 text-sm" value={target.carouselMediaIds} onChange={(event) => setValue(`targets.${account.id}.carouselMediaIds`, Array.from(event.currentTarget.selectedOptions).map((option) => option.value))}>{media.data?.filter((item) => item.id !== values.mediaId).map((item) => <option value={item.id} key={item.id}>{item.original_filename}</option>)}</select></Field></>}
        {result && (result.valid ? <p className="flex items-center gap-2 text-sm text-emerald-400"><CheckCircle2 className="h-4 w-4" />Validation locale réussie.</p> : <ul className="space-y-1 text-sm text-rose-300">{result.errors.map((error, index) => <li key={`${error.code}-${index}`}><strong>{error.code}</strong> · {error.message}</li>)}</ul>)}
      </CardContent></Card>; })}
      {formError && <p className="rounded-lg border border-rose-500/20 bg-rose-500/10 p-4 text-sm text-rose-300" role="alert">{formError}</p>}
      <Field label="Programmer (facultatif)" hint="Heure de votre ordinateur. Laissez vide pour publier tout de suite. Le serveur doit être allumé à cette heure."><Input type="datetime-local" value={scheduledAt} onChange={(event) => setScheduledAt(event.target.value)} /></Field>
      <div className="flex flex-wrap gap-3"><Button type="button" variant="secondary" onClick={validate} loading={validateMutation.isPending} disabled={!selectedAccounts.length}><ShieldCheck className="h-4 w-4" />Valider sans publier</Button><Button type="submit" loading={createMutation.isPending} disabled={!selectedAccounts.length}><Send className="h-4 w-4" />{scheduledAt ? "Programmer" : "Publier maintenant"}</Button></div>
    </div><aside className="space-y-5 xl:sticky xl:top-8 xl:self-start"><Card><CardHeader><CardTitle className="flex items-center gap-2"><Eye className="h-4 w-4" />Aperçu</CardTitle></CardHeader><CardContent>{selectedMedia ? <div className="mb-4 overflow-hidden rounded-lg bg-black">{selectedMedia.media_type === "VIDEO" ? <video src={mediaUrl(selectedMedia.url)} poster={mediaUrl(selectedMedia.thumbnail_url)} controls className="aspect-video w-full" crossOrigin="use-credentials" /> : <img src={mediaUrl(selectedMedia.thumbnail_url ?? selectedMedia.url)} alt="Aperçu" className="max-h-72 w-full object-cover" crossOrigin="use-credentials" />}</div> : <div className="mb-4 flex aspect-video items-center justify-center rounded-lg border border-dashed border-line text-sm text-muted">Aucun média</div>}<p className="whitespace-pre-wrap text-sm leading-6 text-slate-300">{values.globalCaption || "Votre légende apparaîtra ici."}</p><p className="mt-2 text-sm text-emerald-400">{parseTags(values.globalHashtags).map((tag) => `#${tag}`).join(" ")}</p><div className="mt-4 border-t border-line pt-4"><p className="text-xs text-muted">{selectedAccounts.length} destination(s)</p>{selectedAccounts.map((account) => <p key={account.id} className="mt-2 text-xs text-slate-300">{platformLabel(account.platform)} · {account.display_name}</p>)}</div></CardContent></Card><Card><CardContent className="text-xs leading-5 text-muted"><strong className="text-slate-300">Publication réelle.</strong> Le bouton final demande une confirmation. TikTok public exige un audit approuvé ; Instagram et les photos TikTok peuvent exiger une URL HTTPS publique configurée.</CardContent></Card></aside></form>
  </>;
}
export default function NewPublicationPage() { return <AppShell><Composer /></AppShell>; }
