"""Shared purpose taxonomy for model extraction and deterministic form matching."""

import re
import unicodedata


# Each detail has one category and a small, auditable set of form aliases.
PURPOSES = {
    "dining": ("food", ("吃飯", "用餐", "聚餐", "朋友聚餐", "與朋友聚餐", "餐費")),
    "meal_delivery": ("food", ("外送餐費", "餐點外送")),
    "train_fare": ("transport", ("火車票", "台鐵車票")),
    "taxi_fare": ("transport", ("計程車費", "搭計程車")),
    "clothing": ("shopping", ("買衣服", "購買衣物")),
    "electronics": ("shopping", ("買電子產品", "購買電子產品")),
    "housing_rent": ("rent", ("房租", "住宅租金", "租屋費")),
    "stage_prop_rent": ("rent", ("舞台道具租金", "租舞台道具")),
    "clinic_fee": ("medical", ("診所看診費", "門診費", "掛號費")),
    "medication": ("medical", ("藥費", "買藥")),
    "tuition": ("education", ("學費", "繳學費")),
    "textbooks": ("education", ("買教科書", "教科書費")),
    "movie_ticket": ("entertainment", ("電影票", "看電影")),
    "concert_ticket": ("entertainment", ("演唱會門票", "演唱會票")),
    "donation": ("other", ("捐款", "慈善捐款")),
}
CATEGORIES = frozenset(category for category, _ in PURPOSES.values()) | {"unknown"}


def purpose_from_text(text: str):
    normalized = unicodedata.normalize("NFKC", text).strip(" \t\n。！!？?")
    # Strip one payment prefix only. Qualifiers and negation stay intact.
    normalized = re.sub(r"^(支付|繳付|付)\s*", "", normalized, count=1)
    for detail, (category, aliases) in PURPOSES.items():
        if normalized in aliases:
            return category, detail
    return "unknown", None
