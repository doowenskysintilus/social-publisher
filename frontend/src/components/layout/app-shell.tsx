"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { BarChart3, FilePlus2, FolderKanban, History, Image, LayoutDashboard, LogOut, Menu, Settings2, Share2, SlidersHorizontal, X } from "lucide-react";
import { authService } from "@/services/api-services";
import { cn } from "@/lib/utils";
import { Loading } from "@/components/ui/feedback";
import { Button } from "@/components/ui/button";

const navigation = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects", label: "Projets", icon: FolderKanban },
  { href: "/accounts", label: "Comptes sociaux", icon: Share2 },
  { href: "/media", label: "Médiathèque", icon: Image },
  { href: "/publications/new", label: "Créer une publication", icon: FilePlus2 },
  { href: "/publications", label: "Historique", icon: History },
  { href: "/settings/platforms", label: "Plateformes", icon: SlidersHorizontal },
  { href: "/settings/application", label: "Application", icon: Settings2 },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname(); const router = useRouter(); const queryClient = useQueryClient(); const [openOn, setOpenOn] = useState<string | null>(null); const open = openOn === pathname; const setOpen = (value: boolean) => setOpenOn(value ? pathname : null);
  const { data: user, isLoading, isError } = useQuery({ queryKey: ["auth", "me"], queryFn: authService.me, retry: false });
  useEffect(() => { if (isError) router.replace("/login"); }, [isError, router]);
  useEffect(() => { const handler = () => router.replace("/login"); window.addEventListener("social-publisher:unauthorized", handler); return () => window.removeEventListener("social-publisher:unauthorized", handler); }, [router]);
  async function logout() { try { await authService.logout(); } finally { queryClient.clear(); router.replace("/login"); } }
  if (isLoading) return <main className="flex min-h-screen items-center justify-center"><Loading label="Ouverture de votre espace…" /></main>;
  if (isError || !user) return null;
  const sidebar = <div className="flex h-full flex-col"><div className="flex h-20 items-center gap-3 border-b border-line px-5"><span className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500 text-slate-950"><BarChart3 className="h-5 w-5" /></span><div><p className="font-semibold tracking-tight">Social Publisher</p><p className="text-[10px] uppercase tracking-widest text-muted">Official APIs</p></div></div><nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Navigation principale">{navigation.map((item) => { const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href) && !navigation.some((other) => other.href.length > item.href.length && pathname.startsWith(other.href)); return <Link key={item.href} href={item.href} className={cn("flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition", active ? "bg-emerald-500/10 font-medium text-emerald-300" : "text-slate-400 hover:bg-white/5 hover:text-slate-100")}><item.icon className="h-4 w-4" />{item.label}</Link>; })}</nav><div className="border-t border-line p-4"><p className="truncate text-sm font-medium text-slate-200">{user.display_name}</p><p className="mt-0.5 truncate text-xs text-muted">{user.email}</p><Button variant="ghost" size="sm" className="mt-3 w-full justify-start" onClick={logout}><LogOut className="h-4 w-4" />Déconnexion</Button></div></div>;
  return <div className="min-h-screen bg-dashboard-glow"><aside className="fixed inset-y-0 left-0 z-40 hidden w-64 border-r border-line bg-panel/95 lg:block">{sidebar}</aside><header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-line bg-panel/90 px-4 backdrop-blur lg:hidden"><Link href="/" className="font-semibold">Social Publisher</Link><Button variant="ghost" size="icon" aria-label="Ouvrir le menu" onClick={() => setOpen(true)}><Menu /></Button></header>{open && <div className="fixed inset-0 z-50 lg:hidden"><button className="absolute inset-0 bg-black/70" aria-label="Fermer le menu" onClick={() => setOpen(false)} /><aside className="relative h-full w-72 bg-panel">{sidebar}<Button variant="ghost" size="icon" className="absolute right-3 top-5" onClick={() => setOpen(false)} aria-label="Fermer"><X /></Button></aside></div>}<main className="px-4 py-6 sm:px-6 lg:ml-64 lg:px-8 lg:py-8"><div className="mx-auto max-w-[1500px]">{children}</div></main></div>;
}
