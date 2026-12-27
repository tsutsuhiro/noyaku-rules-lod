// 例のクエリを選んで、ページの上で実行する画面。
import init, { Store } from "./vendor/oxigraph/web.js";
import { HEAVY, filesOf, loadInto, placeOf, tableOf } from "./sparql.js";

const element = (id) => document.getElementById(id);
const LIMIT = 200;
let store = null;
const loaded = new Set();
let info = null;
let examples = [];

function say(text) {
  element("status").textContent = text;
}

async function ensureLoaded(names) {
  if (store === null) {
    say("RDF ストアを準備しています。");
    await init();
    store = new Store();
  }
  for (const name of names) {
    if (loaded.has(name)) continue;
    say(`${name} を読み込んでいます。`);
    const response = await fetch(placeOf(name, info.rdf));
    if (!response.ok) throw new Error(`${name} を読めません(${response.status})`);
    await loadInto(store, name, new Uint8Array(await response.arrayBuffer()), info.base);
    loaded.add(name);
  }
}

function render(table) {
  const target = element("rows");
  target.replaceChildren();
  const head = target.insertRow();
  for (const column of table.columns) {
    const th = document.createElement("th");
    th.textContent = column;
    head.append(th);
  }
  for (const row of table.rows.slice(0, LIMIT)) {
    const tr = target.insertRow();
    for (const cell of row) {
      const td = tr.insertCell();
      if (cell.uri) {
        const a = document.createElement("a");
        a.href = cell.uri;
        a.textContent = cell.uri.startsWith(info.base) ? cell.uri.slice(info.base.length) : cell.uri;
        td.append(a);
      } else {
        td.textContent = cell.text;
      }
    }
  }
}

async function run() {
  const text = element("query").value;
  if (filesOf(text).includes(HEAVY)) {
    say(`このクエリは ${HEAVY}(約 200 万トリプル)を読むため、この画面では実行しません。ファイルをダウンロードして、手元の RDF ストアで実行してください。`);
    element("result").hidden = true;
    return;
  }
  element("run").disabled = true;
  try {
    await ensureLoaded(filesOf(text));
    say("実行しています。");
    const started = performance.now();
    const table = tableOf(store.query(text), text);
    const seconds = ((performance.now() - started) / 1000).toFixed(1);
    render(table);
    const shown = Math.min(table.rows.length, LIMIT);
    say(
      `結果は ${table.rows.length.toLocaleString()} 件です(${seconds} 秒)。` +
        (table.rows.length > LIMIT ? `先頭の ${shown} 件を表示しています。` : "") +
        `読み込んだトリプルは ${store.size.toLocaleString()} 件です。`,
    );
    element("result").hidden = false;
  } catch (error) {
    say(`実行できませんでした(${error.message ?? error})。`);
  } finally {
    element("run").disabled = false;
  }
}

function choose(index) {
  const example = examples[index];
  element("query").value = example.text;
  element("files").textContent = `読むファイル: ${example.files.join("、")}`;
}

info = await (await fetch("index/site.json")).json();
examples = await (await fetch("queries.json")).json();
const list = element("examples");
examples.forEach((example, index) => {
  list.append(new Option(example.question, String(index)));
});
list.addEventListener("change", () => choose(Number(list.value)));
element("query").addEventListener("input", () => {
  const names = filesOf(element("query").value);
  element("files").textContent = names.length ? `読むファイル: ${names.join("、")}` : "読むファイルの行(# 読むファイル: …)がありません。";
});
element("form").addEventListener("submit", (event) => {
  event.preventDefault();
  run();
});
const wanted = Number(new URLSearchParams(location.search).get("example") ?? "0");
list.value = String(wanted < examples.length ? wanted : 0);
choose(Number(list.value));
say("例を選んで「実行する」を押してください。");
if (new URLSearchParams(location.search).get("run")) run();
