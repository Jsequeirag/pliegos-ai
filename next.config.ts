import type { NextConfig } from "next";

// Web estática (GitHub Pages): `next build` genera `out/`.
// cacheComponents y partialPrefetching se desactivan: `dynamicParams` (obligatorio en exportación
// estática con rutas dinámicas) no está disponible con Cache Components (ver plan.md → Desviaciones).
const basePath = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

// Solo en desarrollo (la exportación estática no admite redirecciones): con basePath, `/` daría 404.
const redirigirInicio = process.env.NODE_ENV === "development" && basePath !== "";

const nextConfig: NextConfig = {
  output: "export",
  basePath,
  trailingSlash: true,
  ...(redirigirInicio && {
    redirects: async () => [{ source: "/", destination: `${basePath}/`, basePath: false as const, permanent: false }],
  }),
  images: { unoptimized: true },
  experimental: {
    agentFeedback: true,
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
