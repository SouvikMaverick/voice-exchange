/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { 950: "#0b1020", 900: "#111833", 800: "#1a2347", 700: "#26325f" },
        brand: { 400: "#8b7cf6", 500: "#7c5cf0", 600: "#6a46e0" },
      },
      fontFamily: { sans: ["Inter", "system-ui", "Segoe UI", "sans-serif"] },
    },
  },
  plugins: [],
};
