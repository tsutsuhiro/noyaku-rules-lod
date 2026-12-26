import { STATUS_APPLIES, STATUS_OVERRIDDEN, conclusion, judge, unreadableRows } from "./judge.js";

const element = (id) => document.getElementById(id);
const json = async (path) => {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
};
const normalize = (value) => value.normalize("NFKC").trim();
const text = (value) => (value && typeof value === "object" ? value["@value"] : value) ?? "";

const [products, crops, siteInfo] = await Promise.all([
  json("index/products.json"),
  json("index/crops.json"),
  json("index/site.json"),
]);
const productByKey = new Map();
for (const [number, name] of products) {
  productByKey.set(number, number);
  if (!productByKey.has(normalize(name))) productByKey.set(normalize(name), number);
}
const cropByName = new Map(crops.map(([code, name]) => [normalize(name), code]));
element("products").append(
  ...products.map(([number, name]) => new Option(`${name}(登録番号 ${number})`, number)),
);
element("crops").append(...crops.map(([, name]) => new Option(name)));

function cell(row, content, link) {
  const td = row.insertCell();
  if (link) {
    const anchor = document.createElement("a");
    anchor.href = link;
    anchor.textContent = content;
    td.append(anchor);
  } else {
    td.textContent = content;
  }
}

const page = (uri) => {
  const [documentUri, fragment] = uri.split("#");
  const path = documentUri.slice(siteInfo.base.length);
  return `${path}.html${fragment ? "#" + fragment : ""}`;
};

async function show(productKey, cropName) {
  element("result").hidden = true;
  const number = productByKey.get(normalize(productKey));
  const code = cropByName.get(normalize(cropName));
  if (!number || !code) {
    element("message").textContent = !number
      ? "この登録番号または名称の製品が、データにありません。"
      : "この名前の作物が、データにありません。候補から選んでください。";
    return;
  }
  element("message").textContent = "読み込んでいます。";
  const [productDocument, cropDocument] = await Promise.all([
    json(`product/${number}.jsonld`),
    json(`crop/${code}.jsonld`),
  ]);
  const cropNode = cropDocument["@graph"].find((node) => node["@id"].endsWith(`/crop/${code}`));
  const productNode = productDocument["@graph"].find((node) => node["@id"].endsWith(`/product/${number}`));
  const rows = judge(productDocument, cropDocument, cropNode["@id"]);
  rows.sort((a, b) => a.level - b.level || a.pestName.localeCompare(b.pestName, "ja"));
  const unreadable = unreadableRows(productDocument);
  element("conclusion").textContent = conclusion(rows, unreadable);
  element("unreadable").textContent =
    unreadable.length === 0
      ? ""
      : `この製品には、作物名が作物の一覧にない登録行が ${unreadable.length} 件あります(` +
        [...new Set(unreadable.map((row) => row.registeredCropName))].join("、") +
        ")。この画面では、どの作物に及ぶかを読めません。製品のラベルで確かめてください。";
  element("subject").textContent =
    `${text(productNode["skos:prefLabel"])}(登録番号 ${number})と ${text(cropNode["skos:prefLabel"])}。関係する登録行は ${rows.length} 件です。`;
  const table = element("rows");
  table.replaceChildren();
  const head = table.insertRow();
  for (const title of ["登録された作物名", "病害虫・雑草", "根拠", "段", "製品単位の読み", "病害虫単位の読み", "使用時期", "本剤の使用回数", "希釈倍数・使用量", "使用方法"]) {
    const th = document.createElement("th");
    th.textContent = title;
    head.append(th);
  }
  for (const row of rows) {
    const tr = table.insertRow();
    const agree = row.strict === row.perPest;
    tr.className = !agree ? "unsure" : row.strict === STATUS_APPLIES ? "applies" : row.strict === STATUS_OVERRIDDEN ? "overridden" : "other";
    cell(tr, row.registeredCropName, page(row.id));
    cell(tr, row.pestName);
    cell(tr, siteInfo.basis[row.basis] ?? row.basis, page(row.reachId));
    cell(tr, String(row.level));
    cell(tr, row.strict);
    cell(tr, row.perPest);
    cell(tr, text(row.application["nrl:usageTime"]));
    cell(tr, text(row.application["nrl:useCount"]));
    cell(tr, text(row.application["nrl:dilution"]));
    cell(tr, text(row.application["nrl:method"]));
  }
  element("message").textContent = "";
  element("result").hidden = false;
}

element("form").addEventListener("submit", (event) => {
  event.preventDefault();
  const product = element("product").value;
  const crop = element("crop").value;
  history.replaceState(null, "", `?product=${encodeURIComponent(product)}&crop=${encodeURIComponent(crop)}`);
  show(product, crop).catch((error) => {
    element("message").textContent = `読み込めませんでした(${error.message})。`;
  });
});

const query = new URLSearchParams(location.search);
if (query.get("product") && query.get("crop")) {
  element("product").value = query.get("product");
  element("crop").value = query.get("crop");
  element("form").requestSubmit();
}
