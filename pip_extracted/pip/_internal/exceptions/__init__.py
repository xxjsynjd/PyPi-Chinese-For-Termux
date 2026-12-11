"""Package of exceptions used in the pip codebase.

This package used to be a single module, so many exceptions were
grandfathered into this module. In the future, more groups of exceptions
should be moved to their own submodules as needed.

This package MUST NOT try to import from anything within `pip._internal` to
operate. This is expected to be importable from any/all files within the
subpackage and, thus, should not depend on them.
"""

# NOTE: the pip._internal import restriction may change later if there is an
# exception group that does really need internal code to function (e.g.
# possibly network). In that case, said group should NOT be re-exported here.

from __future__ import annotations

import configparser
import contextlib
import locale
import logging
import pathlib
import sys
from collections.abc import Iterator
from typing import TYPE_CHECKING

from pip._vendor.packaging.requirements import InvalidRequirement
from pip._vendor.packaging.version import InvalidVersion
from pip._vendor.rich.markup import escape
from pip._vendor.rich.text import Text

from pip._internal.exceptions._base import (
    BlockedImportError,
    DiagnosticPipError,
    InstallationError,
    PipError,
)
from pip._internal.exceptions.build import (
    BackendUnavailableError,
    BuildDependencyInstallError,
    InstallationSubprocessError,
    VenvCreationError,
    VenvImportError,
)
from pip._internal.exceptions.hashes import (
    DirectoryUrlHashUnsupported,
    HashError,
    HashErrors,
    HashMismatch,
    HashMissing,
    HashUnpinned,
    VcsHashUnsupported,
)
from pip._internal.exceptions.network import (
    ConnectionFailedError,
    ConnectionTimeoutError,
    IncompleteDownloadError,
    NetworkConnectionError,
    ProxyConnectionError,
    SSLMissingError,
    SSLVerificationError,
)
from pip._internal.exceptions.pyproject import (
    InvalidPyProjectBuildRequires,
    MissingPyProjectBuildRequires,
)
from pip._internal.exceptions.uninstall import (
    LegacyDistutilsInstall,
    UninstallMissingRecord,
)
from pip._internal.exceptions.wheel import (
    InvalidWheel,
    InvalidWheelFilename,
    UnsupportedWheel,
)

if TYPE_CHECKING:
    from pip._internal.metadata import BaseDistribution
    from pip._internal.models.link import Link
    from pip._internal.req.req_install import InstallRequirement


__all__ = [
    # base
    "BlockedImportError",
    "DiagnosticPipError",
    "InstallationError",
    "PipError",
    # build
    "BackendUnavailableError",
    "BuildDependencyInstallError",
    "InstallationSubprocessError",
    "VenvCreationError",
    "VenvImportError",
    # hashes
    "DirectoryUrlHashUnsupported",
    "HashError",
    "HashErrors",
    "HashMismatch",
    "HashMissing",
    "HashUnpinned",
    "VcsHashUnsupported",
    # network
    "ConnectionFailedError",
    "ConnectionTimeoutError",
    "IncompleteDownloadError",
    "NetworkConnectionError",
    "ProxyConnectionError",
    "SSLMissingError",
    "SSLVerificationError",
    # pyproject
    "InvalidPyProjectBuildRequires",
    "MissingPyProjectBuildRequires",
    # uninstall
    "LegacyDistutilsInstall",
    "UninstallMissingRecord",
    # wheel
    "InvalidWheel",
    "InvalidWheelFilename",
    "UnsupportedWheel",
]

logger = logging.getLogger(__name__)


class ConfigurationError(PipError):
    "配置相关的通用异常"


class FailedToPrepareCandidate(InstallationError):
    "在准备候选（即抓取并生成元数据）失败时抛出。\n\n    这有意不作为一种诊断性错误，因为出现此错误时，输出会显示在\n    该错误之上。这里应改为向用户呈现信息。\n    "

    def __init__(
        self, *, package_name: str, requirement_chain: str, failed_step: str
    ) -> None:
        super().__init__(f"构建失败：'{package_name}' when {failed_step.lower()}")
        self.package_name = package_name
        self.requirement_chain = requirement_chain
        self.failed_step = failed_step


class NoneMetadataError(PipError):
    """Raised when accessing a Distribution's "METADATA" or "PKG-INFO".

    This signifies an inconsistency, when the Distribution claims to have
    the metadata file (if not, raise ``FileNotFoundError`` instead), but is
    not actually able to produce its content. This may be due to permission
    errors.
    """

    def __init__(
        self,
        dist: BaseDistribution,
        metadata_name: str,
    ) -> None:
        "\n        :param dist: 一个 Distribution 对象。\n        :param metadata_name: 被访问的元数据名称\n            （可以是 \"METADATA\" 或 \"PKG-INFO\"）。\n        "
        self.dist = dist
        self.metadata_name = metadata_name

    def __str__(self) -> str:
        # Use `dist` in the error message because its stringification
        # includes more information, like the version and location.
        return f"None {self.metadata_name} 元数据对应的分发包：{self.dist}"


class UserInstallationInvalid(InstallationError):
    "在未提供用户 site 的环境中请求了 --user 安装。"

    def __str__(self) -> str:
        return "未指定用户基础目录"


class InvalidSchemeCombination(InstallationError):
    def __str__(self) -> str:
        before = ", ".join(str(a) for a in self.args[:-1])
        return f"无法设置 {before} and {self.args[-1]} together"


class DistributionNotFound(InstallationError):
    "在找不到满足某个依赖要求的分发包时抛出"


class RequirementsFileParseError(InstallationError):
    "解析依赖要求文件某一行出现一般性错误时抛出。"


class BestVersionAlreadyInstalled(PipError):
    "当某个包的最新版本已经安装时抛出。"


class BadCommand(PipError):
    "当找不到 virtualenv 或某个命令时抛出"


class CommandError(PipError):
    "命令行参数有误时抛出"


class PreviousBuildDirError(PipError):
    "存在此前冲突的构建目录时抛出"


class MetadataInconsistent(InstallationError):
    "已构建的元数据包含不一致的信息。\n\n    当元数据中的取值（例如名称与版本）与此前从 sdist 文件名、\n    用户提供的 ``#egg=`` 值或安装依赖要求名称中获得的信息不一致时抛出。\n    "

    def __init__(
        self, ireq: InstallRequirement, field: str, f_val: str, m_val: str
    ) -> None:
        self.ireq = ireq
        self.field = field
        self.f_val = f_val
        self.m_val = m_val

    def __str__(self) -> str:
        return (
            f"Requested {self.ireq} 的以下信息不一致：{self.field}：期望为 {self.f_val!r}，但元数据中为 {self.m_val!r}"
        )


class SidecarMetadataInconsistent(MetadataInconsistent):
    """The wheel's METADATA disagrees with its PEP 658 ``.metadata`` file.

    Raised after the wheel has been downloaded and hash-verified, when a
    resolver-affecting field in the wheel's embedded ``METADATA`` does not
    match the value taken from the remote ``.metadata`` sidecar that drove
    resolution. ``f_val`` is the sidecar value, ``m_val`` is the wheel value.
    """

    def __str__(self) -> str:
        return (
            f"Requested {self.ireq} 的以下信息不一致：{self.field} 在其 PEP 658 .metadata 文件与 wheel 的 METADATA 之间不一致：伴随文件中为 {self.f_val!r}，wheel 中为 {self.m_val!r}"
        )


class MetadataInvalid(InstallationError):
    "元数据无效。"

    def __init__(self, ireq: InstallRequirement, error: str) -> None:
        self.ireq = ireq
        self.error = error

    def __str__(self) -> str:
        return f"Requested {self.ireq} 的元数据无效：{self.error}"


class MetadataGenerationFailed(DiagnosticPipError, InstallationError):
    reference = "metadata-generation-failed"

    def __init__(
        self,
        *,
        package_details: str,
    ) -> None:
        super().__init__(
            message="生成包元数据时遇到错误。",
            context=escape(package_details),
            hint_stmt="详情见上方。",
            note_stmt="这是上述包本身的问题，而不是 pip 的问题。",
        )

    def __str__(self) -> str:
        return "元数据生成失败"


class UnsupportedPythonVersion(InstallationError):
    "根据包的 Requires-Python 元数据，当前 Python 版本不受支持。"


class ConfigurationFileCouldNotBeLoaded(ConfigurationError):
    "加载配置文件时出现错误"

    def __init__(
        self,
        reason: str = "无法加载",
        fname: str | None = None,
        error: configparser.Error | None = None,
    ) -> None:
        super().__init__(error)
        self.reason = reason
        self.fname = fname
        self.error = error

    def __str__(self) -> str:
        if self.fname is not None:
            message_part = f" in {self.fname}."
        else:
            assert self.error is not None
            message_part = f".\n{self.error}\n"
        return f"配置文件 {self.reason}{message_part}"


_DEFAULT_EXTERNALLY_MANAGED_ERROR = f"以下路径下的 Python 环境{sys.prefix} 由外部管理，用户不得自行修改。请改用该 Python 安装的提供方\n提供的专用工具来操作此环境。\n"


class ExternallyManagedEnvironment(DiagnosticPipError):
    """The current environment is externally managed.

    This is raised when the current environment is externally managed, as
    defined by `PEP 668`_. The ``EXTERNALLY-MANAGED`` configuration is checked
    and displayed when the error is bubbled up to the user.

    :param error: The error message read from ``EXTERNALLY-MANAGED``.
    """

    reference = "externally-managed-environment"

    def __init__(self, error: str | None) -> None:
        if error is None:
            context = Text(_DEFAULT_EXTERNALLY_MANAGED_ERROR)
        else:
            context = Text(error)
        super().__init__(
            message="该环境由外部管理",
            context=context,
            note_stmt=(
                "如果你认为这是一个错误，请联系你的 Python 安装提供方或操作系统发行方。你也可以承担破坏 Python 安装或操作系统的风险，通过传入 --break-system-packages 覆盖此限制。"
            ),
            hint_stmt=Text("详细规范见 PEP 668。"),
        )

    @staticmethod
    def _iter_externally_managed_error_keys() -> Iterator[str]:
        # LC_MESSAGES is in POSIX, but not the C standard. The most common
        # platform that does not implement this category is Windows, where
        # using other categories for console message localization is equally
        # unreliable, so we fall back to the locale-less vendor message. This
        # can always be re-evaluated when a vendor proposes a new alternative.
        try:
            category = locale.LC_MESSAGES
        except AttributeError:
            lang: str | None = None
        else:
            lang, _ = locale.getlocale(category)
        if lang is not None:
            yield f"Error-{lang}"
            for sep in ("-", "_"):
                before, found, _ = lang.partition(sep)
                if not found:
                    continue
                yield f"Error-{before}"
        yield "Error"

    @classmethod
    def from_config(
        cls,
        config: pathlib.Path | str,
    ) -> ExternallyManagedEnvironment:
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read(config, encoding="utf-8")
            section = parser["externally-managed"]
            for key in cls._iter_externally_managed_error_keys():
                with contextlib.suppress(KeyError):
                    return cls(section[key])
        except KeyError:
            pass
        except (OSError, UnicodeDecodeError, configparser.ParsingError):
            from pip._internal.utils._log import VERBOSE

            exc_info = logger.isEnabledFor(VERBOSE)
            logger.warning("读取 %s 失败", config, exc_info=exc_info)
        return cls(None)


class InvalidInstalledPackage(DiagnosticPipError):
    reference = "invalid-installed-package"

    def __init__(
        self,
        *,
        dist: BaseDistribution,
        invalid_exc: InvalidRequirement | InvalidVersion,
    ) -> None:
        installed_location = dist.installed_location

        if isinstance(invalid_exc, InvalidRequirement):
            invalid_type = "requirement"
        else:
            invalid_type = "version"

        super().__init__(
            message=Text(
                f"无法处理已安装的包 {dist} "
                + (f"in {installed_location!r} " if installed_location else "")
                + f"，因为其 {invalid_type}:\n{invalid_exc.args[0]}"
            ),
            context=(
                f"从 pip 24.1 起，带有无效 {invalid_type} 的包无法被处理。"
            ),
            hint_stmt="要继续操作，必须先卸载该包。",
        )


class ResolutionTooDeepError(DiagnosticPipError):
    "依赖解析器超过最大递归深度时抛出。"

    reference = "resolution-too-deep"

    def __init__(self) -> None:
        super().__init__(
            message="依赖解析超过最大深度",
            context=(
                "依赖图对 pip 而言过于复杂，无法高效求解，因此 pip 无法解析当前依赖。"
            ),
            hint_stmt=(
                "可以尝试加入下界来约束依赖，例如用 'package>=2.0.0' 代替只写 'package'。"
            ),
            link="https://pip.pypa.io/en/stable/topics/dependency-resolution/#handling-resolution-too-deep-errors",
        )


class InstallWheelBuildError(DiagnosticPipError):
    reference = "failed-wheel-build-for-install"

    def __init__(self, failed: list[InstallRequirement]) -> None:
        super().__init__(
            message=(
                "为某些基于 pyproject.toml 的项目构建可安装的 wheel 失败"
            ),
            context=", ".join(r.name for r in failed),  # type: ignore
            hint_stmt=None,
        )


class InvalidEggFragment(DiagnosticPipError):
    reference = "invalid-egg-fragment"

    def __init__(self, link: Link, fragment: str) -> None:
        hint = ""
        if ">" in fragment or "=" in fragment or "<" in fragment:
            hint = (
                "对 URL 引用，版本说明符会被静默忽略。请移除它们。"
            )
        if "[" in fragment and "]" in fragment:
            hint += "可以尝试使用直接 URL 依赖要求语法：'name[extra] @ URL'"

        if not hint:
            hint = "egg 片段只能是有效的项目名。"

        super().__init__(
            message=f"The '{escape(fragment)}' 的 egg 片段无效",
            context=f"from '{escape(str(link))}'",
            hint_stmt=escape(hint),
        )
