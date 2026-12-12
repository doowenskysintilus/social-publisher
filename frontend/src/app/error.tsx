"use client";
import { Button } from "@/components/ui/button";
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) { return <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-6 text-center"><h1 className="text-2xl font-semibold">Une erreur est survenue</h1><p className="text-sm text-muted">Aucune publication supplémentaire n’a été déclenchée.</p><Button onClick={reset}>Réessayer</Button></main>; }
