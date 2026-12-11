"配置管理相关设置\n\n一些术语：\n- name（名称）\n  与配置文件中的写法一致。\n- value（值）\n  与某个名称关联的值\n- key（键）\n  名称与其所在节的组合（section.name）\n- variant（变体）\n  用一个词描述该配置键值对来自何处\n"

from __future__ import annotations

import configparser
import os
import sys
from collections.abc import Iterable
from enum import Enum
from typing import Any

from pip._internal.exceptions import (
    ConfigurationError,
    ConfigurationFileCouldNotBeLoaded,
)
from pip._internal.utils import appdirs
from pip._internal.utils._log import getLogger
from pip._internal.utils.compat import WINDOWS, get_locale_encoding
from pip._internal.utils.misc import ensure_dir

RawConfigParser = configparser.RawConfigParser  # Shorthand

CONFIG_BASENAME = "pip.ini" if WINDOWS else "pip.conf"
ENV_NAMES_IGNORED = "version", "help"


# The kinds of configurations there are.
# TODO: Use StrEnum when Python 3.10 support is dropped.
class Kind(str, Enum):
    "配置来源，包括文件与环境变量。"

    USER = "user"  # User Specific
    GLOBAL = "global"  # System Wide
    SITE = "site"  # [Virtual] Environment Specific
    ENV = "env"  # from PIP_CONFIG_FILE
    ENV_VAR = "env-var"  # from Environment Variables

    __str__ = str.__str__
    __repr__ = str.__repr__


OVERRIDE_ORDER = Kind.GLOBAL, Kind.USER, Kind.SITE, Kind.ENV, Kind.ENV_VAR
VALID_LOAD_ONLY = Kind.USER, Kind.GLOBAL, Kind.SITE

logger = getLogger(__name__)


# NOTE: Maybe use the optionx attribute to normalize keynames.
def _normalize_name(name: str) -> str:
    "使名称无论来源（环境变量或文件）都保持一致"
    name = name.lower().replace("_", "-")
    name = name.removeprefix("--")  # only prefer long opts
    return name


def _disassemble_key(name: str) -> list[str]:
    if "." not in name:
        error_message = (
            f"键中不包含以点分隔的节名与键名。你也许想用 'global.{name}' 代替？"
        )
        raise ConfigurationError(error_message)
    return name.split(".", 1)


def get_configuration_files() -> dict[Kind, list[str]]:
    global_config_files = [
        os.path.join(path, CONFIG_BASENAME) for path in appdirs.site_config_dirs("pip")
    ]

    site_config_file = os.path.join(sys.prefix, CONFIG_BASENAME)
    legacy_config_file = os.path.join(
        os.path.expanduser("~"),
        "pip" if WINDOWS else ".pip",
        CONFIG_BASENAME,
    )
    new_config_file = os.path.join(appdirs.user_config_dir("pip"), CONFIG_BASENAME)
    return {
        Kind.GLOBAL: global_config_files,
        Kind.SITE: [site_config_file],
        Kind.USER: [legacy_config_file, new_config_file],
    }


class _RawConfigParser(configparser.RawConfigParser):
    "键名已规范化的 RawConfigParser。"

    def optionxform(self, optionstr: str) -> str:
        return _normalize_name(optionstr)


class Configuration:
    """Handles management of configuration.

    Provides an interface to accessing and managing configuration files.

    This class converts provides an API that takes "section.key-name" style
    keys and stores the value associated with it as "key-name" under the
    section "section".

    This allows for a clean interface wherein the both the section and the
    key-name are preserved in an easy to manage form in the configuration files
    and the data stored is also nice.
    """

    def __init__(self, isolated: bool, load_only: Kind | None = None) -> None:
        super().__init__()

        if load_only is not None and load_only not in VALID_LOAD_ONLY:
            raise ConfigurationError(
                "load_only 的取值无效 —— 应为 {} 之一".format(
                    ", ".join(map(repr, VALID_LOAD_ONLY))
                )
            )
        self.isolated = isolated
        self.load_only = load_only

        # Because we keep track of where we got the data from
        self._parsers: dict[Kind, list[tuple[str, RawConfigParser]]] = {
            variant: [] for variant in OVERRIDE_ORDER
        }
        self._config: dict[Kind, dict[str, dict[str, Any]]] = {
            variant: {} for variant in OVERRIDE_ORDER
        }
        self._modified_parsers: list[tuple[str, RawConfigParser]] = []
        self._use_env = False

    def load(self) -> None:
        "从配置文件与环境变量加载配置"
        self._load_config_files()
        if not self.isolated:
            self._load_environment_vars()

    def get_file_to_edit(self) -> str | None:
        "返回配置中优先级最高的文件"
        assert self.load_only is not None, "需要指定要编辑的文件"

        try:
            return self._get_parser_to_modify()[0]
        except ConfigurationError:
            return None

    def items(self) -> Iterable[tuple[str, Any]]:
        "返回类似 dict.items() 的键值对，表示已加载的配置\n        "
        return self._dictionary.items()

    def get_value(self, key: str) -> Any:
        "从配置中获取一个值。"
        orig_key = key
        key = _normalize_name(key)
        try:
            clean_config: dict[str, Any] = {}
            for file_values in self._dictionary.values():
                clean_config.update(file_values)
            return clean_config[key]
        except KeyError:
            # disassembling triggers a more useful error message than simply
            # "No such key" in the case that the key isn't in the form command.option
            _disassemble_key(key)
            raise ConfigurationError(f"没有该键 —— {orig_key}")

    def set_value(self, key: str, value: Any) -> None:
        "修改配置中的一个值。"
        key = _normalize_name(key)
        self._ensure_have_load_only()

        assert self.load_only
        fname, parser = self._get_parser_to_modify()

        if parser is not None:
            section, name = _disassemble_key(key)

            # Modify the parser and the configuration
            if not parser.has_section(section):
                parser.add_section(section)
            parser.set(section, name, value)

        self._config[self.load_only].setdefault(fname, {})
        self._config[self.load_only][fname][key] = value
        self._mark_as_modified(fname, parser)

    def unset_value(self, key: str) -> None:
        "取消配置中的一个值。"
        orig_key = key
        key = _normalize_name(key)
        self._ensure_have_load_only()

        assert self.load_only
        fname, parser = self._get_parser_to_modify(key)
        load_config = Kind.ENV if self._use_env else self.load_only
        file_config = self._config[load_config].get(fname, {})
        if key not in file_config:
            raise ConfigurationError(f"没有该键 —— {orig_key}")

        if parser is not None:
            section, name = _disassemble_key(key)
            if not (
                parser.has_section(section) and parser.remove_option(section, name)
            ):
                # The option was not removed.
                raise ConfigurationError(
                    "致命的内部错误 [id=1]。请将其作为缺陷报告给我们。"
                )

            # The section may be empty after the option was removed.
            if not parser.items(section):
                parser.remove_section(section)
            self._mark_as_modified(fname, parser)
        try:
            del self._config[load_config][fname][key]
        except KeyError:
            del self._config[load_config][key]

    def save(self) -> None:
        "保存当前内存中的状态。"
        self._ensure_have_load_only()

        for fname, parser in self._modified_parsers:
            logger.info("正在写入 %s", fname)

            # Ensure directory exists.
            ensure_dir(os.path.dirname(fname))

            # Ensure directory's permission(need to be writeable)
            try:
                with open(fname, "w") as f:
                    parser.write(f)
            except OSError as error:
                raise ConfigurationError(
                    f"写入配置文件时发生错误 {fname}: {error}"
                )

    #
    # Private routines
    #

    def _ensure_have_load_only(self) -> None:
        if self.load_only is None:
            raise ConfigurationError("需要指定要修改的具体文件。")
        logger.debug("将只针对 %s 变体进行操作", self.load_only)

    @property
    def _dictionary(self) -> dict[str, dict[str, Any]]:
        "表示已加载配置的字典。"
        # NOTE: Dictionaries are not populated if not loaded. So, conditionals
        #       are not needed here.
        retval = {}

        for variant in OVERRIDE_ORDER:
            retval.update(self._config[variant])

        return retval

    def _load_config_files(self) -> None:
        "从配置文件加载配置"
        config_files = dict(self.iter_config_files())
        if config_files[Kind.ENV][0:1] == [os.devnull]:
            logger.debug(
                "由于环境的 PIP_CONFIG_FILE 为 os.devnull，跳过加载配置文件"
            )
            return

        env_config_file = os.environ.get("PIP_CONFIG_FILE")
        for variant, files in config_files.items():
            for fname in files:
                # If there's specific variant set in `load_only`, load only
                # that variant, not the others.
                if self.load_only is not None and variant != self.load_only:
                    is_env_redirect = (
                        variant == Kind.ENV
                        and fname == env_config_file
                        and self.load_only == Kind.USER
                    )
                    if not is_env_redirect:
                        logger.debug("跳过文件 '%s'（变体：%s）", fname, variant)
                        continue

                parser = self._load_file(variant, fname)

                # Keeping track of the parsers used
                self._parsers[variant].append((fname, parser))

    def _load_file(self, variant: Kind, fname: str) -> RawConfigParser:
        logger.verbose("对于变体 '%s'，将尝试加载 '%s'", variant, fname)
        parser = self._construct_parser(fname)

        self._config[variant].setdefault(fname, {})
        for section in parser.sections():
            items = parser.items(section)
            self._config[variant][fname].update(self._normalized_keys(section, items))

        return parser

    def _construct_parser(self, fname: str) -> RawConfigParser:
        parser = _RawConfigParser()
        # If there is no such file, don't bother reading it but create the
        # parser anyway, to hold the data.
        # Doing this is useful when modifying and saving files, where we don't
        # need to construct a parser.
        if os.path.exists(fname):
            encoding = "utf-8" if sys.flags.utf8_mode else get_locale_encoding()
            try:
                parser.read(fname, encoding=encoding)
            except UnicodeDecodeError:
                # See https://github.com/pypa/pip/issues/4963
                raise ConfigurationFileCouldNotBeLoaded(
                    reason=f"包含无效的 {encoding} characters",
                    fname=fname,
                )
            except configparser.Error as error:
                # See https://github.com/pypa/pip/issues/4893
                raise ConfigurationFileCouldNotBeLoaded(error=error)
        return parser

    def _load_environment_vars(self) -> None:
        "从环境变量加载配置"
        self._config[Kind.ENV_VAR].setdefault(":env:", {})
        self._config[Kind.ENV_VAR][":env:"].update(
            self._normalized_keys(":env:", self.get_environ_vars())
        )

    def _normalized_keys(
        self, section: str, items: Iterable[tuple[str, Any]]
    ) -> dict[str, Any]:
        "规范化各项，以构造键名已规范化的字典。\n\n        此例程是名称变成键、并无论来自配置文件还是环境变量都保持一致的\n        地方。\n        "
        normalized = {}
        for name, val in items:
            key = section + "." + _normalize_name(name)
            normalized[key] = val
        return normalized

    def get_environ_vars(self) -> Iterable[tuple[str, str]]:
        "返回一个生成器，包含所有以 PIP_ 为前缀的环境变量"
        for key, val in os.environ.items():
            if key.startswith("PIP_"):
                name = key[4:].lower()
                if name not in ENV_NAMES_IGNORED:
                    yield name, val

    # XXX: This is patched in the tests.
    def iter_config_files(self) -> Iterable[tuple[Kind, list[str]]]:
        """Yields variant and configuration files associated with it.

        This should be treated like items of a dictionary. The order
        here doesn't affect what gets overridden. That is controlled
        by OVERRIDE_ORDER. However this does control the order they are
        displayed to the user. It's probably most ergonomic to display
        things in the same order as OVERRIDE_ORDER
        """
        # SMELL: Move the conditions out of this function

        env_config_file = os.environ.get("PIP_CONFIG_FILE", None)
        config_files = get_configuration_files()

        yield Kind.GLOBAL, config_files[Kind.GLOBAL]

        # per-user config is not loaded when env_config_file exists
        should_load_user_config = not self.isolated and not (
            env_config_file and os.path.exists(env_config_file)
        )
        if should_load_user_config:
            # The legacy config file is overridden by the new config file
            yield Kind.USER, config_files[Kind.USER]

        # virtualenv config
        yield Kind.SITE, config_files[Kind.SITE]

        if env_config_file is not None:
            yield Kind.ENV, [env_config_file]
        else:
            yield Kind.ENV, []

    def get_values_in_config(self, variant: Kind) -> dict[str, Any]:
        "获取配置文件中存在的值"
        return self._config[variant]

    def _get_parser_to_modify(
        self, key: str | None = None
    ) -> tuple[str, RawConfigParser]:
        # Determine which parser to modify
        assert self.load_only
        parsers = self._parsers[self.load_only]
        if not parsers:
            env_config_file = os.environ.get("PIP_CONFIG_FILE")
            if env_config_file == os.devnull:
                raise ConfigurationError(
                    f"当 PIP_CONFIG_VALUE 被设为以下值时无法写入：{env_config_file}"
                )
            if env_config_file and self.load_only in (Kind.USER, Kind.GLOBAL):
                parser = self._construct_parser(env_config_file)
                self._parsers[self.load_only].append((env_config_file, parser))
                self._use_env = True
                logger.warning(
                    "由于设置了 PIP_CONFIG_FILE，更改将应用到 '%s'，而不是 '%s'。要恢复常规行为，请取消设置 PIP_CONFIG_FILE。",
                    env_config_file,
                    self.load_only,
                )
                return env_config_file, parser

            raise ConfigurationError(
                "致命的内部错误 [id=2]。请将其作为缺陷报告给我们。"
            )

        if key is None:
            return parsers[-1]

        section, name = _disassemble_key(key)
        for fname, parser in reversed(parsers):
            if parser.has_section(section) and parser.has_option(section, name):
                return fname, parser

        # Use the highest priority parser.
        return parsers[-1]

    # XXX: This is patched in the tests.
    def _mark_as_modified(self, fname: str, parser: RawConfigParser) -> None:
        file_parser_tuple = (fname, parser)
        if file_parser_tuple not in self._modified_parsers:
            self._modified_parsers.append(file_parser_tuple)

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self._dictionary!r})"
