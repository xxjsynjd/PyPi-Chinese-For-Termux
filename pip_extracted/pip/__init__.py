from __future__ import annotations

__version__ = "26.3.1"

# External tools should import dependencies themselves. If technically unable,
# add names here, not to pip's internal list.
_EAGER_IMPORTS: set[str] = set()


def main(args: list[str] | None = None) -> int:
    "这是仅供 pip 自身控制台脚本使用的内部 API。\n\n    更多细节见 https://github.com/pypa/pip/issues/7498。"
    from pip._internal.utils.entrypoints import _wrapper

    return _wrapper(args)
