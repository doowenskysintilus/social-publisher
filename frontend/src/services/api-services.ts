import { api } from "@/lib/api";
import type { AuthSession, DashboardData, Health, MediaFile, Platform, PlatformSetting, Project, Publication, PublicationInput, PublicationLog, SocialAccount, User, ValidationResult } from "@/types/api";

export const authService = {
  me: () => api<User>("/auth/me"),
  csrf: () => api<{ csrf_token: string }>("/auth/csrf"),
  login: (body: { email: string; password: string }) => api<AuthSession>("/auth/login", { method: "POST", body }),
  register: (body: { email: string; password: string; display_name: string }) => api<AuthSession>("/auth/register", { method: "POST", body }),
  logout: () => api<{ logged_out: boolean }>("/auth/logout", { method: "POST" }),
};
export const dashboardService = { get: (projectId: string) => api<DashboardData>(`/dashboard${projectId ? `?project_id=${projectId}` : ""}`), live: () => api<Health>("/health/live"), ready: () => api<Health>("/health/ready") };
export const accountService = {
  list: () => api<SocialAccount[]>("/accounts"),
  authorize: async (platform: Platform, projectId?: string) => (await api<{ authorization_url: string }>(`/oauth/${platform}/authorize`, { method: "POST", body: projectId ? { project_id: projectId } : undefined })).authorization_url,
  refresh: (id: string) => api<SocialAccount>(`/accounts/${id}/refresh`, { method: "POST" }),
  sync: (id: string) => api<{ account: SocialAccount; official_info: unknown }>(`/accounts/${id}/sync`, { method: "POST" }),
  disconnect: (id: string) => api<{ disconnected: boolean }>(`/accounts/${id}`, { method: "DELETE" }),
};
export const projectService = {
  list: () => api<Project[]>("/projects"),
  create: (body: { name: string; description: string }) => api<Project>("/projects", { method: "POST", body }),
  update: (id: string, body: { name: string; description: string }) => api<Project>(`/projects/${id}`, { method: "PUT", body }),
  setAccounts: (id: string, account_ids: string[]) => api<Project>(`/projects/${id}/accounts`, { method: "PUT", body: { account_ids } }),
  remove: (id: string) => api<{ deleted: boolean }>(`/projects/${id}`, { method: "DELETE" }),
};
export const mediaService = {
  list: (query: string) => api<MediaFile[]>(`/media${query}`),
  upload: (file: File) => { const data = new FormData(); data.append("file", file); return api<MediaFile>("/media", { method: "POST", formData: data }); },
  remove: (id: string) => api<{ deleted: boolean; warnings: string[] }>(`/media/${id}`, { method: "DELETE" }),
};
export const publicationService = {
  list: (query: string) => api<Publication[]>(`/publications${query}`),
  get: (id: string) => api<Publication>(`/publications/${id}`),
  logs: (id: string) => api<PublicationLog[]>(`/publications/${id}/logs`),
  validate: (body: PublicationInput) => api<ValidationResult>("/publications/validate", { method: "POST", body }),
  create: (body: PublicationInput, key: string) => api<Publication>("/publications", { method: "POST", body, headers: { "Idempotency-Key": key } }),
  cancel: (id: string) => api<Publication>(`/publications/${id}/cancel`, { method: "POST" }),
  retry: (id: string, targetId: string) => api<unknown>(`/publications/${id}/targets/${targetId}/retry`, { method: "POST" }),
};
export const settingsService = {
  platforms: () => api<PlatformSetting[]>("/settings/platforms"),
  updatePlatform: (platform: Platform, settings: Record<string, unknown>) => api<PlatformSetting>(`/settings/platforms/${platform}`, { method: "PUT", body: { settings } }),
  application: () => api<{ display_name: string; email: string }>("/settings/application"),
  updateApplication: (display_name: string) => api<{ display_name: string; email: string }>("/settings/application", { method: "PUT", body: { display_name } }),
};
