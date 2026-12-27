import {
  DAYS_OUTSIDE,
  STATUS_APPLIES,
  STATUS_OVERRIDDEN,
  compareDays,
  conclusion,
  daysBetween,
  judge,
  unreadableRows,
} from "./judge.js";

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

async function show(productKey, cropName, useDate, harvestDate) {
  element("result").hidden = true;
  const number = productByKey.get(normalize(productKey));
  const code = cropByName.get(normalize(cropName));
  if (!number || !code) {
    element("message").textContent = !number
      ? "この登録番号または名称の農薬は、データにありません。"
      : "この名前の作物は、データにありません。候補から選んでください。";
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
      : `この農薬の適用表には、作物名の一覧にない作物名の行が ${unreadable.length} 行あります(` +
        [...new Set(unreadable.map((row) => row.registeredCropName))].join("、") +
        ")。これらの行は、どの作物が対象かを判定できません。農薬のラベルで確認してください。";
  element("subject").textContent =
    `${text(productNode["skos:prefLabel"])}(登録番号 ${number})の適用表のうち、` +
    `${text(cropNode["skos:prefLabel"])}に関係する行は ${rows.length} 行です。`;
  const days = daysBetween(useDate, harvestDate);
  element("days").textContent =
    days === null
      ? useDate || harvestDate
        ? "使用日と収穫日の両方を入れると(収穫日は使用日以降)、収穫前日数と比べます。"
        : ""
      : `入力した日付では、使用は収穫の ${days} 日前です。「この行に従う」と表示された行の収穫前日数と比べます。` +
        "使用時期の欄が「収穫N日前まで」「収穫前日まで」以外の行は、使用時期の文で確認してください。";
  const table = element("rows");
  table.replaceChildren();
  table.hidden = rows.length === 0;
  const head = table.insertRow();
  for (const title of ["適用表の作物名", "病害虫・雑草", "根拠", "作物名の広さ", "適用表全体で比べた場合", "病害虫・雑草ごとに比べた場合", "使用時期", ...(days === null ? [] : ["入力した日付との比較"]), "本剤の使用回数", "希釈倍数・使用量", "使用方法"]) {
    const th = document.createElement("th");
    th.textContent = title;
    head.append(th);
  }
  let outside = 0;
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
    if (days !== null) {
      const applies = row.strict === STATUS_APPLIES || row.perPest === STATUS_APPLIES;
      const result = applies ? compareDays(row.application, days) : "";
      cell(tr, result);
      if (result === DAYS_OUTSIDE) {
        tr.lastChild.className = "outside";
        outside += 1;
      }
    }
    cell(tr, text(row.application["nrl:useCount"]));
    cell(tr, text(row.application["nrl:dilution"]));
    cell(tr, text(row.application["nrl:method"]));
  }
  if (outside > 0) {
    element("conclusion").textContent += `入力した日付では、収穫前日数を満たさない行が ${outside} 行あります。`;
  }
  element("message").textContent = "";
  element("result").hidden = false;
}

element("form").addEventListener("submit", (event) => {
  event.preventDefault();
  const product = element("product").value;
  const crop = element("crop").value;
  const useDate = element("useDate").value;
  const harvestDate = element("harvestDate").value;
  const parameters = new URLSearchParams({ product, crop });
  if (useDate) parameters.set("use", useDate);
  if (harvestDate) parameters.set("harvest", harvestDate);
  history.replaceState(null, "", `?${parameters}`);
  show(product, crop, useDate, harvestDate).catch((error) => {
    element("message").textContent = `読み込めませんでした(${error.message})。`;
  });
});

const query = new URLSearchParams(location.search);
if (query.get("product") && query.get("crop")) {
  element("product").value = query.get("product");
  element("crop").value = query.get("crop");
  element("useDate").value = query.get("use") ?? "";
  element("harvestDate").value = query.get("harvest") ?? "";
  element("form").requestSubmit();
}
