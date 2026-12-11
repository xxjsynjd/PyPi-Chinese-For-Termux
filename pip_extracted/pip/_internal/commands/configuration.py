from __future__ import annotations

import inspect
import logging
import os
import subprocess
from collections.abc import Callable
from optparse import Values

from pip._internal.cli.base_command import Command
from pip._internal.cli.status_codes import ERROR, SUCCESS
from pip._internal.configuration import (
    Configuration,
    Kind,
    get_configuration_files,
)
from pip._internal.exceptions import PipError
from pip._internal.utils.logging import indent_log
from pip._internal.utils.misc import get_prog, write_output

logger = logging.getLogger(__name__)


def _config_handler(
    name: str, handler: Callable[..., None]
) -> Callable[[Values, list[str]], None]:
    "把配置动作的位置参数适配为命令行参数。"
    signature = inspect.signature(handler)

    def invoke(options: Values, args: list[str]) -> None:
        try:
            signature.bind(options, *args)
        except TypeError:
            # Skip options; these action handlers are bound methods.
            arguments = list(signature.parameters)[1:]
            example = " ".join([name, *(f"[{argument}]" for argument in arguments)])
            raise PipError(
                f"参数数量不符合预期，期望 {len(arguments)}。（示例：\"{get_prog()} config {example}\")"
            ) from None

        # TypeErrors raised by the action itself are programming errors.
        handler(options, *args)

    return invoke


class ConfigurationCommand(Command):
    "\n    管理本地与全局配置。\n\n    子命令：\n\n    - list：列出当前生效的配置（或来自指定文件的配置）\n    - edit：用编辑器编辑配置文件\n    - get：获取 command.option 对应的值\n    - set：设置 command.option=value\n    - unset：取消 command.option 对应的值\n    - debug：列出配置文件及其下定义的配置值\n\n    配置键应为以点分隔的命令名与选项名，特殊前缀 “global” 对所有命令生效。\n    例如，“pip config set global.index-url https://example.org/” 会为所有命令\n    配置索引 url，而 “pip config set download.timeout 10” 只为 “pip download”\n    命令配置 10 秒超时。\n\n    若未传入 --user、--global 与 --site 中的任何一个，则当存在已激活的虚拟\n    环境且其配置文件存在时，使用该虚拟环境的配置文件；否则所有修改默认写入\n    用户配置文件。\n    "

    ignore_require_venv = True
    usage = "\n        %prog [<file-option>] list\n        %prog [<file-option>] [--editor <editor-path>] edit\n\n        %prog [<file-option>] get command.option\n        %prog [<file-option>] set command.option value\n        %prog [<file-option>] unset command.option\n        %prog [<file-option>] debug\n    "

    def add_options(self) -> None:
        self.cmd_opts.add_option(
            "--editor",
            dest="editor",
            action="store",
            default=None,
            help=(
                "编辑文件所用的编辑器。未提供时使用 VISUAL 或 EDITOR 环境变量。"
            ),
        )

        self.cmd_opts.add_option(
            "--global",
            dest="global_file",
            action="store_true",
            default=False,
            help="只使用系统级配置文件",
        )

        self.cmd_opts.add_option(
            "--user",
            dest="user_file",
            action="store_true",
            default=False,
            help="只使用用户配置文件",
        )

        self.cmd_opts.add_option(
            "--site",
            dest="site_file",
            action="store_true",
            default=False,
            help="只使用当前环境的配置文件",
        )

        self.parser.insert_option_group(0, self.cmd_opts)

    def handler_map(self) -> dict[str, Callable[[Values, list[str]], None]]:
        handlers: dict[str, Callable[..., None]] = {
            "list": self.list_values,
            "edit": self.open_in_editor,
            "get": self.get_name,
            "set": self.set_name_value,
            "unset": self.unset_name,
            "debug": self.list_config_values,
        }

        return {
            name: _config_handler(name, handler) for name, handler in handlers.items()
        }

    def run(self, options: Values, args: list[str]) -> int:
        handler_map = self.handler_map()

        # Determine action
        if not args or args[0] not in handler_map:
            logger.error(
                "需要指定一个要执行的动作（%s）。",
                ", ".join(sorted(handler_map)),
            )
            return ERROR

        action = args[0]

        # Determine which configuration files are to be loaded
        #    Depends on whether the command is modifying.
        try:
            load_only = self._determine_file(
                options, need_value=(action in ["get", "set", "unset", "edit"])
            )
        except PipError as e:
            logger.error(e.args[0])
            return ERROR

        # Load a new configuration
        self.configuration = Configuration(
            isolated=options.isolated_mode, load_only=load_only
        )
        self.configuration.load()

        # Error handling happens here, not in the action-handlers.
        try:
            handler_map[action](options, args[1:])
        except PipError as e:
            logger.error(e.args[0])
            return ERROR

        return SUCCESS

    def _determine_file(self, options: Values, need_value: bool) -> Kind | None:
        file_options = [
            key
            for key, value in (
                (Kind.USER, options.user_file),
                (Kind.GLOBAL, options.global_file),
                (Kind.SITE, options.site_file),
            )
            if value
        ]

        if not file_options:
            if not need_value:
                return None
            # Default to user, unless there's a site file.
            elif any(
                os.path.exists(site_config_file)
                for site_config_file in get_configuration_files()[Kind.SITE]
            ):
                return Kind.SITE
            else:
                return Kind.USER
        elif len(file_options) == 1:
            return file_options[0]

        raise PipError(
            "必须恰好指定一个要操作的文件（--user、--site、--global）。"
        )

    def list_values(self, options: Values) -> None:
        for key, value in sorted(self.configuration.items()):
            for key, value in sorted(value.items()):
                write_output("%s=%r", key, value)

    def get_name(self, options: Values, name: str) -> None:
        value = self.configuration.get_value(name)

        write_output("%s", value)

    def set_name_value(self, options: Values, name: str, value: str) -> None:
        self.configuration.set_value(name, value)

        self._save_configuration()

    def unset_name(self, options: Values, name: str) -> None:
        self.configuration.unset_value(name)

        self._save_configuration()

    def list_config_values(self, options: Values) -> None:
        "列出不同配置文件中的配置键值对"

        self.print_env_var_values()
        # Iterate over config files and print if they exist, and the
        # key-value pairs present in them if they do
        for variant, files in sorted(self.configuration.iter_config_files()):
            write_output("%s:", variant)
            for fname in files:
                with indent_log():
                    file_exists = os.path.exists(fname)
                    write_output("%s，是否存在：%r", fname, file_exists)
                    if file_exists:
                        self.print_config_file_values(variant, fname)

    def print_config_file_values(self, variant: Kind, fname: str) -> None:
        "从指定变体的文件中获取键值对"
        for name, value in self.configuration.get_values_in_config(variant).items():
            with indent_log():
                if name == fname:
                    for confname, confvalue in value.items():
                        write_output("%s: %s", confname, confvalue)

    def print_env_var_values(self) -> None:
        "获取以环境变量形式存在的键值对"
        write_output("%s:", "env_var")
        with indent_log():
            for key, value in sorted(self.configuration.get_environ_vars()):
                env_var = f"PIP_{key.upper()}"
                write_output("%s=%r", env_var, value)

    def open_in_editor(self, options: Values) -> None:
        editor = self._determine_editor(options)

        fname = self.configuration.get_file_to_edit()
        if fname is None:
            raise PipError("无法确定合适的文件。")
        elif '"' in fname:
            # This shouldn't happen, unless we see a username like that.
            # If that happens, we'd appreciate a pull request fixing this.
            raise PipError(
                f"无法为包含 \" 的文件名打开编辑器{fname}"
            )

        try:
            subprocess.check_call(f'{editor} "{fname}"', shell=True)
        except FileNotFoundError as e:
            if not e.filename:
                e.filename = editor
            raise
        except subprocess.CalledProcessError as e:
            raise PipError(f"编辑器子进程已退出，退出码为 {e.returncode}")

    def _save_configuration(self) -> None:
        # We successfully ran a modifying command. Need to save the
        # configuration.
        try:
            self.configuration.save()
        except Exception:
            logger.exception(
                "无法保存配置。请将其作为缺陷报告给我们。"
            )
            raise PipError("Internal Error.")

    def _determine_editor(self, options: Values) -> str:
        if options.editor is not None:
            return options.editor
        elif "VISUAL" in os.environ:
            return os.environ["VISUAL"]
        elif "EDITOR" in os.environ:
            return os.environ["EDITOR"]
        else:
            raise PipError("无法确定使用哪个编辑器。")
