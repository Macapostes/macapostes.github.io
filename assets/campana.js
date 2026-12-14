// Solo atribución de campaña en el enlace a Play. No se guardan identificadores.
(() => {
  const params = new URLSearchParams(location.search);
  const channel = params.get("utm_source");
  const source = ["x", "telegram", "colaboracion"].includes(channel) ? channel : "web";
  const page = location.pathname.match(/jornada-(\d+)-(\d{4})-/);
  const campaign = page ? "j" + page[1] + "_" + page[2] :
    ({"/": "portada", "/quiniela-reducida/": "reducidas", "/porcentajes-quiniela/": "porcentajes"})[location.pathname] || "archivo";
  const ref = new URLSearchParams({utm_source: source, utm_campaign: campaign});
  for (const link of document.querySelectorAll('a[href^="https://play.google.com/store/apps/details"]')) {
    const target = new URL(link.href);
    if (target.searchParams.get("id") !== "com.macapostes.quiniai") continue;
    target.searchParams.set("referrer", ref.toString());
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
