"在不同 Python 版本与平台发行版之间存在差异的内容。"

import importlib.resources
import locale
import logging
import os
import sys
from typing import IO

__all__ = ["get_locale_encoding", "get_path_uid", "tomllib", "WINDOWS"]


logger = logging.getLogger(__name__)


def has_tls() -> bool:
    try:
        import _ssl  # noqa: F401  # ignore unused

        return True
    except ImportError:
        pass

    from pip._vendor.urllib3.util import IS_PYOPENSSL

    return IS_PYOPENSSL


def get_locale_encoding() -> str:
    "返回区域设置编码。\n\n    在可用时（Python 3.11+）使用 ``locale.getencoding()``，以避免\n    UTF-8 模式下 ``locale.getpreferredencoding(False)`` 抛出的\n    ``EncodingWarning``。\n    "
    # TODO: Remove the 3.10 fallback once pip drops Python 3.10 support.
    if sys.version_info >= (3, 11):
        return locale.getencoding()
    return locale.getpreferredencoding(False)


def get_path_uid(path: str) -> int:
    "\n    返回 path 的 uid。\n\n    不跟随符号链接：\n        https://github.com/pypa/pip/pull/935#discussion_r5307003\n\n    由于 AIX 与 Jython 上的差异，这个函数被放在 compat 中，\n    这些差异最终应会消失。\n\n    :raises OSError: 当 path 是符号链接或无法读取时。\n    "
    if hasattr(os, "O_NOFOLLOW"):
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        file_uid = os.fstat(fd).st_uid
        os.close(fd)
    else:  # AIX and Jython
        # WARNING: time of check vulnerability, but best we can do w/o NOFOLLOW
        if not os.path.islink(path):
            # older versions of Jython don't have `os.fstat`
            file_uid = os.stat(path).st_uid
        else:
            # raise OSError for parity with os.O_NOFOLLOW above
            raise OSError(f"{path} 是符号链接；对符号链接不返回 uid")
    return file_uid


# The importlib.resources.open_text function was deprecated in 3.11 with suggested
# replacement we use below.
if sys.version_info < (3, 11):
    open_text_resource = importlib.resources.open_text
else:

    def open_text_resource(
        package: str, resource: str, encoding: str = "utf-8", errors: str = "strict"
    ) -> IO[str]:
        return (importlib.resources.files(package) / resource).open(
            "r", encoding=encoding, errors=errors
        )


if sys.version_info >= (3, 11):
    import tomllib
else:
    from pip._vendor import tomli as tomllib


# windows detection, covers cpython and ironpython
WINDOWS = sys.platform.startswith("win") or (sys.platform == "cli" and os.name == "nt")
