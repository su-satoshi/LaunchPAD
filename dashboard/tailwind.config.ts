import type { Config } from "tailwindcss";

// Light theme on the user's palette: cream #FDF4D2, sky #B0CDE6, lilac #A290B7, cocoa #946D6D.
// Layout follows AutoApplier: grid canvas, white bordered cards, tinted section bands, dark pill buttons.
const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#FFFCF4",   // page background, lighter than the palette cream, carries the grid
        cream: "#FDF4D2",    // palette cream, used for section bands and highlights
        surface: "#FFFFFF",
        raised: "#FBF7EC",
        line: "#ECE3D0",
        fg: "#2B2124",
        muted: "#74666A",
        ink: "#2B2124",      // primary buttons
        onink: "#FFFCF4",
        sky: "#B0CDE6",
        skyink: "#355E7E",
        lilac: "#A290B7",
        plum: "#66548A",
        cocoa: "#946D6D",
        cocoaink: "#7A5656",
        ok: "#3F7F52",
        bad: "#B04A3A",
      },
      fontFamily: {
        sans: ['"Instrument Sans Variable"', '"Instrument Sans"', "system-ui", "sans-serif"],
        display: ['"Bricolage Grotesque Variable"', '"Instrument Sans Variable"', "sans-serif"],
      },
      maxWidth: { page: "1080px" },
      boxShadow: { card: "0 1px 2px rgba(43,33,36,0.05)" },
    },
  },
  plugins: [],
};
export default config;
