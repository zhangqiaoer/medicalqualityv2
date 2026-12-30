"""Normalization rules specific to inpatient_record_homepage (住院病案首页)."""

ADMISSION_CONDITION_MAP = {
    "1": "1.有",
    "2": "2.临床未确定",
    "3": "3.情况不明",
    "4": "4.无",
}

PAYMENT_METHOD_MAP = {
    "1": "1.城镇职工基本医疗保险",
    "2": "2.城镇居民基本医疗保险",
    "3": "3.新型农村合作医疗",
    "4": "4.贫困救助",
    "5": "5.商业医疗保险",
    "6": "6.全公费",
    "7": "7.全自费",
    "8": "8.其他社会保险",
    "9": "9.其他",
}

CODE_MAPS = {
    "入院病情": ADMISSION_CONDITION_MAP,
    "主要诊断入院病情": ADMISSION_CONDITION_MAP,
    "其他诊断入院病情": ADMISSION_CONDITION_MAP,
    "医疗付费方式": PAYMENT_METHOD_MAP,
    "性别": {"1": "1.男", "2": "2.女", "0": "0.未知", "9": "9.未说明"},
    "婚姻": {"1": "1.未婚", "2": "2.已婚", "3": "3.丧偶", "4": "4.离婚", "9": "9.其他"},
    "入院途径": {"1": "1.急诊", "2": "2.门诊", "3": "3.其他医疗机构转入", "9": "9.其他"},
    "药物过敏": {"1": "1.无", "2": "2.有"},
    "死亡患者尸检": {"1": "1.是", "2": "2.否"},
    "血型": {"1": "1.A", "2": "2.B", "3": "3.O", "4": "4.AB", "5": "5.不详", "6": "6.未查"},
    "Rh": {"1": "1.阴", "2": "2.阳", "3": "3.不详", "4": "4.未查"},
    "病案质量": {"1": "1.甲", "2": "2.乙", "3": "3.丙"},
    "离院方式": {
        "1": "1.医嘱离院",
        "2": "2.医嘱转院",
        "3": "3.医嘱转社区卫生服务机构/乡镇卫生院",
        "4": "4.非医嘱离院",
        "5": "5.死亡",
        "9": "9.其他",
    },
    "是否有出院31天内再住院计划": {"1": "1.无", "2": "2.有"},
}


def _normalize_code(field_name, value):
    mapping = CODE_MAPS.get(field_name)
    if mapping is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, str)):
        key = str(value).strip()
        if key in mapping:
            return mapping[key]
    return value


def normalize(content, field_name=None):
    if isinstance(content, dict):
        return {k: normalize(v, k) for k, v in content.items()}
    if isinstance(content, list):
        return [normalize(item, field_name) for item in content]
    if field_name is not None:
        return _normalize_code(field_name, content)
    return content
