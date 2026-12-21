// Astro 7.3.8 is pinned in package.json: 7.4+ needs Node >= 22.23, and this
// Mac has 22.20. Bump both together.
import { defineConfig } from "astro/config";

export default defineConfig({
  site: "https://vedantchandra.com",
  // research.html rather than research/index.html: GitHub Pages then serves
  // /research directly, the address the site has always used.
  build: { format: "file" },
  // Compression drops the space where a source line break meets a link
  // ("Fellowat the"), so prose would have to be one long line per paragraph.
  compressHTML: false,
});
