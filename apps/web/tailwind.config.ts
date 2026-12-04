import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./lib/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  darkMode: ["class", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        indigo: {
          900: "var(--indigo-900)",
          700: "var(--indigo-700)",
        },
        mist: {
          50: "var(--mist-50)",
          100: "var(--mist-100)",
        },
        marigold: {
          500: "var(--marigold-500)",
        },
        teal: {
          600: "var(--teal-600)",
        },
        sindoor: {
          600: "var(--sindoor-600)",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "sans-serif"],
        sans: ["var(--font-sans)", "sans-serif"],
        devanagari: ["var(--font-devanagari)", "serif"],
        mono: ["var(--font-mono)", "monospace"],
      },
    },
  },
  plugins: [],
};

export default config;
