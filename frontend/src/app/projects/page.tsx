"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/layout/app-shell";
import { PageHeader } from "@/components/layout/page-header";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState, ErrorState, Loading } from "@/components/ui/feedback";
import { accountService, projectService } from "@/services/api-services";
import { platformLabel } from "@/lib/utils";
import type { Platform, Project, SocialAccount } from "@/types/api";

const PLATFORMS: Platform[] = ["facebook", "instagram", "tiktok", "youtube", "linkedin"];

function useProjectMutation<T>(mutationFn: (value: T) => Promise<unknown>, onSuccess?: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: () => { onSuccess?.(); void client.invalidateQueries({ queryKey: ["projects"] }); void client.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
}

function ProjectCard({ project, accounts, projects }: { project: Project; accounts: SocialAccount[]; projects: Project[] }) {
  const [name, setName] = useState(project.name);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const linked = project.accounts.map((account) => account.id);
  const rename = useProjectMutation(() => projectService.update(project.id, { name, description: project.description }));
  const toggle = useProjectMutation((id: string) => projectService.setAccounts(project.id, linked.includes(id) ? linked.filter((item) => item !== id) : [...linked, id]));
  const remove = useProjectMutation(() => projectService.remove(project.id));
  const connect = useMutation({ mutationFn: (platform: Platform) => accountService.authorize(platform, project.id), onSuccess: (url) => window.location.assign(url) });
  const error = rename.error ?? toggle.error ?? remove.error ?? connect.error;
  return (
    <Card>
      <CardHeader><CardTitle>{project.name}</CardTitle></CardHeader>
      <CardContent className="space-y-4">
        <form className="flex gap-2" onSubmit={(event) => { event.preventDefault(); rename.mutate(undefined); }}>
          <Input aria-label={`Nom du projet ${project.name}`} value={name} maxLength={100} required onChange={(event) => setName(event.target.value)} />
          <Button type="submit" variant="secondary" loading={rename.isPending} disabled={name.trim() === project.name}>Renommer</Button>
        </form>
        <fieldset className="space-y-2" disabled={toggle.isPending}>
          <legend className="mb-2 text-sm text-muted">Pages de ce projet</legend>
          {accounts.length ? accounts.map((account) => {
            const others = projects.filter((item) => item.id !== project.id && item.accounts.some((page) => page.id === account.id));
            return (
              <label key={account.id} className="flex cursor-pointer items-center gap-3 rounded-lg border border-line bg-panel-raised p-3">
                <input type="checkbox" className="h-4 w-4 accent-emerald-500" checked={linked.includes(account.id)} onChange={() => toggle.mutate(account.id)} />
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium">{account.display_name}</span>
                  <span className="block text-xs text-muted">{platformLabel(account.platform)}{others.length ? ` · aussi dans ${others.map((item) => item.name).join(", ")}` : ""}</span>
                </span>
              </label>
            );
          }) : <p className="text-sm text-muted">Aucune page connectée pour le moment.</p>}
        </fieldset>
        <div>
          <p className="mb-2 text-sm text-muted">Connecter un nouveau compte à ce projet</p>
          <div className="flex flex-wrap gap-2">
            {PLATFORMS.map((platform) => <Button key={platform} type="button" size="sm" variant="secondary" loading={connect.isPending && connect.variables === platform} onClick={() => connect.mutate(platform)}>{platformLabel(platform)}</Button>)}
          </div>
        </div>
        {error && <ErrorState error={error} />}
        <div className="flex justify-end gap-2">
          {confirmDelete ? <><span className="self-center text-xs text-muted">L’historique et les pages sont conservés.</span><Button variant="ghost" size="sm" onClick={() => setConfirmDelete(false)}>Annuler</Button><Button variant="secondary" size="sm" loading={remove.isPending} onClick={() => remove.mutate(undefined)}>Confirmer la suppression</Button></> : <Button variant="ghost" size="sm" onClick={() => setConfirmDelete(true)}>Supprimer le projet</Button>}
        </div>
      </CardContent>
    </Card>
  );
}

function Projects() {
  const [name, setName] = useState("");
  const params = useSearchParams();
  const projects = useQuery({ queryKey: ["projects"], queryFn: projectService.list });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: accountService.list });
  const create = useProjectMutation(() => projectService.create({ name, description: "" }), () => setName(""));
  const submit = (event: FormEvent) => { event.preventDefault(); create.mutate(undefined); };
  return (
    <>
      <PageHeader eyebrow="Organisation" title="Projets" description="Chaque projet regroupe ses pages Instagram, Facebook, TikTok, YouTube et LinkedIn. Une même page peut servir à plusieurs projets." />
      {params.get("oauth") === "connected" && <p role="status" className="mb-4 text-sm text-emerald-300">Connexion {platformLabel(params.get("platform") ?? "")} réussie : les pages autorisées ont été ajoutées au projet. Vous pouvez décocher celles qui n’en font pas partie.</p>}
      <form onSubmit={submit} className="mb-6 flex max-w-xl gap-2">
        <Input aria-label="Nom du nouveau projet" placeholder="Nom du nouveau projet" value={name} maxLength={100} required onChange={(event) => setName(event.target.value)} />
        <Button type="submit" loading={create.isPending}>Créer le projet</Button>
      </form>
      {create.error && <div className="mb-4"><ErrorState error={create.error} /></div>}
      {projects.isPending || accounts.isPending ? <Loading />
        : projects.isError ? <ErrorState error={projects.error} retry={projects.refetch} />
        : accounts.isError ? <ErrorState error={accounts.error} retry={accounts.refetch} />
        : !projects.data.length ? <EmptyState title="Aucun projet" description="Créez un projet puis choisissez ses pages." />
        : <div className="grid gap-6 lg:grid-cols-2">{projects.data.map((project) => <ProjectCard key={project.id} project={project} accounts={accounts.data} projects={projects.data} />)}</div>}
    </>
  );
}

export default function ProjectsPage() { return <AppShell><Suspense fallback={<Loading />}><Projects /></Suspense></AppShell>; }
