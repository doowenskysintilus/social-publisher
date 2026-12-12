import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#070a0f",
        panel: "#0d121a",
        "panel-raised": "#111822",
        line: "#202a38",
        muted: "#8b98aa",
      },
      boxShadow: {
        panel: "0 18px 50px -30px rgba(0, 0, 0, 0.8)",
        glow: "0 0 0 1px rgba(52, 211, 153, 0.08), 0 12px 40px -24px rgba(52, 211, 153, 0.35)",
      },
      backgroundImage: {
        "dashboard-glow":
          "radial-gradient(circle at 78% -10%, rgba(20, 184, 166, 0.10), transparent 35%), radial-gradient(circle at 15% 0%, rgba(99, 102, 241, 0.08), transparent 30%)",
      },
    },
  },
  plugins: [],
};

export default config;
