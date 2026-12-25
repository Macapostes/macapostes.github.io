// Cada estado cuenta columnas con un número concreto de equis y doses.
function contarColumnas(grupo, filtros) {
  const partidos = grupo.toUpperCase().trim().split(/\s+/);
  if (partidos.length < 2 || partidos.length > 14 ||
      partidos.some(p => !/^[1X2]{2,3}$/.test(p) || new Set(p).size !== p.length)) {
    throw new Error("Introduce entre 2 y 14 dobles o triples, por ejemplo 1X 12 X2 1X2.");
  }
  if (filtros.some(f => f !== "" && (!/^\d+$/.test(f) || Number(f) > partidos.length))) {
    throw new Error("Cada filtro debe ser un número entero entre 0 y " + partidos.length + " o quedar vacío.");
  }
  let estados = new Map([[0, 1]]);
  // Base 15: como máximo hay 14 doses.
  for (const signos of partidos) {
    const nuevos = new Map();
    for (const [clave, cantidad] of estados) {
      for (const signo of signos) {
        const k = clave + (signo === "X" ? 15 : signo === "2" ? 1 : 0);
        nuevos.set(k, (nuevos.get(k) || 0) + cantidad);
      }
    }
    estados = nuevos;
  }
  let total = 0, quedan = 0;
  for (const [clave, cantidad] of estados) {
    const x = Math.floor(clave / 15), dos = clave % 15;
    total += cantidad;
    if ([x + dos, x, dos].every((v, i) => filtros[i] === "" || v === Number(filtros[i]))) {
      quedan += cantidad;
    }
  }
  return {total, quedan};
}

if (typeof document !== "undefined") {
  const formulario = document.getElementById("condiciones");
  const valor = id => document.getElementById(id).value.trim();
  const salida = document.getElementById("recuento");
  function actualizar() {
    try {
      const {total, quedan} = contarColumnas(valor("grupo"), ["variantes", "equis", "doses"].map(valor));
      const precio = (quedan * 0.75).toLocaleString("es-ES", {style: "currency", currency: "EUR"});
      salida.textContent = quedan === 0 ? "Ninguna columna cumple todos los filtros. Revisa los signos y las condiciones."
        : quedan === 1 ? "Queda 1 columna de " + total + ". Por sí sola no alcanza el mínimo de 2 apuestas."
        : "Quedan " + quedan + " de " + total + " columnas. Importe orientativo de " + precio + ".";
    } catch (error) {
      salida.textContent = error.message;
    }
  }
  formulario.addEventListener("input", actualizar);
  // El navegador restablece los valores después de despachar el evento reset.
  formulario.addEventListener("reset", () => setTimeout(actualizar, 0));
  formulario.addEventListener("submit", e => e.preventDefault());
  actualizar();
  formulario.hidden = false;
}
