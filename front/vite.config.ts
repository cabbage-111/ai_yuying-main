export default {
  cacheDir: process.env.ECHO_TEST ? "node_modules/.vite-test" : "node_modules/.vite",
  server: {
    proxy: {
      "^/api/chat$": { target: "http://127.0.0.1:11434", changeOrigin: true },
      "/v1": process.env.ECHO_GATEWAY || "http://127.0.0.1:8080" },
  },
  optimizeDeps: { include: ["@zip.js/zip.js", "fast-xml-parser"] },
};
