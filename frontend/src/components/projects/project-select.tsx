"use client";
import { useQuery } from "@tanstack/react-query";
import { projectService } from "@/services/api-services";

export function ProjectSelect({ value, onChange, allLabel = "Tous les projets" }: { value: string; onChange: (projectId: string) => void; allLabel?: string }) {
  const query = useQuery({ queryKey: ["projects"], queryFn: projectService.list });
  return (
    <select aria-label="Projet" className="h-10 rounded-lg border border-line bg-panel px-3 text-sm" value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">{allLabel}</option>
      {query.data?.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
    </select>
  );
}
