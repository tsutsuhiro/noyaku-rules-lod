// 使い方: node judge_cases.mjs <judge.js> <ページのフォルダ> <組の一覧の JSON>
// 組ごとに、公開する JSON-LD だけから読んだ結果を、1行の JSON で出す。
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [judgePath, site, casesPath] = process.argv.slice(2);
const { judge, conclusion, unreadableRows } = await import(pathToFileURL(judgePath));
const read = (path) => JSON.parse(readFileSync(`${site}/${path}`, "utf8"));
const base = read("index/site.json").base;
const results = JSON.parse(readFileSync(casesPath, "utf8")).map(([number, code]) => {
  const product = read(`product/${number}.jsonld`);
  const rows = judge(product, read(`crop/${code}.jsonld`), `${base}crop/${code}`);
  const unreadable = unreadableRows(product);
  return {
    rows: rows.map((row) => [row.id, row.strict, row.perPest]).sort(),
    unreadable: unreadable.map((row) => row.registeredCropName),
    conclusion: conclusion(rows, unreadable),
  };
});
console.log(JSON.stringify(results));
