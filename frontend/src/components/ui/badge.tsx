import type { HTMLAttributes } from "react";
import { cn } from "@/lib/utils";
import type { PublicationStatus } from "@/types/api";
export function Badge({ className, ...props }: HTMLAttributes<HTMLSpanElement>) { return <span className={cn("inline-flex items-center rounded-full border border-line bg-white/5 px-2.5 py-1 text-[11px] font-medium text-slate-300", className)} {...props} />; }
const statusStyle: Record<PublicationStatus, string> = { PENDING: "border-slate-500/30 text-slate-300", VALIDATING: "border-sky-500/30 text-sky-300", UPLOADING: "border-indigo-500/30 text-indigo-300", PROCESSING: "border-amber-500/30 text-amber-300", PUBLISHED: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300", FAILED: "border-rose-500/30 bg-rose-500/10 text-rose-300", RETRY_PENDING: "border-orange-500/30 text-orange-300", CANCELLED: "border-slate-500/30 text-slate-500" };
export function StatusBadge({ status }: { status: PublicationStatus }) { return <Badge className={statusStyle[status]}>{status.replace("_", " ")}</Badge>; }
