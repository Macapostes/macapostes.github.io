// Ejecutar con node tools/test_condiciones.js
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const entorno = {};
vm.runInNewContext(fs.readFileSync(__dirname + "/../assets/condiciones.js", "utf8"), entorno);
const contar = entorno.contarColumnas;
assert.equal(contar("1X2 1X2 1X2 1X2", ["", "1", "1"]).quedan, 12);
assert.equal(contar("1X2 ".repeat(14), ["", "", ""]).quedan, 3 ** 14);
assert.equal(contar("1x 12", ["0", "", ""]).quedan, 1);
assert.equal(contar("1X X2", ["", "0", "0"]).quedan, 0);
assert.throws(() => contar("1X 11", ["", "", ""]));
assert.throws(() => contar("1X 12", ["3", "", ""]));
assert.throws(() => contar("12 ".repeat(15), ["", "", ""]));
for (const grupo of ["1X 12 X2", "1X2 X2 12 1X", "1X2 1X2 1X2 1X2"]) {
  const columnas = grupo.split(" ").reduce((cols, signos) =>
    cols.flatMap(c => [...signos].map(s => c + s)), [""]);
  const opciones = ["", "0", "1", "2", "3"];
  for (const v of opciones) for (const x of opciones) for (const d of opciones) {
    const buenas = columnas.filter(c =>
      (!v || c.replaceAll("1", "").length === Number(v)) &&
      (!x || c.split("X").length - 1 === Number(x)) &&
      (!d || c.split("2").length - 1 === Number(d)));
    assert.equal(contar(grupo, [v, x, d]).quedan, buenas.length);
  }
}
