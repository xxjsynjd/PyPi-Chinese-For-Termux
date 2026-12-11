"供 pip 检查日期或时间时使用。"

import datetime
import sys


def today_is_later_than(year: int, month: int, day: int) -> bool:
    today = datetime.date.today()
    given = datetime.date(year, month, day)

    return today > given


def parse_iso_datetime(isodate: str) -> datetime.datetime:
    "把 ISO 格式字符串转换为 datetime。\n\n    处理 2020-01-22T14:24:01Z（结尾带 Z）这种格式，\n    旧版本的 fromisoformat 不支持它。\n    "
    # Python 3.11+ supports Z suffix natively in fromisoformat
    if sys.version_info >= (3, 11):
        return datetime.datetime.fromisoformat(isodate)
    else:
        return datetime.datetime.fromisoformat(
            isodate.replace("Z", "+00:00")
            if isodate.endswith("Z") and ("T" in isodate or " " in isodate.strip())
            else isodate
        )
