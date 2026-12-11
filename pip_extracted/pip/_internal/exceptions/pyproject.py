"pyproject.toml 相关的 pip 异常。"

from pip._vendor.rich.markup import escape
from pip._vendor.rich.text import Text

from pip._internal.exceptions._base import DiagnosticPipError


class MissingPyProjectBuildRequires(DiagnosticPipError):
    "当 pyproject.toml 中有 `build-system` 但缺少 `build-system.requires` 时抛出。"

    reference = "missing-pyproject-build-system-requires"

    def __init__(self, *, package: str) -> None:
        super().__init__(
            message=f"无法处理 {escape(package)}",
            context=Text(
                "该包的 pyproject.toml 文件无效。\n[build-system] 表缺少必需的 `requires` 键。"
            ),
            note_stmt="这是上述包本身的问题，而不是 pip 的问题。",
            hint_stmt=Text("详细规范见 PEP 518。"),
        )


class InvalidPyProjectBuildRequires(DiagnosticPipError):
    "当 pyproject.toml 中的 `build-system.requires` 无效时抛出。"

    reference = "invalid-pyproject-build-system-requires"

    def __init__(self, *, package: str, reason: str) -> None:
        super().__init__(
            message=f"无法处理 {escape(package)}",
            context=Text(
                f"该包的 pyproject.toml 中 `build-system.requires` 键无效。\n{reason}"
            ),
            note_stmt="这是上述包本身的问题，而不是 pip 的问题。",
            hint_stmt=Text("详细规范见 PEP 518。"),
        )
