from collections.abc import Iterable, Iterator
from typing import Any

from pip._vendor.packaging.dependency_groups import DependencyGroupResolver
from pip._vendor.packaging.errors import ExceptionGroup

from pip._internal.exceptions import InstallationError
from pip._internal.utils.compat import tomllib


def parse_dependency_groups(groups: list[tuple[str, str]]) -> list[str]:
    "\n    按 CLI 提供的 `[path:]group` 语法解析依赖组数据。\n\n    出现任何问题都会抛出 InstallationError。\n    "
    resolvers = _build_resolvers(path for (path, _) in groups)
    return list(_resolve_all_groups(resolvers, groups))


def _resolve_all_groups(
    resolvers: dict[str, DependencyGroupResolver], groups: list[tuple[str, str]]
) -> Iterator[str]:
    "\n    执行全部解析工作，并把 `DependencyGroupResolver` 抛出的任何错误\n    转换为 InstallationError。\n    "
    for path, groupname in groups:
        resolver = resolvers[path]
        try:
            yield from (str(req) for req in resolver.resolve(groupname))
        except ExceptionGroup as eg:
            # Convert ExceptionGroup to a single InstallationError with all messages
            messages = [str(e) for e in eg.exceptions]
            raise InstallationError(
                f"解析 [dependency-groups] 失败：'{groupname}' from '{path}': {'; '.join(messages)}"
            ) from eg


def _build_resolvers(paths: Iterable[str]) -> dict[str, Any]:
    resolvers = {}
    for path in paths:
        if path in resolvers:
            continue

        pyproject = _load_pyproject(path)
        if "dependency-groups" not in pyproject:
            raise InstallationError(
                f"[dependency-groups] 表缺失：'{path}'。无法解析 '--group' 选项。"
            )
        raw_dependency_groups = pyproject["dependency-groups"]
        if not isinstance(raw_dependency_groups, dict):
            raise InstallationError(
                f"[dependency-groups] 表格式有误：{path}。无法解析 '--group' 选项。"
            )

        try:
            resolvers[path] = DependencyGroupResolver(raw_dependency_groups)
        except ExceptionGroup as eg:
            # Handle ExceptionGroup from resolver initialization
            messages = [str(e) for e in eg.exceptions]
            raise InstallationError(
                f"[dependency-groups] 数据无效：{path}: {'; '.join(messages)}"
            ) from eg

    return resolvers


def _load_pyproject(path: str) -> dict[str, Any]:
    "\n    此辅助函数把 pyproject.toml 按 TOML 加载。\n\n    操作失败时抛出 InstallationError。\n    "
    try:
        with open(path, "rb") as fp:
            return tomllib.load(fp)
    except FileNotFoundError:
        raise InstallationError(f"{path} 未找到。无法解析 '--group' 选项。")
    except tomllib.TOMLDecodeError as e:
        raise InstallationError(f"解析以下文件时出错：{path}: {e}") from e
    except OSError as e:
        raise InstallationError(f"读取以下文件时出错：{path}: {e}") from e
