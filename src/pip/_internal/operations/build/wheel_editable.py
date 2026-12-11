from __future__ import annotations

import logging
import os

from pip._vendor.pyproject_hooks import BuildBackendHookCaller, HookMissing

from pip._internal.utils.subprocess import runner_with_spinner_message

logger = logging.getLogger(__name__)


def build_wheel_editable(
    name: str,
    backend: BuildBackendHookCaller,
    metadata_directory: str,
    wheel_directory: str,
) -> str | None:
    "使用 PEP 660 构建流程构建一个 InstallRequirement。\n\n    构建成功则返回 wheel 路径，否则返回 None。\n    "
    assert metadata_directory is not None
    try:
        logger.debug("目标目录：%s", wheel_directory)

        runner = runner_with_spinner_message(
            f"正在构建可编辑安装：{name} (pyproject.toml)"
        )
        with backend.subprocess_runner(runner):
            try:
                wheel_name = backend.build_editable(
                    wheel_directory=wheel_directory,
                    metadata_directory=metadata_directory,
                )
            except HookMissing as e:
                logger.error(
                    "无法构建 %s 的可编辑安装，因为构建后端没有 %s 钩子",
                    name,
                    e,
                )
                return None
    except Exception:
        logger.error("为 %s 构建可编辑安装失败", name)
        return None
    return os.path.join(wheel_directory, wheel_name)
