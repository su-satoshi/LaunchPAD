import type { Config } from "tailwindcss";

// Sapphire Solar: deep sapphire ground, solar amber for action, sky blue for progress.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ground: "#0A1024",
        surface: "#111A35",
        raised: "#17223F",
        line: "#22304F",
        fg: "#EAF0FF",
        muted: "#93A1C4",
        solar: "#FFB547",
        onsolar: "#1A1300",
        sky: "#6FB2FF",
        ok: "#4FD8A0",
        bad: "#FF7A6B",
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
