"""日摊 · 核心计算引擎。

把一次性支出摊到每一天，并回答三个问题：

1. 这件东西每天到底花我多少钱？（折旧 + 电费 + 耗材）
2. 我已经用回多少本？（使用进度 / 替代节省 两种口径）
3. 什么时候算真正回本？

设计约定
--------
* 全部按「自然日」计算，购买当天记为第 1 天。这样不会因为夏令时
  或时区换算出现 23/25 小时的误差，也符合普通人的记账直觉。
* 金额一律为元，电量单位为千瓦时（度），功率单位为瓦。
* 计算函数是纯函数：同样的输入（含 ``today``）永远得到同样的输出，
  方便服务端与前端用同一组测试向量互相校验。
"""

from __future__ import annotations

import calendar
import math
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple

APP_NAME = "日摊"
APP_ID = "dailycost"

#: 分类键 -> 中文名。键会写进数据库，改名只改值。
CATEGORIES: Dict[str, str] = {
    "digital": "数码",
    "appliance": "家电",
    "furniture": "家具",
    "kitchen": "厨具",
    "clothing": "服饰",
    "transport": "交通",
    "sport": "运动",
    "entertainment": "娱乐",
    "other": "其他",
}

LIFE_UNITS: Dict[str, str] = {
    "day": "天",
    "month": "个月",
    "year": "年",
}

PAYBACK_MODES: Dict[str, str] = {
    "usage": "使用进度",
    "saving": "替代节省",
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "electricity_price": 0.6,
    "payback_mode": "usage",
    "currency": "CNY",
}

MAX_PRICE = 1_000_000_000.0
MAX_LIFE_DAYS = 365 * 200
MAX_POWER_W = 100_000.0
MAX_OTHER_DAILY = 100_000.0

# 展示用：一个月按 30.4375 天（365.25 / 12）折算，仅在估算时使用。
MONTH_DAYS = 30.4375


class ValidationError(ValueError):
    """字段校验失败，``fields`` 里是 字段名 -> 中文提示。"""

    def __init__(self, fields: Dict[str, str], message: str = "请检查填写的内容") -> None:
        super().__init__(message)
        self.fields = fields
        self.message = message


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------
def to_float(value: Any, default: float = 0.0) -> float:
    """把前端传来的任意值安全地转成 float。空值回退到默认值。"""
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number) or math.isinf(number):
        return default
    return number


def to_bool(value: Any, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value).strip().lower() in {"1", "true", "yes", "on", "y"}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def today_local() -> date:
    return date.today()


def parse_date(value: Any, default: Optional[date] = None) -> Optional[date]:
    """接受 ``YYYY-MM-DD`` / ``YYYY/MM/DD`` / ``YYYY.MM.DD`` / date / datetime。"""
    if value is None or value == "":
        return default
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return default
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    # 兼容带时区的 ISO 时间戳：只取日期部分再试一次。
    head = text[:10]
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(head, fmt).date()
        except ValueError:
            continue
    return default


def add_months(day: date, months: int) -> date:
    """按自然月加减，月底自动收敛（1 月 31 日 + 1 月 = 2 月 28/29 日）。"""
    total = (day.year * 12 + day.month - 1) + int(months)
    year, month_index = divmod(total, 12)
    month = month_index + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def life_to_days(purchase: date, value: Any, unit: Any) -> int:
    """把「预计使用时长」换算成自然日。

    月、年按真实日历换算：2024-02-29 起算一年是 365 天，2023-03-01
    起算一年是 366 天。这样「预计用到哪天」比固定 365 更符合直觉。
    """
    amount = to_float(value)
    unit = str(unit or "day")
    if unit == "month":
        months = int(round(amount))
        days = (add_months(purchase, months) - purchase).days
    elif unit == "year":
        months = int(round(amount * 12))
        days = (add_months(purchase, months) - purchase).days
    else:
        days = int(round(amount))
    return max(1, min(days, MAX_LIFE_DAYS))


def money(value: float) -> float:
    """保留两位小数，并消掉 -0.0。"""
    rounded = round(float(value) + 1e-9, 2)
    return 0.0 if rounded == 0 else rounded


def ratio(value: float, digits: int = 4) -> float:
    return round(float(value) + 1e-9, digits)


def iso(day: Optional[date]) -> Optional[str]:
    return day.isoformat() if day else None


# --------------------------------------------------------------------------
# 输入归一化 + 校验
# --------------------------------------------------------------------------
def _electricity_defaults() -> Dict[str, Any]:
    return {
        "enabled": False,
        "power_w": 0.0,
        "hours_per_day": 0.0,
        "days_per_week": 7.0,
        "standby_w": 0.0,
        "price": None,
    }


def normalize_item(raw: Optional[Dict[str, Any]], settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """把任意来源的 item 字典整理成内部结构，非法字段抛 ValidationError。

    只做「形状 + 范围」校验，不计算。未提供的字段使用默认值，
    因此同一个函数既能处理新建（部分字段）也能处理导入（完整字段）。
    """
    raw = raw or {}
    settings = settings or {}
    fields: Dict[str, str] = {}

    name = str(raw.get("name") or "").strip()
    if not name:
        fields["name"] = "给这件东西起个名字吧"
    elif len(name) > 80:
        fields["name"] = "名字最多 80 个字"

    category = str(raw.get("category") or "other").strip()
    if category not in CATEGORIES:
        category = "other"

    purchase = parse_date(raw.get("purchase_date"))
    if purchase is None:
        fields["purchase_date"] = "请选择购买日期"
    elif purchase.year < 1900 or purchase.year > 2100:
        fields["purchase_date"] = "购买日期超出可计算范围（1900–2100）"

    price = to_float(raw.get("price"), -1)
    if price < 0:
        fields["price"] = "价格不能是负数"
    elif price > MAX_PRICE:
        fields["price"] = "价格超出可计算范围"

    residual = to_float(raw.get("residual"), 0)
    if residual < 0:
        fields["residual"] = "残值不能是负数"
    elif price >= 0 and residual > price + 1e-9:
        fields["residual"] = "残值不能高于购买价格"

    life_value = to_float(raw.get("life_value"), 0)
    if life_value <= 0:
        fields["life_value"] = "预计使用时长要大于 0"
    life_unit = str(raw.get("life_unit") or "year").strip()
    if life_unit not in LIFE_UNITS:
        life_unit = "year"
    if purchase and life_value > 0:
        if life_to_days(purchase, life_value, life_unit) > MAX_LIFE_DAYS:
            fields["life_value"] = "预计使用时长不能超过 200 年"

    mode = str(raw.get("payback_mode") or settings.get("payback_mode") or "usage").strip()
    if mode not in PAYBACK_MODES:
        mode = "usage"

    alt_daily = to_float(raw.get("alt_daily_cost"), 0)
    if alt_daily < 0:
        fields["alt_daily_cost"] = "替代方案日成本不能是负数"
    elif alt_daily > MAX_OTHER_DAILY:
        fields["alt_daily_cost"] = "替代方案日成本超出可计算范围"

    other_daily = to_float(raw.get("other_daily_cost"), 0)
    if other_daily < 0:
        fields["other_daily_cost"] = "日均耗材/维护成本不能是负数"
    elif other_daily > MAX_OTHER_DAILY:
        fields["other_daily_cost"] = "日均耗材/维护成本超出可计算范围"

    electricity_raw = raw.get("electricity")
    if not isinstance(electricity_raw, dict):
        electricity_raw = {}
    electricity = _electricity_defaults()
    electricity["enabled"] = to_bool(electricity_raw.get("enabled"), False)
    power_w = to_float(electricity_raw.get("power_w"), 0)
    hours = to_float(electricity_raw.get("hours_per_day"), 0)
    dpw = to_float(electricity_raw.get("days_per_week"), 7)
    standby = to_float(electricity_raw.get("standby_w"), 0)
    elec_price_raw = electricity_raw.get("price")
    elec_price = None if elec_price_raw in (None, "") else to_float(elec_price_raw, -1)

    if power_w < 0 or power_w > MAX_POWER_W:
        fields["power_w"] = "运行功率需在 0–100000 瓦之间"
    if hours < 0 or hours > 24:
        fields["hours_per_day"] = "每天使用时长需在 0–24 小时之间"
    if dpw < 0 or dpw > 7:
        fields["days_per_week"] = "每周使用天数需在 0–7 天之间"
    if standby < 0 or standby > 10_000:
        fields["standby_w"] = "待机功率需在 0–10000 瓦之间"
    if elec_price is not None and (elec_price < 0 or elec_price > 100):
        fields["electricity_price"] = "电价需在 0–100 元/度之间"
    if electricity["enabled"] and power_w <= 0 and standby <= 0:
        fields["power_w"] = "电器请填写运行功率或待机功率"

    electricity.update(
        {
            "power_w": power_w,
            "hours_per_day": hours,
            "days_per_week": dpw,
            "standby_w": standby,
            "price": elec_price,
        }
    )

    note = str(raw.get("note") or "").strip()
    if len(note) > 500:
        fields["note"] = "备注最多 500 个字"

    if fields:
        raise ValidationError(fields)

    return {
        "name": name,
        "category": category,
        "purchase_date": iso(purchase),  # type: ignore[arg-type]
        "price": money(price),
        "residual": money(residual),
        "life_value": round(life_value, 2),
        "life_unit": life_unit,
        "payback_mode": mode,
        "alt_daily_cost": money(alt_daily),
        "other_daily_cost": money(other_daily),
        "electricity": {
            "enabled": bool(electricity["enabled"]),
            "power_w": round(power_w, 1),
            "hours_per_day": round(hours, 2),
            "days_per_week": round(dpw, 2),
            "standby_w": round(standby, 1),
            "price": None if electricity["price"] is None else round(float(electricity["price"]), 4),
        },
        "note": note,
        "archived": to_bool(raw.get("archived"), False),
    }


# --------------------------------------------------------------------------
# 核心计算
# --------------------------------------------------------------------------
def compute_item(
    item: Dict[str, Any],
    today: Optional[date] = None,
    settings: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """计算一件物品的全部指标，返回原字段 + ``calc`` 子字典。

    ``item`` 可以来自数据库（扁平）或 ``normalize_item``（嵌套 electricity），
    这里两种形状都接受，方便测试与导入。
    """
    settings = settings or {}
    today = today or today_local()
    purchase = parse_date(item.get("purchase_date"))
    if purchase is None:
        raise ValidationError({"purchase_date": "请选择购买日期"})

    price = to_float(item.get("price"), 0)
    residual = clamp(to_float(item.get("residual"), 0), 0, price)
    depreciable = max(0.0, price - residual)

    life_value = to_float(item.get("life_value"), 0)
    life_unit = str(item.get("life_unit") or "day")
    expected = life_to_days(purchase, life_value, life_unit)
    end_date = purchase + timedelta(days=expected - 1)

    elapsed = (today - purchase).days + 1 if today >= purchase else 0
    elapsed = max(0, elapsed)
    upcoming = today < purchase
    remaining = max(0, expected - elapsed)
    overdue = max(0, elapsed - expected)
    usage_ratio = elapsed / expected if expected else 0.0

    daily_dep = depreciable / expected if expected else 0.0
    accrued_dep = min(daily_dep * elapsed, depreciable)
    book_value = max(0.0, price - accrued_dep)
    dep_ratio = (accrued_dep / depreciable) if depreciable > 0 else 1.0

    elec = item.get("electricity")
    if not isinstance(elec, dict):
        elec = {
            "enabled": to_bool(item.get("electricity_enabled"), False),
            "power_w": item.get("power_w"),
            "hours_per_day": item.get("hours_per_day"),
            "days_per_week": item.get("days_per_week"),
            "standby_w": item.get("standby_w"),
            "price": item.get("electricity_price"),
        }
    elec_enabled = to_bool(elec.get("enabled"), False)
    power_w = to_float(elec.get("power_w"), 0)
    hours = clamp(to_float(elec.get("hours_per_day"), 0), 0, 24)
    dpw = clamp(to_float(elec.get("days_per_week"), 7), 0, 7)
    standby_w = max(0.0, to_float(elec.get("standby_w"), 0))
    if elec.get("price") in (None, ""):
        price_per_kwh = to_float(settings.get("electricity_price"), 0.6)
    else:
        price_per_kwh = to_float(elec.get("price"), 0.6)

    if elec_enabled:
        weekly_run_hours = hours * dpw
        weekly_standby_hours = max(0.0, 168.0 - weekly_run_hours)
        daily_kwh = (power_w * weekly_run_hours + standby_w * weekly_standby_hours) / 1000.0 / 7.0
    else:
        daily_kwh = 0.0
    daily_elec_cost = daily_kwh * price_per_kwh
    monthly_kwh = daily_kwh * MONTH_DAYS

    other_daily = max(0.0, to_float(item.get("other_daily_cost"), 0))
    daily_running = daily_elec_cost + other_daily
    daily_total = daily_dep + daily_running
    accrued_total = accrued_dep + daily_running * elapsed
    lifetime_total = price - residual + daily_running * expected

    mode = str(item.get("payback_mode") or settings.get("payback_mode") or "usage")
    if mode not in PAYBACK_MODES:
        mode = "usage"
    alt_daily = max(0.0, to_float(item.get("alt_daily_cost"), 0))
    net_daily_saving = alt_daily - daily_running
    savings_to_date = net_daily_saving * elapsed

    payback_date: Optional[date] = None
    payback_days_left = 0
    if mode == "saving":
        paid_back = clamp(savings_to_date, 0.0, price) if price > 0 else max(0.0, price)
        payback_ratio = (paid_back / price) if price > 0 else 1.0
        if net_daily_saving > 0 and price > 0:
            days_needed = max(1, int(math.ceil(price / net_daily_saving - 1e-9)))
            payback_date = purchase + timedelta(days=days_needed - 1)
        elif price <= 0:
            payback_date = purchase
    else:
        paid_back = accrued_dep
        payback_ratio = dep_ratio
        if price <= 0 or depreciable <= 0:
            payback_ratio = 1.0
            payback_date = purchase
        else:
            payback_date = end_date

    if payback_date is not None:
        payback_days_left = max(0, (payback_date - today).days + 1)
    payback_ratio = clamp(payback_ratio, 0.0, 1.0)

    if item.get("archived"):
        status = "archived"
    elif upcoming:
        status = "upcoming"
    elif payback_ratio >= 1.0 - 1e-9:
        status = "paid_off"
    elif overdue > 0:
        status = "overdue"
    else:
        status = "active"

    calc = {
        "today": today.isoformat(),
        "days_owned": elapsed,
        "days_expected": expected,
        "days_remaining": remaining,
        "days_overdue": overdue,
        "usage_ratio": ratio(usage_ratio),
        "end_date": end_date.isoformat(),
        "purchase_date": purchase.isoformat(),
        "upcoming": upcoming,
        "status": status,
        "depreciable": money(depreciable),
        "daily_depreciation": money(daily_dep),
        "accrued_depreciation": money(accrued_dep),
        "book_value": money(book_value),
        "depreciation_ratio": ratio(dep_ratio),
        "electricity_enabled": elec_enabled,
        "electricity_price": round(price_per_kwh, 4),
        "daily_kwh": round(daily_kwh, 4),
        "daily_electricity_cost": money(daily_elec_cost),
        "accrued_electricity_cost": money(daily_elec_cost * elapsed),
        "monthly_kwh": round(monthly_kwh, 2),
        "yearly_electricity_cost": money(daily_elec_cost * 365),
        "other_daily_cost": money(other_daily),
        "daily_running_cost": money(daily_running),
        "daily_total_cost": money(daily_total),
        "accrued_total_cost": money(accrued_total),
        "lifetime_total_cost": money(lifetime_total),
        "monthly_total_cost": money(daily_total * MONTH_DAYS),
        "payback_mode": mode,
        "paid_back_amount": money(paid_back),
        "payback_ratio": ratio(payback_ratio),
        "payback_date": iso(payback_date),
        "payback_days_left": payback_days_left,
        "net_daily_saving": money(net_daily_saving),
        "savings_to_date": money(savings_to_date),
        "alt_daily_cost": money(alt_daily),
    }
    result = dict(item)
    result["calc"] = calc
    return result


def summarize(items: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """汇总一组已计算物品（应已排除归档物品）。"""
    computed = [it for it in items if it.get("calc") and it["calc"].get("status") != "archived"]
    total_invested = sum(to_float(it.get("price")) for it in computed)
    total_residual = sum(to_float(it.get("residual")) for it in computed)
    total_book = sum(to_float(it["calc"]["book_value"]) for it in computed)
    daily_dep = sum(to_float(it["calc"]["daily_depreciation"]) for it in computed)
    daily_elec = sum(to_float(it["calc"]["daily_electricity_cost"]) for it in computed)
    daily_other = sum(to_float(it["calc"]["other_daily_cost"]) for it in computed)
    daily_total = sum(to_float(it["calc"]["daily_total_cost"]) for it in computed)
    accrued_total = sum(to_float(it["calc"]["accrued_total_cost"]) for it in computed)
    paid_back = sum(to_float(it["calc"]["paid_back_amount"]) for it in computed)
    daily_kwh = sum(to_float(it["calc"]["daily_kwh"]) for it in computed)

    categories: Dict[str, Dict[str, Any]] = {}
    for it in computed:
        key = str(it.get("category") or "other")
        bucket = categories.setdefault(
            key, {"key": key, "label": CATEGORIES.get(key, "其他"), "count": 0, "invested": 0.0, "daily_cost": 0.0}
        )
        bucket["count"] += 1
        bucket["invested"] += to_float(it.get("price"))
        bucket["daily_cost"] += to_float(it["calc"]["daily_total_cost"])

    category_list = []
    for bucket in categories.values():
        bucket["invested"] = money(bucket["invested"])
        bucket["daily_cost"] = money(bucket["daily_cost"])
        category_list.append(bucket)
    category_list.sort(key=lambda b: b["daily_cost"], reverse=True)

    top = sorted(computed, key=lambda it: to_float(it["calc"]["daily_total_cost"]), reverse=True)[:5]

    return {
        "count": len(computed),
        "active_count": sum(1 for it in computed if it["calc"]["status"] == "active"),
        "paid_off_count": sum(1 for it in computed if it["calc"]["status"] == "paid_off"),
        "total_invested": money(total_invested),
        "total_residual": money(total_residual),
        "total_book_value": money(total_book),
        "total_daily_cost": money(daily_total),
        "total_daily_depreciation": money(daily_dep),
        "total_daily_electricity": money(daily_elec),
        "total_daily_other": money(daily_other),
        "total_accrued_cost": money(accrued_total),
        "total_paid_back": money(paid_back),
        "total_daily_kwh": round(daily_kwh, 3),
        "monthly_total_cost": money(daily_total * MONTH_DAYS),
        "yearly_total_cost": money(daily_total * 365),
        "categories": category_list,
        "top_items": [
            {
                "id": it.get("id"),
                "name": it.get("name"),
                "daily_total_cost": money(to_float(it["calc"]["daily_total_cost"])),
                "payback_ratio": it["calc"]["payback_ratio"],
            }
            for it in top
        ],
    }


def timeline(item: Dict[str, Any], points: int = 60, today: Optional[date] = None) -> List[Dict[str, Any]]:
    """生成详情页曲线：累计花费、按已用天数摊的日均、计划日均。

    * ``accrued``：已经花掉的钱（折旧按天累计、封顶于可折旧额；运行成本按天累计）。
    * ``average``：把购入价摊到「已用天数」上的日均——这是最直观的
      「我用到现在，每天到底花多少」，会随天数增加而下降。
    * ``planned``：按预计寿命摊好的日均，是一条水平参考线。

    返回的点覆盖到预计寿命终点，``is_future`` 标记尚未发生的部分，
    前端据此把预测段画成虚线。
    """
    today = today or today_local()
    purchase = parse_date(item.get("purchase_date"))
    if purchase is None:
        return []
    computed = item.get("calc") or {}
    price = max(0.0, to_float(item.get("price")))
    expected = int(to_float(computed.get("days_expected")) or life_to_days(purchase, item.get("life_value"), item.get("life_unit")))
    elapsed = max(0, (today - purchase).days + 1) if today >= purchase else 0
    horizon = max(expected, elapsed)
    if horizon <= 0:
        return []
    daily_dep = to_float(computed.get("daily_depreciation"))
    if not computed:
        daily_dep = max(0.0, price - to_float(item.get("residual"))) / expected
    daily_running = to_float(computed.get("daily_running_cost"))
    planned = daily_dep + daily_running
    payback_day: Optional[int] = None
    if computed.get("payback_date"):
        payback_day = (parse_date(computed["payback_date"]) - purchase).days + 1  # type: ignore[operator]

    count = max(2, min(int(points), 240))
    step = max(1, int(math.ceil(horizon / (count - 1))))
    days = list(range(1, horizon + 1, step))
    if days[-1] != horizon:
        days.append(horizon)
    # 保证「今天」与「回本日」一定有数据点，否则图上标不出来。
    for extra in (elapsed, payback_day):
        if extra and 1 <= extra <= horizon:
            days.append(extra)
    days = sorted(set(days))

    series = []
    for day_index in days:
        accrued = daily_dep * min(day_index, expected) + daily_running * day_index
        average = (price + daily_running * day_index) / day_index
        series.append(
            {
                "day": day_index,
                "date": (purchase + timedelta(days=day_index - 1)).isoformat(),
                "accrued": money(accrued),
                "average": money(average),
                "planned": money(planned),
                "is_future": day_index > elapsed,
                "is_today": day_index == elapsed,
                "is_payback": payback_day is not None and day_index == payback_day,
            }
        )
    return series


# --------------------------------------------------------------------------
# 示例数据
# --------------------------------------------------------------------------
def demo_items(today: Optional[date] = None) -> List[Dict[str, Any]]:
    """一组贴近生活的示例，日期相对今天生成，任何时候导入都像「正在使用」。"""
    today = today or today_local()

    def days_ago(n: int) -> str:
        return (today - timedelta(days=n)).isoformat()

    raw = [
        {
            "name": "MacBook Air M3",
            "category": "digital",
            "purchase_date": days_ago(268),
            "price": 8999,
            "residual": 3200,
            "life_value": 5,
            "life_unit": "year",
            "payback_mode": "saving",
            "alt_daily_cost": 8,
            "other_daily_cost": 0.3,
            "note": "替代去网吧/公司加班机，每天算 8 元。",
        },
        {
            "name": "一级能效变频空调",
            "category": "appliance",
            "purchase_date": days_ago(402),
            "price": 3299,
            "residual": 800,
            "life_value": 10,
            "life_unit": "year",
            "other_daily_cost": 0.5,
            "electricity": {
                "enabled": True,
                "power_w": 780,
                "hours_per_day": 6,
                "days_per_week": 5,
                "standby_w": 1.5,
                "price": 0.56,
            },
            "note": "夏天开得多，按每周 5 天、每天 6 小时估。",
        },
        {
            "name": "全自动咖啡机",
            "category": "kitchen",
            "purchase_date": days_ago(196),
            "price": 2680,
            "residual": 500,
            "life_value": 5,
            "life_unit": "year",
            "payback_mode": "saving",
            "alt_daily_cost": 24,
            "other_daily_cost": 3.2,
            "electricity": {
                "enabled": True,
                "power_w": 1350,
                "hours_per_day": 0.4,
                "days_per_week": 6,
                "standby_w": 2,
                "price": 0.6,
            },
            "note": "替代每天一杯 24 元外卖咖啡，豆子和牛奶算 3.2 元/天。",
        },
        {
            "name": "人体工学椅",
            "category": "furniture",
            "purchase_date": days_ago(612),
            "price": 1899,
            "residual": 300,
            "life_value": 8,
            "life_unit": "year",
            "note": "每天坐 8 小时，按 8 年寿命摊。",
        },
        {
            "name": "电动牙刷",
            "category": "digital",
            "purchase_date": days_ago(455),
            "price": 399,
            "residual": 0,
            "life_value": 3,
            "life_unit": "year",
            "other_daily_cost": 0.15,
            "electricity": {
                "enabled": True,
                "power_w": 2,
                "hours_per_day": 0.1,
                "days_per_week": 7,
                "standby_w": 0.2,
            },
            "note": "刷头按每 3 个月一换摊进日均。",
        },
        {
            "name": "洗碗机",
            "category": "appliance",
            "purchase_date": days_ago(120),
            "price": 4599,
            "residual": 1200,
            "life_value": 8,
            "life_unit": "year",
            "payback_mode": "saving",
            "alt_daily_cost": 6,
            "other_daily_cost": 1.1,
            "electricity": {
                "enabled": True,
                "power_w": 1200,
                "hours_per_day": 0.6,
                "days_per_week": 6,
                "standby_w": 0.5,
            },
            "note": "少吵一次架也算回本。替代手洗的时间与洗洁精成本按 6 元/天。",
        },
        {
            "name": "空气炸锅",
            "category": "kitchen",
            "purchase_date": days_ago(760),
            "price": 329,
            "residual": 0,
            "life_value": 4,
            "life_unit": "year",
            "payback_mode": "saving",
            "alt_daily_cost": 5,
            "electricity": {
                "enabled": True,
                "power_w": 1500,
                "hours_per_day": 0.3,
                "days_per_week": 3,
                "standby_w": 0,
            },
            "note": "替代外卖炸物，每周三次。",
        },
        {
            "name": "通勤自行车",
            "category": "transport",
            "purchase_date": days_ago(980),
            "price": 1699,
            "residual": 250,
            "life_value": 6,
            "life_unit": "year",
            "payback_mode": "saving",
            "alt_daily_cost": 6,
            "other_daily_cost": 0.4,
            "note": "替代地铁短途，每天省 6 元，保养 0.4 元/天。",
        },
        {
            "name": "4K 显示器",
            "category": "digital",
            "purchase_date": days_ago(1340),
            "price": 2199,
            "residual": 600,
            "life_value": 6,
            "life_unit": "year",
            "electricity": {
                "enabled": True,
                "power_w": 28,
                "hours_per_day": 7,
                "days_per_week": 5,
                "standby_w": 0.3,
            },
            "note": "已经用满 3 年多，看看日均降到多少了。",
        },
    ]
    items = []
    for entry in raw:
        entry = dict(entry)
        entry["is_demo"] = True
        items.append(normalize_item(entry))
    return items
