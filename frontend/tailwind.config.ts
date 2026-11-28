import type { Config } from "tailwindcss";

// Colours: a colour-blind-validated categorical palette (same as the notebooks) + neutral UI tokens.
const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        surface: "#fcfcfb",
        panel: "#ffffff",
        line: "#e4e3df",
        ink: { DEFAULT: "#0b0b0b", 2: "#52514e", 3: "#8a8984" },
        brand: { DEFAULT: "#2a78d6", soft: "#e8f1fc", dark: "#1c5cab" },
        accent: "#eb6834",
        good: "#0ca30c",
        warn: "#fab219",
        bad: "#d03b3b",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
      },
    },
  },
  plugins: [],
};
export default config;
