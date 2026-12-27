// 使い方: node run_query.mjs <サイトのフォルダ> <RDF のフォルダ> <クエリのファイル>
// 画面と同じ処理で、クエリが読むファイルを読み込んで実行し、結果を JSON で出す。
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [site, rdf, queryPath] = process.argv.slice(2);
const oxigraph = await import(pathToFileURL(`${site}/vendor/oxigraph/web.js`));
const { filesOf, loadInto, placeOf, tableOf } = await import(pathToFileURL(`${site}/sparql.js`));
await oxigraph.default({ module_or_path: readFileSync(`${site}/vendor/oxigraph/web_bg.wasm`) });
const text = readFileSync(queryPath, "utf8");
const store = new oxigraph.Store();
for (const name of filesOf(text)) {
  const place = placeOf(name, `${rdf}/`);
  const path = place === name ? `${site}/${name}` : place;
  await loadInto(store, name, new Uint8Array(readFileSync(path)), "http://example.org/");
}
const table = tableOf(store.query(text), text);
console.log(JSON.stringify({ columns: table.columns, rows: table.rows.map((row) => row.map((cell) => cell.text)) }));
