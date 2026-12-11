"\n包含 pip 全部命令的包\n"

from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from pip._internal.cli.base_command import Command


class CommandInfo(NamedTuple):
    module_path: str
    class_name: str
    summary: str


# This dictionary does a bunch of heavy lifting for help output:
# - Enables avoiding additional (costly) imports for presenting `--help`.
# - The ordering matters for help display.
#
# Even though the module path starts with the same "pip._internal.commands"
# prefix, the full path makes testing easier (specifically when modifying
# `commands_dict` in test setup / teardown).
commands_dict: dict[str, CommandInfo] = {
    "install": CommandInfo(
        "pip._internal.commands.install",
        "InstallCommand",
        "安装包。",
    ),
    "lock": CommandInfo(
        "pip._internal.commands.lock",
        "LockCommand",
        "生成锁文件。",
    ),
    "download": CommandInfo(
        "pip._internal.commands.download",
        "DownloadCommand",
        "下载包。",
    ),
    "uninstall": CommandInfo(
        "pip._internal.commands.uninstall",
        "UninstallCommand",
        "卸载包。",
    ),
    "freeze": CommandInfo(
        "pip._internal.commands.freeze",
        "FreezeCommand",
        "以依赖要求格式输出已安装的包。",
    ),
    "inspect": CommandInfo(
        "pip._internal.commands.inspect",
        "InspectCommand",
        "检查 Python 环境。",
    ),
    "list": CommandInfo(
        "pip._internal.commands.list",
        "ListCommand",
        "列出已安装的包。",
    ),
    "show": CommandInfo(
        "pip._internal.commands.show",
        "ShowCommand",
        "显示已安装包的信息。",
    ),
    "check": CommandInfo(
        "pip._internal.commands.check",
        "CheckCommand",
        "校验已安装包的依赖是否兼容。",
    ),
    "config": CommandInfo(
        "pip._internal.commands.configuration",
        "ConfigurationCommand",
        "管理本地与全局配置。",
    ),
    "search": CommandInfo(
        "pip._internal.commands.search",
        "SearchCommand",
        "在 PyPI 中搜索包。",
    ),
    "cache": CommandInfo(
        "pip._internal.commands.cache",
        "CacheCommand",
        "查看并管理 pip 的 wheel 缓存。",
    ),
    "index": CommandInfo(
        "pip._internal.commands.index",
        "IndexCommand",
        "查看包索引中可用的信息。",
    ),
    "wheel": CommandInfo(
        "pip._internal.commands.wheel",
        "WheelCommand",
        "根据依赖要求构建 wheel。",
    ),
    "hash": CommandInfo(
        "pip._internal.commands.hash",
        "HashCommand",
        "计算包归档文件的哈希值。",
    ),
    "completion": CommandInfo(
        "pip._internal.commands.completion",
        "CompletionCommand",
        "用于命令补全的辅助命令。",
    ),
    "debug": CommandInfo(
        "pip._internal.commands.debug",
        "DebugCommand",
        "显示有助于调试的信息。",
    ),
    "help": CommandInfo(
        "pip._internal.commands.help",
        "HelpCommand",
        "显示命令帮助。",
    ),
}


def create_command(name: str, **kwargs: Any) -> Command:
    "\n    以给定名称创建 Command 类的实例。\n    "
    module_path, class_name, summary = commands_dict[name]
    module = importlib.import_module(module_path)

    # Registry entries identify Command subclasses by module and class name.
    command_class: type[Command] = getattr(module, class_name)
    command = command_class(name=name, summary=summary, **kwargs)

    return command


def get_similar_commands(name: str) -> str | None:
    "命令名自动纠正。"
    from difflib import get_close_matches

    name = name.lower()

    close_commands = get_close_matches(name, commands_dict.keys())

    if close_commands:
        return close_commands[0]
    else:
        return None
