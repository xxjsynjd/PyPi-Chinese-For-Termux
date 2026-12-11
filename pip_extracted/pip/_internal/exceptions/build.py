"构建环境相关的 pip 异常。"

from __future__ import annotations

import os
import sys
import traceback
from collections.abc import Iterable
from typing import TYPE_CHECKING

from pip._vendor.rich.markup import escape
from pip._vendor.rich.text import Text

from pip._internal.exceptions._base import (
    DiagnosticPipError,
    InstallationError,
    PipError,
)

if TYPE_CHECKING:
    from pip._internal.req.req_install import InstallRequirement


class BuildDependencyInstallError(DiagnosticPipError):
    "无法安装构建依赖时抛出。"

    reference = "failed-build-dependency-install"

    def __init__(
        self,
        req: InstallRequirement | None,
        build_reqs: Iterable[str],
        *,
        cause: Exception,
        log_lines: list[str] | None,
    ) -> None:
        if isinstance(cause, PipError):
            note = "这很可能不是 pip 的问题。"
        else:
            note = (
                "pip 意外崩溃。请在 pip 的问题跟踪系统中提交 issue：https://github.com/pypa/pip/issues/new"
            )

        if log_lines is None:
            # No logs are available, they must have been printed earlier.
            context = Text("更多细节见上方。")
        else:
            if isinstance(cause, PipError):
                log_lines.append(f"ERROR: {cause}")
            else:
                # Split rendered error into real lines without trailing newlines.
                log_lines.extend(
                    "".join(traceback.format_exception(cause)).splitlines()
                )

            context = Text.assemble(
                f"Installing {' '.join(build_reqs)}\n",
                (f"[{len(log_lines)} 行输出]\n", "red"),
                "\n".join(log_lines),
                ("\n[输出结束]", "red"),
            )

        message = Text("无法安装构建依赖", "green")
        if req:
            message += Text(f" for {req}")
        super().__init__(
            message=message, context=context, hint_stmt=None, note_stmt=note
        )


class VenvImportError(DiagnosticPipError):
    "无法导入 'venv' 时抛出。"

    reference = "venv-import-error"

    def __init__(self) -> None:
        if sys.platform != "linux":
            hint_stmt = None
        else:
            hint_stmt = (
                "如果这是操作系统提供的 Python，很可能是你的系统包维护者把 Python 标准库拆分到了多个系统包中。"
            )
        super().__init__(
            message="无法导入 Python 标准库中的 'venv' 模块",
            context=(
                "这是 Python 被破坏或被修改的症状，这样的 Python 无法与 pip 配合使用。"
            ),
            note_stmt="这是 Python 安装本身的问题，不是 pip 的问题。",
            hint_stmt=hint_stmt,
        )


class VenvCreationError(DiagnosticPipError):
    "无法创建虚拟环境时抛出。"

    reference = "venv-creation-error"

    def __init__(self, context: str) -> None:
        if os.name == "nt":
            hint = "这可能是由杀毒软件造成的。"
        else:
            hint = None
        super().__init__(
            message="无法创建虚拟环境",
            context=Text(context),
            hint_stmt=hint,
        )


class InstallationSubprocessError(DiagnosticPipError, InstallationError):
    "子进程调用失败。"

    reference = "subprocess-exited-with-error"

    def __init__(
        self,
        *,
        command_description: str,
        exit_code: int,
        output_lines: list[str] | None,
    ) -> None:
        if output_lines is None:
            output_prompt = Text("没有可用的输出。")
        else:
            output_prompt = (
                Text.from_markup(f"[red][{len(output_lines)} 行输出][/]\n")
                + Text("".join(output_lines))
                + Text.from_markup("[red]\\[输出结束][/]")
            )

        super().__init__(
            message=(
                f"[green]{escape(command_description)}[/] 未成功运行。\n退出码：{exit_code}"
            ),
            context=output_prompt,
            hint_stmt=None,
            note_stmt=(
                "该错误来自子进程，很可能不是 pip 的问题。"
            ),
        )

        self.command_description = command_description
        self.exit_code = exit_code

    def __str__(self) -> str:
        return f"{self.command_description} 退出，退出码 {self.exit_code}"


class BackendUnavailableError(InstallationSubprocessError):
    "无法加载构建后端。"

    reference = "backend-unavailable"

    def __init__(
        self, *, hook_name: str, backend_name: str, backend_error: str
    ) -> None:
        DiagnosticPipError.__init__(
            self,
            message=f"无法导入构建后端 {escape(backend_name)!r}.",
            context=backend_error,
            hint_stmt=None,
            note_stmt="这很可能不是 pip 的问题。",
        )
        self.command_description = f"调用构建后端钩子 {hook_name}"

    def __str__(self) -> str:
        return str(self.message)
