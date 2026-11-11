import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ["'Space Grotesk'", "system-ui", "sans-serif"],
        sans: ["'Inter'", "'Manrope'", "system-ui", "sans-serif"],
        mono: ["'JetBrains Mono'", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      colors: {
        civic: {
          bg: "#F8FAFC",
          surface: "#FFFFFF",
          surfaceAlt: "#F1F5F9",
          textPrimary: "#0F172A",
          textSecondary: "#475569",
          primary: "#2563EB",
          teal: "#0D9488",
          violet: "#7C3AED",
          amber: "#D97706",
          green: "#16A34A",
          red: "#DC2626",
        },
      },
    },
  },
  plugins: [],
} satisfies Config;
