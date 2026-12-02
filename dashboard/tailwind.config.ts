import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        paper: "#F5F7FA",
        ink: "#16213A",
        slate: "#5D667A",
        line: "#DFE3EA",
        runway: "#F2B705",
        go: "#1E9E6A",
        hold: "#C24E1C",
        board: "#101A30",
      },
      fontFamily: {
        sans: ['"Instrument Sans Variable"', '"Instrument Sans"', "system-ui", "sans-serif"],
        board: ['"Barlow Condensed"', '"Arial Narrow"', "sans-serif"],
      },
      maxWidth: { page: "1120px" },
    },
  },
  plugins: [],
};
export default config;
