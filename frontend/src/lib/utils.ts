import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) { return twMerge(clsx(inputs)); }
export function formatBytes(bytes: number) { if (!bytes) return "0 o"; const units = ["o", "Ko", "Mo", "Go"]; const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1); return `${(bytes / 1024 ** index).toFixed(index ? 1 : 0)} ${units[index]}`; }
export function formatDate(value: string | null) { if (!value) return "—"; return new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)); }
export function formatDuration(ms: number | null) { if (ms == null) return "—"; const seconds = Math.round(ms / 1000); return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`; }
export function platformLabel(platform: string) { return ({ tiktok: "TikTok", instagram: "Instagram", facebook: "Facebook", youtube: "YouTube", linkedin: "LinkedIn" } as Record<string, string>)[platform] ?? platform; }
export function parseTags(value: string) { const tags = new Map<string, string>(); for (const item of value.split(/[,\n]/)) { const tag = item.trim().replace(/^#/, ""); if (tag && !tags.has(tag.toLowerCase())) tags.set(tag.toLowerCase(), tag); } return [...tags.values()]; }
