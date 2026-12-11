from __future__ import annotations

from typing import TYPE_CHECKING

from pip._vendor.packaging.utils import canonicalize_name

from pip._internal.distributions.base import AbstractDistribution
from pip._internal.metadata import (
    BaseDistribution,
    FilesystemWheel,
    get_wheel_distribution,
)

if TYPE_CHECKING:
    from pip._internal.build_env import BuildEnvironmentInstaller, BuildIsolationMode


class WheelDistribution(AbstractDistribution):
    "表示一个 wheel 分发包。\n\n    无需任何准备，因为 wheel 可以直接解包。\n    "

    @property
    def build_tracker_id(self) -> str | None:
        return None

    def get_metadata_distribution(self) -> BaseDistribution:
        "从 wheel 文件把元数据读入内存，并返回使用这些元数据的\n        Distribution 对象，不再依赖该 wheel 文件或依赖要求。\n        "
        assert self.req.local_file_path, "作为下载过程中准备步骤的一部分设置"
        assert self.req.name, "wheel 永远不会是未命名的"
        wheel = FilesystemWheel(self.req.local_file_path)
        return get_wheel_distribution(wheel, canonicalize_name(self.req.name))

    def prepare_distribution_metadata(
        self,
        build_env_installer: BuildEnvironmentInstaller,
        build_isolation: BuildIsolationMode,
        check_build_deps: bool,
        allow_editables: bool,
    ) -> None:
        pass
