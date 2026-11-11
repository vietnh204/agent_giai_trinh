import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: "#00696e",
        "primary-container": "#59c1c7",
        "on-primary": "#ffffff",
        "on-primary-container": "#004d50",
        "primary-fixed": "#8df3f9",
        "primary-fixed-dim": "#70d6dc",
        secondary: "#00696e",
        "secondary-container": "#8cf3f9",
        "on-secondary-container": "#007075",
        surface: "#faf8ff",
        background: "#faf8ff",
        "surface-container-lowest": "#ffffff",
        "surface-container-low": "#f2f3ff",
        "surface-container": "#eaedff",
        "surface-container-high": "#e2e7ff",
        "surface-container-highest": "#dae2fd",
        "on-surface": "#131b2e",
        "on-surface-variant": "#3d4949",
        outline: "#6d797a",
        "outline-variant": "#bdc9c9",
        error: "#ba1a1a",
        "error-container": "#ffdad6",
        "on-error-container": "#93000a",
        "gsm-teal": "#00696e",
        "gsm-cyan": "#59c1c7",
        "gsm-light": "#dff5f6",
      },
      fontFamily: {
        sans: ["var(--font-jakarta)", "Plus Jakarta Sans", "sans-serif"],
      },
      boxShadow: {
        "gsm-soft": "0 4px 20px -2px rgba(0, 105, 110, 0.12), 0 2px 6px -1px rgba(0, 0, 0, 0.04)",
        "gsm-elevated": "0 12px 28px -4px rgba(0, 105, 110, 0.18), 0 6px 12px -2px rgba(0, 0, 0, 0.06)",
        "gsm-glow": "0 0 20px rgba(89, 193, 199, 0.45)",
      },
    },
  },
  plugins: [],
};

export default config;
