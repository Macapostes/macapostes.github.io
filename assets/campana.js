// Atribución de campaña en los enlaces a las tiendas. Sin identificadores personales.
(() => {
  const params = new URLSearchParams(location.search);
  const channel = params.get("utm_source");
  const source = ["x", "telegram", "colaboracion"].includes(channel) ? channel : "web";
  const page = location.pathname.match(/jornada-(\d+)-(\d{4})-/);
  const campaign = page ? "j" + page[1] + "_" + page[2] :
    ({"/": "portada", "/quiniela-reducida/": "reducidas", "/porcentajes-quiniela/": "porcentajes",
      "/quiniela-condicionada/": "condicionadas", "/estadisticas-quiniela/": "estadisticas"})[location.pathname] || "archivo";
  const ref = new URLSearchParams({utm_source: source, utm_campaign: campaign});
  for (const link of document.querySelectorAll('a[href^="https://play.google.com/store/apps/details"]')) {
    const target = new URL(link.href);
    if (target.searchParams.get("id") !== "com.macapostes.quiniai") continue;
    target.searchParams.set("referrer", ref.toString());
    link.href = target.href;
  }
  // App Store: enlace de campaña de Apple (pt = proveedor, ct = de dónde viene). Se ve en
  // App Store Connect → Análisis → Campañas, con un mínimo de 5 instalaciones por campaña.
  for (const link of document.querySelectorAll('a[href^="https://apps.apple.com/"]')) {
    const target = new URL(link.href);
    if (!target.pathname.endsWith("/id6824570063")) continue;
    target.pathname = "/app/apple-store/id6824570063";
    target.search = new URLSearchParams({pt: "129639153", ct: (source + "_" + campaign).slice(0, 100), mt: "8"}).toString();
    link.href = target.href;
  }
  for (const link of document.querySelectorAll('a[href^="/"]')) {
    if (source === "web") break;
    const target = new URL(link.href);
    if (target.origin !== location.origin) continue;
    target.searchParams.set("utm_source", source);
    link.href = target.href;
  }
})();
