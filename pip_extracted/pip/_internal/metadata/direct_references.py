"检查 PyPI 分发所声明的直接 URL 依赖。"

from __future__ import annotations

import urllib.parse

from pip._vendor.packaging.requirements import InvalidRequirement, Requirement

from pip._internal.exceptions import InstallationError
from pip._internal.metadata.base import BaseDistribution
from pip._internal.models.index import PyPI, TestPyPI
from pip._internal.models.link import Link
from pip._internal.utils.packaging import get_requirement


def check_pypi_direct_references(
    distribution: BaseDistribution,
    source_link: Link,
) -> None:
    "拒绝 PyPI 分发所声明的直接 URL 依赖。"
    # ``hostname`` removes credentials and ports and normalizes case.
    hostname = urllib.parse.urlsplit(source_link.url).hostname
    if hostname not in {
        PyPI.file_storage_domain,
        TestPyPI.file_storage_domain,
    }:
        return

    dependency = _first_direct_reference(distribution)
    if dependency is None:
        return

    raise InstallationError(
        f"来自 PyPI 的分发不得声明直接 URL 依赖。\n{distribution.raw_name} 依赖于 {dependency} "
    )


def _first_direct_reference(
    distribution: BaseDistribution,
) -> Requirement | None:
    "返回原始元数据中声明的第一个直接 URL 依赖。"
    for raw_dependency in distribution.iter_raw_dependencies():
        try:
            # A folded metadata header may retain a leading newline.
            dependency = get_requirement(raw_dependency.strip())
        except InvalidRequirement:
            continue
        if dependency.url is not None:
            return dependency
    return None
