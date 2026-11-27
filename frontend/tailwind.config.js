/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#172554",
          900: "#1E3A8A",
        },
        brand: {
          DEFAULT: "#2563EB",
          hover:   "#1D4ED8",
        },
        // ClarityStock background tokens
        cs: {
          bg:    "var(--cs-bg)",
          card:  "var(--cs-bg-card)",
          text:  "var(--cs-text)",
          muted: "var(--cs-muted)",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "BlinkMacSystemFont", "Segoe UI", "sans-serif"],
      },
      keyframes: {
        "fade-slide-up": {
          from: { opacity: "0", transform: "translateY(16px)" },
          to:   { opacity: "1", transform: "translateY(0)" },
        },
        shimmer: {
          from: { backgroundPosition: "-200% 0" },
          to:   { backgroundPosition: "200% 0" },
        },
        "pulse-critical": {
          "0%, 100%": { boxShadow: "0 0 0 0 rgba(220,38,38,0.4)" },
          "50%":       { boxShadow: "0 0 0 6px rgba(220,38,38,0)" },
        },
        "pulse-warning": {
          "0%, 100%": { boxShadow: "0 0 0 0 rgba(234,179,8,0.35)" },
          "50%":       { boxShadow: "0 0 0 6px rgba(234,179,8,0)" },
        },
        float: {
          "0%, 100%": { transform: "translateY(0px)" },
          "50%":       { transform: "translateY(-4px)" },
        },
      },
      animation: {
        "fade-slide-up":  "fade-slide-up 320ms cubic-bezier(0.22,1,0.36,1) both",
        shimmer:          "shimmer 1.6s infinite",
        "pulse-critical": "pulse-critical 2s ease-in-out infinite",
        "pulse-warning":  "pulse-warning 2.4s ease-in-out infinite",
        float:            "float 3s ease-in-out infinite",
      },
    },
  },
  plugins: [],
};
