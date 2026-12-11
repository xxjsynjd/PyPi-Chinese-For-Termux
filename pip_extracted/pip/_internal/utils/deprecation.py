"\n实现便于对弃用发出警告的工具的模块。\n"

from __future__ import annotations

import logging
import os
import warnings
from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, TextIO

from pip._vendor.packaging.version import parse
from pip._vendor.pyproject_hooks import BuildBackendWarning
from pip._vendor.rich.text import Text

from pip import __version__ as current_version  # NOTE: tests patch this name.

DEPRECATION_MSG_PREFIX = "DEPRECATION: "


class PipDeprecationWarning(Warning):
    include_source: bool = False


_original_showwarning: Any = None
_build_backend_warning_level = ContextVar(
    "build_backend_warning_level", default=logging.DEBUG
)


@contextmanager
def build_backend_warnings(level: int) -> Generator[None, None, None]:
    "设置本次构建后端调用所发出警告的日志级别。"
    token = _build_backend_warning_level.set(level)
    try:
        yield
    finally:
        _build_backend_warning_level.reset(token)


# Warnings <-> Logging Integration
def _showwarning(
    message: Warning | str,
    category: type[Warning],
    filename: str,
    lineno: int,
    file: TextIO | None = None,
    line: str | None = None,
) -> None:
    if file is not None:
        if _original_showwarning is not None:
            _original_showwarning(message, category, filename, lineno, file, line)
    elif issubclass(category, PipDeprecationWarning):
        # We use a specially named logger which will handle all of the
        # deprecation messages for pip.
        logger = logging.getLogger("pip._internal.deprecations")
        if isinstance(message, PipDeprecationWarning) and message.include_source:
            logger.warning("%s (%s:%s)", message, filename, lineno)
        else:
            logger.warning(message)
    elif issubclass(category, BuildBackendWarning):
        logger = logging.getLogger("pip._internal.build_backend")
        formatted = warnings.formatwarning(message, category, filename, lineno, line)
        logger.log(
            _build_backend_warning_level.get(),
            "%s",
            Text(formatted.rstrip()),
            extra={"rich": True},
        )
    else:
        _original_showwarning(message, category, filename, lineno, file, line)


def install_warning_logger() -> None:
    # Enable our Deprecation Warnings
    # If we're running pip test suite, promote the PipDeprecationWarning into errors.
    if os.environ.get("_PIP_TEST_ENV", None):
        warnings.simplefilter("error", PipDeprecationWarning)
    else:
        warnings.simplefilter("default", PipDeprecationWarning, append=True)

    global _original_showwarning

    if _original_showwarning is None:
        _original_showwarning = warnings.showwarning
        warnings.showwarning = _showwarning


def deprecated(
    *,
    reason: str,
    replacement: str | None,
    gone_in: str | None,
    feature_flag: str | None = None,
    issue: int | None = None,
    stacklevel: int = 2,
    include_source: bool = False,
) -> None:
    """Helper to deprecate existing functionality.

    reason:
        Textual reason shown to the user about why this functionality has
        been deprecated. Should be a complete sentence.
    replacement:
        Textual suggestion shown to the user about what alternative
        functionality they can use.
    gone_in:
        The version of pip does this functionality should get removed in.
        Raises an error if pip's current version is greater than or equal to
        this.
    feature_flag:
        Command-line flag of the form --use-feature={feature_flag} for testing
        upcoming functionality.
    issue:
        Issue number on the tracker that would serve as a useful place for
        users to find related discussion and provide feedback.
    stacklevel:
        How many frames up the call stack to attribute the warning to.
        Defaults to 2 (the caller of deprecated()).
    include_source:
        If True, include the source filename and line number in the warning
        output. Useful when the warning originates from external code.
    """

    # Determine whether or not the feature is already gone in this version.
    is_gone = gone_in is not None and parse(current_version) >= parse(gone_in)

    message_parts = [
        (reason, f"{DEPRECATION_MSG_PREFIX}{{}}"),
        (
            gone_in,
            (
                "pip {} 将强制执行此行为变更。"
                if not is_gone
                else "自 pip {} 起，已不再支持该用法。"
            ),
        ),
        (
            replacement,
            "可替代的方案是 {}。",
        ),
        (
            feature_flag,
            (
                "你可以使用 --use-feature={} 标志来试用即将生效的行为。"
                if not is_gone
                else None
            ),
        ),
        (
            issue,
            "相关讨论见 https://github.com/pypa/pip/issues/{}",
        ),
    ]

    message = " ".join(
        format_str.format(value)
        for value, format_str in message_parts
        if format_str is not None and value is not None
    )

    # Raise as an error if this behaviour is deprecated.
    if is_gone:
        raise PipDeprecationWarning(message)

    warning = PipDeprecationWarning(message)
    warning.include_source = include_source
    warnings.warn(warning, stacklevel=stacklevel)
