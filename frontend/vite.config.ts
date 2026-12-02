import {defineConfig} from "vite";
export default defineConfig({
  base:"/",
  build:{outDir:"dist",emptyOutDir:true,assetsDir:"assets",rollupOptions:{output:{entryFileNames:"assets/workbench.js",chunkFileNames:"assets/[name]-[hash].js",assetFileNames:"assets/[name]-[hash][extname]"}}}
});
