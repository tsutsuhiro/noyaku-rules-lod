"""登録された作物名の登録を、ある作物に使えるかの読み方と、登録が重なったときにどちらに従うか。

根拠は、農林水産省の通知「農薬の適用病害虫の範囲及び使用方法に係る適用農作物等の名称について」
(平成31年3月29日付け 30消安第6281号)と、その Q&A(令和元年7月末時点)。
https://www.maff.go.jp/j/nouyaku/attach/pdf/index-2.pdf

ここが返すのは登録の内容から読み取れることで、実際に使えるかはラベルで確かめる。
読み方を決められないものは「解釈未確定」とし、使えるとは扱わない。
"""

from dataclasses import dataclass

from noyaku.crops import (
    KIND_ALIAS,
    KIND_CONDITION,
    KIND_EXCLUSION,
    KIND_EXCLUSION_WITH_CONDITION,
    Crop,
    CropMaster,
)
from noyaku.source_files import CROP_NAME_COLUMN, PEST_COLUMN

# 根拠の型
BASIS_DIRECT = "直接登録"
BASIS_OWN_CONDITION = "直接登録(条件付き)"
BASIS_MUTUAL_ALIAS = "別名の登録(相互に及ぶ)"
BASIS_BASE_OF_ALIAS = "作物名の登録(別名に及ぶ)"
BASIS_GROUP = "作物群経由(基本)"
BASIS_GROUP_EXCLUSION = "作物群経由(除外付き・除外に該当せず)"
BASIS_GROUP_CONDITION = "作物群経由(条件付き)"
BASIS_OLD_GROUP = "旧作物群経由"
BASIS_FORMER_CLASS = "旧分類の作物群経由"
BASIS_EXCLUDED = "除外に該当"
BASIS_NOT_EXTENDED = "別名・品種名での登録(及ばない)"
BASIS_UNINTERPRETED = "解釈未確定"

COVERING_BASES = frozenset(
    {
        BASIS_DIRECT,
        BASIS_OWN_CONDITION,
        BASIS_MUTUAL_ALIAS,
        BASIS_BASE_OF_ALIAS,
        BASIS_GROUP,
        BASIS_GROUP_EXCLUSION,
        BASIS_GROUP_CONDITION,
        BASIS_OLD_GROUP,
        BASIS_FORMER_CLASS,
    }
)

# 行ごとの結果
STATUS_APPLIES = "この登録内容に従う"
STATUS_OVERRIDDEN = "より狭い作物名の登録に従う"
STATUS_EXCLUDED = "除外されている"
STATUS_NOT_EXTENDED = "この作物には使えない"
STATUS_UNINTERPRETED = "読み方を決められない"

# 優先の単位(通知の文面からは決まらないので、2つの読みを持つ)
MODE_STRICT = "製品単位"
MODE_PER_PEST = "病害虫単位"

REF_PRINCIPLE = "Q&A 基本的な考え方"

# Q6: みずなとみぶなは同じ作物として扱い、一方の登録を他方にも使える
MUTUAL_ALIASES: tuple[tuple[str, str], ...] = (("みずな", "みぶな"),)

# Q5: 廃止された作物群の、旧い構成の作物
OLD_GROUP_MEMBERS: dict[str, tuple[str, ...]] = {
    "うり類(漬物用)": (
        "赤毛うり",
        "食用ひょうたん",
        "食用へちま",
        "しろうり",
        "漬物用すいか",
        "漬物用まくわうり",
        "漬物用メロン",
        "とうがん",
        "はやとうり",
        "ゆうがお",
    ),
}

# Q4: 分類が移った作物には、移る前の作物群の登録も使える
FORMER_CLASS_GROUPS: dict[str, tuple[str, ...]] = {"にんじん(葉)": ("せり科葉菜類",)}

_EXCLUDED = "除外"
_NOT_EXCLUDED = "除外でない"
_UNCERTAIN = "未確定"


@dataclass(frozen=True)
class Coverage:
    basis: str
    level: int  # 0 が作物そのもの。大きいほど広い作物群
    refs: tuple[str, ...]
    needs_review: bool

    @property
    def covers(self) -> bool:
        return self.basis in COVERING_BASES


@dataclass(frozen=True)
class RowVerdict:
    row_index: int
    coverage: Coverage | None
    status: str | None


def _uninterpreted(level: int) -> Coverage:
    return Coverage(BASIS_UNINTERPRETED, level, (), True)


def _is_mutual_alias(first: str, second: str) -> bool:
    return (first, second) in MUTUAL_ALIASES or (second, first) in MUTUAL_ALIASES


def _relate_same_class(master: CropMaster, registered: Crop, target: Crop) -> Coverage:
    """同じ分類(作物コードの先頭14桁が同じ)の、枝番だけが違う項目どうし。"""
    if target.is_base and not registered.is_base:
        kind = master.kind(registered.code)
        if kind == KIND_CONDITION:
            return Coverage(BASIS_OWN_CONDITION, 0, (), True)
        if kind == KIND_ALIAS:
            if _is_mutual_alias(registered.name, target.name):
                return Coverage(BASIS_MUTUAL_ALIAS, 0, ("Q6",), False)
            return Coverage(BASIS_NOT_EXTENDED, 0, ("Q8", "Q9", "Q10"), False)
        return _uninterpreted(0)
    if registered.is_base and not target.is_base and master.kind(target.code) == KIND_ALIAS:
        return Coverage(BASIS_BASE_OF_ALIAS, 0, ("Q6", "Q8"), False)
    return _uninterpreted(0)


def _exclusion_state(master: CropMaster, registered: Crop, target: Crop) -> str:
    """除外付きの項目が、target を除外しているか。"""
    resolved, unresolved = master.resolve_exclusions(registered.code)
    uncertain = bool(unresolved)
    for excluded in resolved:
        coverage = relate(master, excluded, target)
        if coverage is None or coverage.basis == BASIS_EXCLUDED:
            continue
        if coverage.basis in {
            BASIS_DIRECT,
            BASIS_MUTUAL_ALIAS,
            BASIS_BASE_OF_ALIAS,
            BASIS_GROUP,
            BASIS_GROUP_EXCLUSION,
            BASIS_OLD_GROUP,
        }:
            return _EXCLUDED
        uncertain = True
    return _UNCERTAIN if uncertain else _NOT_EXCLUDED


def _relate_via_group(
    master: CropMaster,
    registered: Crop,
    target: Crop,
    level: int,
    plain_basis: str,
    refs: tuple[str, ...],
) -> Coverage:
    """registered が、target を含む作物群(またはその派生の項目)である場合。"""
    is_current_group = plain_basis == BASIS_GROUP
    if registered.is_base:
        return Coverage(plain_basis, level, refs, not is_current_group)
    kind = master.kind(registered.code)
    if kind == KIND_CONDITION:
        basis = BASIS_GROUP_CONDITION if is_current_group else plain_basis
        return Coverage(basis, level, refs, True)
    if kind in {KIND_EXCLUSION, KIND_EXCLUSION_WITH_CONDITION}:
        state = _exclusion_state(master, registered, target)
        if state == _EXCLUDED:
            return Coverage(BASIS_EXCLUDED, level, refs, False)
        if state == _UNCERTAIN:
            return _uninterpreted(level)
        if not is_current_group:
            return Coverage(plain_basis, level, refs, True)
        basis = BASIS_GROUP_EXCLUSION if kind == KIND_EXCLUSION else BASIS_GROUP_CONDITION
        return Coverage(basis, level, refs, True)
    return _uninterpreted(level)


def relate(master: CropMaster, registered: Crop, target: Crop) -> Coverage | None:
    """registered(登録された作物名の項目)の登録を、target(使う作物の項目)に使えるか。

    関係がなければ None。関係はあるが読み方を決められなければ「解釈未確定」。
    """
    if registered.code == target.code:
        return Coverage(BASIS_DIRECT, 0, (), False)
    if registered.code[:14] == target.code[:14]:
        return _relate_same_class(master, registered, target)

    registered_base = master.base_of(registered.code)
    if registered_base is None:
        return None
    for level, group in enumerate(master.ancestor_groups(target.code), start=1):
        if registered_base.code == group.code:
            refs = (REF_PRINCIPLE,)
            return _relate_via_group(master, registered, target, level, BASIS_GROUP, refs)

    target_base = master.base_of(target.code) or target
    if target_base.name in OLD_GROUP_MEMBERS.get(registered_base.name, ()):
        return _relate_via_group(master, registered, target, 1, BASIS_OLD_GROUP, ("Q1", "Q5"))
    if registered_base.name in FORMER_CLASS_GROUPS.get(target_base.name, ()):
        if registered.is_base:
            return Coverage(BASIS_FORMER_CLASS, 1, ("Q4",), True)
        return _uninterpreted(1)
    return None


def _status_without_precedence(coverage: Coverage | None) -> str | None:
    if coverage is None:
        return None
    if coverage.basis == BASIS_EXCLUDED:
        return STATUS_EXCLUDED
    if coverage.basis == BASIS_NOT_EXTENDED:
        return STATUS_NOT_EXTENDED
    if coverage.basis == BASIS_UNINTERPRETED:
        return STATUS_UNINTERPRETED
    return STATUS_APPLIES


def judge_product(
    master: CropMaster,
    rows: list[dict[str, str]],
    target: Crop,
    mode: str = MODE_STRICT,
) -> list[RowVerdict]:
    """1つの製品の登録行を、target について読む。行と同じ順で結果を返す。

    使える行が複数の段にあるとき、いちばん個別の段の登録内容に従う(Q3、Q7)。
    MODE_STRICT は製品の全行で、MODE_PER_PEST は同じ病害虫雑草の行どうしで段を比べる。
    """
    coverages: list[Coverage | None] = []
    for row in rows:
        registered = master.by_name(row[CROP_NAME_COLUMN])
        coverages.append(None if registered is None else relate(master, registered, target))

    def key(index: int) -> str:
        return rows[index][PEST_COLUMN] if mode == MODE_PER_PEST else ""

    best_level: dict[str, int] = {}
    for index, coverage in enumerate(coverages):
        if coverage is not None and coverage.covers:
            best_level[key(index)] = min(best_level.get(key(index), coverage.level), coverage.level)

    verdicts: list[RowVerdict] = []
    for index, coverage in enumerate(coverages):
        status = _status_without_precedence(coverage)
        if coverage is not None and coverage.covers and coverage.level > best_level[key(index)]:
            status = STATUS_OVERRIDDEN
        verdicts.append(RowVerdict(index, coverage, status))
    return verdicts
