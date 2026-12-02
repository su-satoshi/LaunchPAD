import type { Config } from "tailwindcss";

// Aubergine Citrine: plum-black ground, citrine for action, blush rose for progress and highlights.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ground: "#120E1A",
        surface: "#1B1526",
        raised: "#231C31",
        line: "#33294A",
        fg: "#F1ECF8",
        muted: "#A99FBC",
        citrine: "#E9D24C",
        oncitrine: "#1A1600",
        blush: "#FF8FB1",
        ok: "#7EDC9A",
        bad: "#FF8A5C",
      },
      fontFamily: {
        sans: ['"Instrument Sans Variable"', '"Instrument Sans"', "system-ui", "sans-serif"],
        display: ['"Bricolage Grotesque Variable"', '"Instrument Sans Variable"', "sans-serif"],
      },
      maxWidth: { page: "1240px" },
    },
  },
  plugins: [],
};
export default config;
