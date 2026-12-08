import type { Config } from "tailwindcss";

// Dealt by the design skill for a software product: palette "white-link-blue" (white ground,
// near-black ink, one blue for actions, links, focus and progress) with Geist type, soft radius
// (8 controls, 12 panels, 20 cards) and solid buttons. Orange is the second accent, kept for
// one meaning only: something needs you (counts, due, attention).
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#FFFFFF",
        surface: "#FFFFFF",
        raised: "#F4F4F4",
        line: "#E6E6E6",
        linestrong: "#CFCFCF",
        fg: "#111111",
        muted: "#6B6B6B",
        ink: "#111111",
        onink: "#FFFFFF",
        blue: "#1A4BE0",
        bluedark: "#1236A8",
        bluesoft: "#9DB4F5",
        tint: "#EEF2FD",
        tintline: "#D5DFFB",
        orange: "#F26B1D",          // fills and dots: needs you
        orangeink: "#B4440F",       // orange text on white (5.6:1)
        orangetint: "#FEF0E7",
        ok: "#1A4BE0",
        bad: "#C2253F",
      },
      fontFamily: {
        sans: ['"Geist Variable"', '"Geist"', "system-ui", "-apple-system", "sans-serif"],
        display: ['"Geist Variable"', '"Geist"', "system-ui", "-apple-system", "sans-serif"],
        mono: ['"Geist Mono Variable"', '"Geist Mono"', "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      borderRadius: { sm: "8px", md: "12px", lg: "20px" },
      maxWidth: { page: "1180px" },
      boxShadow: { card: "0 1px 2px rgba(17,17,17,0.04)", lift: "0 8px 24px rgba(17,17,17,0.08)" },
      transitionTimingFunction: { ui: "cubic-bezier(.2,.8,.2,1)" },
    },
  },
  plugins: [],
};
export default config;
