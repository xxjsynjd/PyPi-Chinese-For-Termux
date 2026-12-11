from __future__ import annotations

import logging
import os
import re
import sys

logger = logging.getLogger(__name__)
_INCLUDE_SYSTEM_SITE_PACKAGES_REGEX = re.compile(
    r"include-system-site-packages\s*=\s*(?P<value>true|false)"
)


def running_under_virtualenv() -> bool:
    "检查 sys.base_prefix 与 sys.prefix 是否一致。\n\n    这会处理符合 PEP 405 的虚拟环境。\n    "
    return sys.prefix != getattr(sys, "base_prefix", sys.prefix)


def _get_pyvenv_cfg_lines() -> list[str] | None:
    "读取 {sys.prefix}/pyvenv.cfg 并按行列表返回其内容\n\n    若无法读取/访问该文件，则返回 None。"
    pyvenv_cfg_file = os.path.join(sys.prefix, "pyvenv.cfg")
    try:
        # Although PEP 405 does not specify, the built-in venv module always
        # writes with UTF-8. (pypa/pip#8717)
        with open(pyvenv_cfg_file, encoding="utf-8") as f:
            return f.read().splitlines()  # avoids trailing newlines
    except OSError:
        return None


def _no_global_under_venv() -> bool:
    """Check `{sys.prefix}/pyvenv.cfg` for system site-packages inclusion

    PEP 405 specifies that when system site-packages are not supposed to be
    visible from a virtual environment, `pyvenv.cfg` must contain the following
    line:

        include-system-site-packages = false

    Additionally, log a warning if accessing the file fails.
    """
    cfg_lines = _get_pyvenv_cfg_lines()
    if cfg_lines is None:
        # We're not in a "sane" venv, so assume there is no system
        # site-packages access (since that's PEP 405's default state).
        logger.warning(
            "尽管虚拟环境处于激活状态，仍无法访问 'pyvenv.cfg'。假定该环境中无法访问全局 site-packages。"
        )
        return True

    for line in cfg_lines:
        match = _INCLUDE_SYSTEM_SITE_PACKAGES_REGEX.match(line)
        if match is not None and match.group("value") == "false":
            return True
    return False


def virtualenv_no_global() -> bool:
    "返回布尔值：是否在未包含系统 site-packages 的 venv 中运行。"
    if running_under_virtualenv():
        return _no_global_under_venv()

    return False
