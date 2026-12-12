import { forwardRef, type ButtonHTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

const variants = cva("inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium transition disabled:pointer-events-none disabled:opacity-50", { variants: { variant: { default: "bg-emerald-500 text-slate-950 hover:bg-emerald-400", secondary: "border border-line bg-panel-raised text-slate-200 hover:border-slate-600 hover:bg-slate-800", ghost: "text-slate-300 hover:bg-white/5 hover:text-white", destructive: "bg-rose-500/15 text-rose-300 border border-rose-500/30 hover:bg-rose-500/25" }, size: { default: "h-10 px-4", sm: "h-8 px-3 text-xs", lg: "h-12 px-6", icon: "h-9 w-9" } }, defaultVariants: { variant: "default", size: "default" } });
export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof variants> { loading?: boolean }
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, loading, children, disabled, ...props }, ref) => <button ref={ref} className={cn(variants({ variant, size }), className)} disabled={disabled || loading} {...props}>{loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}{children}</button>);
Button.displayName = "Button";
