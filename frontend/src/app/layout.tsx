import type { Metadata } from "next";
import type { ReactNode } from "react";
import { QueryProvider } from "@/providers/query-provider";
import "./globals.css";

export const metadata: Metadata = { title: { default: "Social Publisher", template: "%s · Social Publisher" }, description: "Publication multi-plateforme via les API officielles." };

export default function RootLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <html lang="fr"><body><QueryProvider>{children}</QueryProvider></body></html>;
}
