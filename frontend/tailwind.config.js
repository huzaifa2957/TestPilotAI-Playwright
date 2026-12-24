/** @type {import('tailwindcss').Config} */
// Design tokens of Prompt 21 (replaces SRS UI-1: see docs/DECISIONS.md). The values live as CSS
// variables in src/styles/tokens.css; this file only exposes them as Tailwind utilities.
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        page: v("page"), // #FBFBF9 warm off-white page background
        surface: v("surface"), // #FFFFFF cards
        subtle: v("subtle"), // #EFF0EB table header, hover rows, tags
        fg: { DEFAULT: v("fg"), 2: v("fg-2"), muted: v("fg-muted"), faint: v("fg-faint") },
        ink: { DEFAULT: v("ink"), hover: v("ink-hover") }, // primary button
        teal: { DEFAULT: v("teal"), light: v("teal-light") }, // accent
        band: { DEFAULT: v("band"), fg: v("band-fg") }, // dark band / footer / toasts
        line: { DEFAULT: "rgba(0,0,0,0.06)", strong: "rgba(0,0,0,0.10)" },
        success: { DEFAULT: v("success"), fg: v("success-fg"), tint: v("success-tint") },
        warning: { DEFAULT: v("warning"), fg: v("warning-fg"), tint: v("warning-tint") },
        error: { DEFAULT: v("error"), fg: v("error-fg"), tint: v("error-tint") },
      },
      fontFamily: {
        display: ['"Newsreader"', "Georgia", "serif"], // headlines
        sans: ['"Geist"', "system-ui", "sans-serif"], // interface text
        mono: ['"Geist Mono"', "ui-monospace", "monospace"], // endpoints, IDs, JSON, code
      },
      borderRadius: { ctl: "8px", card: "12px" },
      boxShadow: { float: "0 12px 32px -8px rgba(15,19,17,0.18), 0 2px 6px rgba(15,19,17,0.06)" },
      letterSpacing: { display: "-0.02em" },
    },
  },
  plugins: [],
};
