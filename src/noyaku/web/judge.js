// 公開している JSON-LD(製品の文書と、作物の文書)だけを使って、
// ある製品の適用表の行の登録内容を、ある作物に使えるかを判定する。
//
// 使える行が複数の段数にあるとき、段数のいちばん小さい登録の内容に従う(通知 Q&A の Q3、Q7)。
// 段数を製品の全行で比べた結果と、同じ病害虫・雑草の行どうしで比べた結果の両方を返す。
// 2つの結果が違う行は、どちらとも決めない。

export const STATUS_APPLIES = "この登録内容に従う";
export const STATUS_OVERRIDDEN = "より狭い作物名の登録に従う";
export const STATUS_EXCLUDED = "除外されている";
export const STATUS_NOT_EXTENDED = "この作物には使えない";
export const STATUS_UNINTERPRETED = "読み方を決められない";

const NOT_COVERING = {
  "basis-excluded": STATUS_EXCLUDED,
  "basis-not-extended": STATUS_NOT_EXTENDED,
  "basis-uninterpreted": STATUS_UNINTERPRETED,
};

const list = (value) => (value === undefined ? [] : Array.isArray(value) ? value : [value]);
const idOf = (value) => (value && typeof value === "object" ? value["@id"] : undefined);
const text = (value) => (value && typeof value === "object" ? value["@value"] : value);
const localName = (id) => id.slice(id.indexOf(":") + 1).split("#").pop();

function nodes(document, type) {
  return list(document["@graph"]).filter((node) => list(node["@type"]).includes(type));
}

function statuses(rows, keyOf) {
  const best = new Map();
  for (const row of rows) {
    if (row.covers) best.set(keyOf(row), Math.min(best.get(keyOf(row)) ?? row.level, row.level));
  }
  return rows.map((row) => {
    if (!row.covers) return NOT_COVERING[row.basis] ?? STATUS_UNINTERPRETED;
    return row.level > best.get(keyOf(row)) ? STATUS_OVERRIDDEN : STATUS_APPLIES;
  });
}

// 製品の文書と作物の文書から、その作物に関係する適用表の行を返す。関係しない行は返さない。
export function judge(productDocument, cropDocument, cropUri) {
  const reaches = new Map();
  for (const reach of nodes(cropDocument, "nrl:Reach")) {
    if (idOf(reach["nrl:targetCrop"]) === cropUri) reaches.set(idOf(reach["nrl:registeredAs"]), reach);
  }
  const rows = [];
  for (const application of nodes(productDocument, "nrl:Application")) {
    const reach = reaches.get(idOf(application["nrl:crop"]));
    if (!reach) continue;
    rows.push({
      id: application["@id"],
      reachId: reach["@id"],
      registeredCropName: text(application["nrl:registeredCropName"]),
      pestName: text(application["nrl:registeredPestName"]) ?? "",
      basis: localName(idOf(reach["nrl:basis"])),
      covers: reach["nrl:covers"] === true,
      level: reach["nrl:level"],
      needsReview: reach["nrl:needsReview"] === true,
      basedOn: list(reach["nrl:basedOn"]).map((item) => localName(idOf(item))),
      application,
    });
  }
  const strict = statuses(rows, () => "");
  const perPest = statuses(rows, (row) => row.pestName);
  return rows.map((row, index) => ({ ...row, strict: strict[index], perPest: perPest[index] }));
}

export const DAYS_WITHIN = "収穫前日数を満たす";
export const DAYS_OUTSIDE = "収穫前日数を満たさない";
export const DAYS_UNKNOWN = "使用時期の文で確認";

// 使用日から収穫日までの日数。日付は "YYYY-MM-DD"。読めない日付や、収穫が使用より前なら null。
export function daysBetween(useDate, harvestDate) {
  const pattern = /^\d{4}-\d{2}-\d{2}$/;
  if (!pattern.test(useDate ?? "") || !pattern.test(harvestDate ?? "")) return null;
  const days = (Date.parse(`${harvestDate}T00:00:00Z`) - Date.parse(`${useDate}T00:00:00Z`)) / 86400000;
  return Number.isInteger(days) && days >= 0 ? days : null;
}

// 適用表の行の収穫前日数と、入力の日数を比べる。
// 収穫前日数が数値で付いていない行(使用時期の文がほかの書き方の行)は、範囲内とも範囲外とも言わない。
export function compareDays(application, daysBeforeHarvest) {
  const limit = application["nrl:preHarvestDays"];
  if (!Number.isInteger(limit) || !Number.isInteger(daysBeforeHarvest)) return DAYS_UNKNOWN;
  return daysBeforeHarvest >= limit ? DAYS_WITHIN : DAYS_OUTSIDE;
}

// 作物名の一覧にない作物名の行。どの作物に使えるかを判定できない。
export function unreadableRows(productDocument) {
  return nodes(productDocument, "nrl:Application")
    .filter((application) => !application["nrl:crop"])
    .map((application) => ({
      id: application["@id"],
      registeredCropName: text(application["nrl:registeredCropName"]),
      pestName: text(application["nrl:registeredPestName"]) ?? "",
    }));
}

const REVIEW = "ラベルでの確認が必要です。";

// 画面に出す1行ぶんの結論。確信が持てないときは、ラベルでの確認を求める。
// unreadable は、その製品の、作物名を判定できない行。あれば「見つかりません」とは言わない。
export function conclusion(rows, unreadable = []) {
  const nothing = unreadable.length > 0 ? REVIEW : "この作物に使える登録は見つかりませんでした。";
  if (rows.length === 0) return nothing;
  const applying = rows.filter((row) => row.strict === STATUS_APPLIES || row.perPest === STATUS_APPLIES);
  const undecided = rows.some((row) => row.strict === STATUS_UNINTERPRETED);
  if (applying.length === 0) return undecided ? REVIEW : nothing;
  const unsure = undecided || rows.some((row) => row.strict !== row.perPest);
  const reviewed = applying.some((row) => row.needsReview);
  return unsure || reviewed ? REVIEW : "この作物に使える登録があります。";
}
