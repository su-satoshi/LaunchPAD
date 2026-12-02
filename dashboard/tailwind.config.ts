import type { Config } from "tailwindcss";

// White, black and purple. Black sidebar, white work area, one purple for action and progress.
// Status uses purple shades and black; red only for real failures.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#FFFFFF",
        surface: "#FFFFFF",
        raised: "#F7F6FA",
        line: "#ECEBF1",
        fg: "#0C0B10",
        muted: "#6A6875",
        ink: "#0C0B10",
        onink: "#FFFFFF",
        purple: "#6C2BD9",
        purpledark: "#4C1D95",
        purplesoft: "#B9A0FA",
        tint: "#F4EFFE",
        tintline: "#E2D6FC",
        // older names, mapped into the same three colours
        cream: "#F4EFFE",
        sky: "#D9CCFB",
        skyink: "#4C1D95",
        lilac: "#B9A0FA",
        plum: "#6C2BD9",
        cocoa: "#0C0B10",
        cocoaink: "#0C0B10",
        ok: "#6C2BD9",
        bad: "#C2253F",
      },
      fontFamily: {
        sans: ['"Instrument Sans Variable"', '"Instrument Sans"', "system-ui", "sans-serif"],
        display: ['"Bricolage Grotesque Variable"', '"Instrument Sans Variable"', "sans-serif"],
      },
      maxWidth: { page: "1180px" },
      boxShadow: { card: "0 1px 2px rgba(12,11,16,0.04)" },
    },
  },
  plugins: [],
};
export default config;
