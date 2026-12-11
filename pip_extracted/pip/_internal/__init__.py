from __future__ import annotations

from pip._internal.utils import _log

# init_logging() must be called before any call to logging.getLogger()
# which happens at import of most modules.
_log.init_logging()


def main(args: list[str] | None = None) -> int:
    "此处保留给可能仍在引用它的旧版控制台脚本。\n\n    更多细节见 https://github.com/pypa/pip/issues/7498。"
    from pip._internal.utils.entrypoints import _wrapper

    return _wrapper(args)
