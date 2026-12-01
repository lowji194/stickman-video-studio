/** @type {import('tailwindcss').Config} */
// Màu lấy từ biến CSS trong src/index.css để giữ một nguồn token duy nhất
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        sidebar: v("sidebar"),
        bg: v("bg"),
        panel: v("panel"),
        raised: v("raised"),
        hover: v("hover"),
        line: v("line"),
        "line-strong": v("line-strong"),
        fg: v("fg"),
        "fg-2": v("fg-2"),
        "fg-3": v("fg-3"),
        brand: v("brand"),
        "brand-deep": v("brand-deep"),
        "on-brand": v("on-brand"),
        paper: v("paper"),
        ink: v("ink"),
        ok: v("ok"),
        danger: v("danger"),
        warn: v("warn"),
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', '"Be Vietnam Pro"', "system-ui", "sans-serif"],
        mono: ['"IBM Plex Mono"', "ui-monospace", "SFMono-Regular", "Consolas", "monospace"],
      },
      fontSize: {
        "2xs": ["11px", "16px"],
        xs: ["12px", "16px"],
        sm: ["13px", "20px"],
        base: ["14px", "22px"],
        md: ["15px", "24px"],
        lg: ["17px", "26px"],
        xl: ["20px", "28px"],
        "2xl": ["26px", "34px"],
        "3xl": ["34px", "42px"],
      },
      borderRadius: {
        sm: "4px",
        DEFAULT: "6px",
        md: "6px",
        lg: "8px",
        xl: "10px",
      },
      boxShadow: {
        hairline: "0 0 0 1px rgb(var(--line))",
        pop: "0 10px 28px rgb(0 0 0 / 0.38), 0 0 0 1px rgb(var(--line-strong))",
        sheet: "0 18px 48px -16px rgb(0 0 0 / 0.6), 0 0 0 1px rgb(0 0 0 / 0.3)",
        glow: "0 0 0 3px rgb(var(--brand) / 0.2)",
      },
      keyframes: {
        "fade-in": { from: { opacity: 0 }, to: { opacity: 1 } },
        "pop-in": { from: { opacity: 0, transform: "scale(.97)" }, to: { opacity: 1, transform: "scale(1)" } },
        shimmer: { from: { transform: "translateX(-100%)" }, to: { transform: "translateX(260%)" } },
      },
      animation: {
        "fade-in": "fade-in .15s ease-out",
        "pop-in": "pop-in .16s cubic-bezier(.2,.8,.2,1)",
        shimmer: "shimmer 1.6s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
