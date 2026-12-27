// 公開している RDF のファイルをブラウザの中の RDF ストアに読み込み、SPARQL を実行する。
// 画面(query.js)と、テスト用の実行(tools/run_query.mjs)の両方が使う。

// クエリの先頭の「# 読むファイル: a.ttl、b.nt.gz」から、読むファイルの名前を取り出す。
export function filesOf(queryText) {
  const line = queryText.split("\n").find((l) => l.startsWith("# 読むファイル:"));
  if (!line) return [];
  return line.slice(line.indexOf(":") + 1).split(/[、,]/).map((name) => name.trim()).filter(Boolean);
}

async function gunzip(bytes) {
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

// ファイルの場所。「/」を含む名前(product/24000.ttl など)はサイトの文書、ほかはまとめたファイル。
export function placeOf(name, rdf) {
  return name.includes("/") ? name : `${rdf}${name}`;
}

// この画面では読み込まないファイル(約 200 万トリプル)
export const HEAVY = "applications.nt.gz";

// 1つのファイルをストアに読み込む。名前の末尾で形式を決める。
export async function loadInto(store, name, bytes, base) {
  const zipped = name.endsWith(".gz");
  const data = zipped ? await gunzip(bytes) : bytes;
  const plain = zipped ? name.slice(0, -3) : name;
  const format = plain.endsWith(".nt") ? "application/n-triples" : "text/turtle";
  store.load(data, { format, base_iri: base, lenient: false });
}

function show(term) {
  if (term === undefined || term === null) return { text: "", uri: null };
  if (term.termType === "NamedNode") return { text: term.value, uri: term.value };
  return { text: term.value, uri: null };
}

// SELECT の結果を、列の名前と行に直す。ASK は1行1列にする。
export function tableOf(result, queryText) {
  if (typeof result === "boolean") return { columns: ["結果"], rows: [[{ text: String(result), uri: null }]] };
  if (!Array.isArray(result) || (result.length > 0 && !(result[0] instanceof Map))) {
    return { columns: ["結果"], rows: [[{ text: "この画面は SELECT と ASK の結果だけを表にします。", uri: null }]] };
  }
  const columns = [];
  for (const row of result) for (const key of row.keys()) if (!columns.includes(key)) columns.push(key);
  if (columns.length === 0) {
    const head = /SELECT\s+(DISTINCT\s+)?([^{]*?)\s*WHERE/is.exec(queryText);
    if (head) for (const name of head[2].matchAll(/\?(\w+)/g)) columns.push(name[1]);
  }
  return { columns, rows: result.map((row) => columns.map((column) => show(row.get(column)))) };
}
