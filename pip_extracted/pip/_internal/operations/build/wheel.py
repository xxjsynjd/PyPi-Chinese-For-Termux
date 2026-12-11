from __future__ import annotations

import logging
import os

from pip._vendor.pyproject_hooks import BuildBackendHookCaller

from pip._internal.utils.subprocess import runner_with_spinner_message

logger = logging.getLogger(__name__)


def build_wheel_pep517(
    name: str,
    backend: BuildBackendHookCaller,
    metadata_directory: str,
    wheel_directory: str,
) -> str | None:
    "使用 PEP 517 构建流程构建一个 InstallRequirement。\n\n    构建成功则返回 wheel 路径，否则返回 None。\n    "
    assert metadata_directory is not None
    try:
        logger.debug("目标目录：%s", wheel_directory)

        runner = runner_with_spinner_message(
            f"正在构建 wheel：{name} (pyproject.toml)"
        )
        with backend.subprocess_runner(runner):
            wheel_name = backend.build_wheel(
                wheel_directory=wheel_directory,
                metadata_directory=metadata_directory,
            )
    except Exception:
        logger.error("为 %s 构建 wheel 失败", name)
        return None
    return os.path.join(wheel_directory, wheel_name)
