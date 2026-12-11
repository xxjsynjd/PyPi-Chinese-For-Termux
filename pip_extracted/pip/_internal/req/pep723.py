import re
from typing import Any

from pip._internal.utils.compat import tomllib

REGEX = "(?m)^# /// (?P<type>[a-zA-Z0-9-]+)$\\s(?P<content>(^#(| .*)$\\s)+)^# ///$"


class PEP723Exception(ValueError):
    "用于表示从脚本解析 PEP 723 元数据时出现问题"

    def __init__(self, msg: str) -> None:
        self.msg = msg


def pep723_metadata(scriptfile: str) -> dict[str, Any]:
    with open(scriptfile, encoding="utf8") as f:
        script = f.read()

    name = "script"
    matches = list(
        filter(lambda m: m.group("type") == name, re.finditer(REGEX, script))
    )

    if len(matches) > 1:
        raise PEP723Exception(f"Multiple {name!r} 块，位于 {scriptfile!r}")
    elif len(matches) == 1:
        content = "".join(
            line[2:] if line.startswith("# ") else line[1:]
            for line in matches[0].group("content").splitlines(keepends=True)
        )
        try:
            metadata = tomllib.loads(content)
        except Exception as exc:
            raise PEP723Exception(f"解析以下位置的 TOML 失败：{scriptfile!r}") from exc
    else:
        raise PEP723Exception(
            f"文件中不包含 {name!r} metadata: {scriptfile!r}"
        )

    return metadata
