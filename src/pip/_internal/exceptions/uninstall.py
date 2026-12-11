"卸载相关的 pip 异常。"

from __future__ import annotations

from typing import TYPE_CHECKING

from pip._vendor.rich.text import Text

from pip._internal.exceptions._base import DiagnosticPipError

if TYPE_CHECKING:
    from pip._internal.metadata import BaseDistribution


class UninstallMissingRecord(DiagnosticPipError):
    reference = "uninstall-no-record-file"

    def __init__(self, *, distribution: BaseDistribution) -> None:
        installer = distribution.installer
        if not installer or installer == "pip":
            dep = f"{distribution.raw_name}=={distribution.version}"
            hint = Text.assemble(
                "你也许可以通过以下方式恢复：",
                (f"pip install --ignore-installed --no-deps {dep}", "green"),
            )
        else:
            hint = Text(
                f"该包是由 {installer} 安装的。你应检查它是否能卸载该包。"
            )

        super().__init__(
            message=Text(f"无法卸载 {distribution}"),
            context=(
                f"该包的内容未知：未找到以下包对应的 RECORD 文件：{distribution.raw_name}."
            ),
            hint_stmt=hint,
        )


class LegacyDistutilsInstall(DiagnosticPipError):
    reference = "uninstall-distutils-installed-package"

    def __init__(self, *, distribution: BaseDistribution) -> None:
        super().__init__(
            message=Text(f"无法卸载 {distribution}"),
            context=(
                "它是用 distutils 安装的项目，因此我们无法准确判断哪些文件属于它，这会导致只能部分卸载。"
            ),
            hint_stmt=None,
        )
