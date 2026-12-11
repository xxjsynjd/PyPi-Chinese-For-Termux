"包含 RequirementCommand 基类。\n\n本类之所以单独放在一个模块中，是为了让那些并不总是需要 PackageFinder 能力的命令\n不必无谓地导入 PackageFinder 机制及其全部内置依赖等。\n"

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from itertools import chain
from optparse import Values
from pathlib import Path
from typing import Any, TypeVar

from pip._internal.build_env import (
    BuildEnvironmentInstaller,
    BuildIsolationMode,
    InprocessBuildEnvironmentInstaller,
    SubprocessBuildEnvironmentInstaller,
)
from pip._internal.cache import WheelCache
from pip._internal.cli import cmdoptions
from pip._internal.cli.cmdoptions import make_target_python
from pip._internal.cli.index_command import IndexGroupCommand
from pip._internal.cli.index_command import SessionCommandMixin as SessionCommandMixin
from pip._internal.exceptions import (
    CommandError,
    PreviousBuildDirError,
    UnsupportedPythonVersion,
)
from pip._internal.index.collector import LinkCollector
from pip._internal.index.package_finder import PackageFinder
from pip._internal.models.selection_prefs import SelectionPreferences
from pip._internal.models.target_python import TargetPython
from pip._internal.network.session import PipSession
from pip._internal.operations.build.build_tracker import BuildTracker
from pip._internal.operations.prepare import RequirementPreparer
from pip._internal.req.constructors import (
    install_req_from_editable,
    install_req_from_line,
    install_req_from_parsed_requirement,
    install_req_from_pylock_package,
    install_req_from_req_string,
)
from pip._internal.req.pep723 import PEP723Exception, pep723_metadata
from pip._internal.req.req_dependency_group import parse_dependency_groups
from pip._internal.req.req_file import get_file_content, parse_requirements
from pip._internal.req.req_install import InstallRequirement
from pip._internal.resolution.base import BaseResolver
from pip._internal.utils.packaging import check_requires_python
from pip._internal.utils.pylock import (
    is_valid_pylock_filename,
    select_from_pylock_path_or_url,
)
from pip._internal.utils.temp_dir import (
    TempDirectory,
    TempDirectoryKind,
    TempDirectoryTypeRegistry,
)
from pip._internal.utils.urls import strip_extras

logger = logging.getLogger(__name__)


@dataclass
class _PylockRequest:
    "在评估某个锁文件的包标记之前，先累积该锁文件的选择器。"

    filename: str
    extras: set[str] = field(default_factory=set)
    dependency_groups: set[str] = field(default_factory=set)
    include_default_groups: bool = False


def _pylock_source_key(filename: str) -> tuple[str, str, str]:
    "标识一个来源，以及其相对产物的基准位置。"
    if filename.lower().startswith(("http:", "https:", "file:")):
        return "url", filename, ""
    # Preserve case and parent components because either can change which file opens.
    source = str(Path(filename).absolute())
    artifact_base = str(Path(os.path.dirname(filename)).absolute())
    return "path", source, artifact_base


def _collect_requirement_sources(
    requirements: list[str], groups: list[tuple[str, str]]
) -> tuple[list[str | _PylockRequest], list[tuple[str, str]]]:
    "为每个锁文件合并选择器，同时保留各自独立的项目输入。"
    pylocks: dict[tuple[str, str, str], _PylockRequest] = {}
    requirement_files: list[str | _PylockRequest] = []
    project_groups: list[tuple[str, str]] = []

    sources = chain(((filename, None) for filename in requirements), groups)
    for source, group in sources:
        filename, extras = strip_extras(source)
        if not is_valid_pylock_filename(filename):
            if group is None:
                requirement_files.append(source)
            else:
                project_groups.append((source, group))
            continue

        key = _pylock_source_key(filename)
        if key not in pylocks:
            pylocks[key] = _PylockRequest(filename)
            requirement_files.append(pylocks[key])
        request = pylocks[key]
        request.extras.update(extras)
        if group is None:
            request.include_default_groups = True
        else:
            request.dependency_groups.add(group)

    return requirement_files, project_groups


def should_ignore_regular_constraints() -> bool:
    """
    Whether this process should ignore the regular constraints it inherits.

    The parent pip sets ``_PIP_IN_BUILD_IGNORE_CONSTRAINTS`` whenever it starts
    an isolated build in a subprocess, so that regular constraints the build
    inherits (such as via ``PIP_CONSTRAINT`` or config files) do not affect it.
    Only build constraints apply there.
    """

    return os.environ.get("_PIP_IN_BUILD_IGNORE_CONSTRAINTS") == "1"


KEEPABLE_TEMPDIR_TYPES = [
    TempDirectoryKind.BUILD_ENV,
    TempDirectoryKind.EPHEM_WHEEL_CACHE,
    TempDirectoryKind.REQ_BUILD,
]


_CommandT = TypeVar("_CommandT", bound="RequirementCommand")


def with_cleanup(
    func: Callable[[_CommandT, Values, list[str]], int],
) -> Callable[[_CommandT, Values, list[str]], int]:
    "用于管理临时目录相关通用逻辑的装饰器。\n    "

    def configure_tempdir_registry(registry: TempDirectoryTypeRegistry) -> None:
        for t in KEEPABLE_TEMPDIR_TYPES:
            registry.set_delete(t, False)

    def wrapper(self: _CommandT, options: Values, args: list[str]) -> int:
        assert self.tempdir_registry is not None
        if options.no_clean:
            configure_tempdir_registry(self.tempdir_registry)

        try:
            return func(self, options, args)
        except PreviousBuildDirError:
            # This kind of conflict can occur when the user passes an explicit
            # build directory with a pre-existing folder. In that case we do
            # not want to accidentally remove it.
            configure_tempdir_registry(self.tempdir_registry)
            raise

    return wrapper


def parse_constraint_files(
    constraint_files: list[str],
    finder: PackageFinder,
    options: Values,
    session: PipSession,
) -> list[InstallRequirement]:
    requirements = []
    for filename in constraint_files:
        for parsed_req in parse_requirements(
            filename,
            constraint=True,
            finder=finder,
            options=options,
            session=session,
        ):
            req_to_add = install_req_from_parsed_requirement(
                parsed_req,
                isolated=options.isolated_mode,
                user_supplied=False,
            )
            requirements.append(req_to_add)

    return requirements


class RequirementCommand(IndexGroupCommand):
    def __init__(self, *args: Any, **kw: Any) -> None:
        super().__init__(*args, **kw)

        self.cmd_opts.add_option(cmdoptions.dependency_groups())
        self.cmd_opts.add_option(cmdoptions.no_clean())

    def check_build_constraints(self, options: Values) -> None:
        "使用命令的网络会话检查构建约束。"
        if not options.build_constraints:
            return

        if not options.build_isolation:
            raise CommandError(
                "--build-constraint 不能与 --no-build-isolation 一起使用。"
            )

        session = self.get_default_session(options)
        for constraint_file in options.build_constraints:
            get_file_content(constraint_file, session)

    @staticmethod
    def determine_resolver_variant(options: Values) -> str:
        "根据给定选项决定应使用哪个解析器。"
        if "legacy-resolver" in options.deprecated_features_enabled:
            return "legacy"

        return "resolvelib"

    @classmethod
    def make_requirement_preparer(
        cls,
        temp_build_dir: TempDirectory,
        options: Values,
        build_tracker: BuildTracker,
        session: PipSession,
        finder: PackageFinder,
        *,
        allow_editables: bool,
        use_user_site: bool,
        download_dir: str | None = None,
        verbosity: int = 0,
    ) -> RequirementPreparer:
        "\n        为给定参数创建一个 RequirementPreparer 实例。\n        "
        temp_build_dir_path = temp_build_dir.path
        assert temp_build_dir_path is not None
        legacy_resolver = False

        resolver_variant = cls.determine_resolver_variant(options)
        if resolver_variant == "resolvelib":
            lazy_wheel = "fast-deps" in options.features_enabled
            if lazy_wheel:
                logger.warning(
                    "pip 正在使用基于 HTTP 范围请求的惰性 wheel 下载来获取依赖信息。该实验性功能通过 --use-feature=fast-deps 启用，尚未达到可用于生产的状态。"
                )
        else:
            legacy_resolver = True
            lazy_wheel = False
            if "fast-deps" in options.features_enabled:
                logger.warning(
                    "fast-deps 与旧版解析器一起使用时无效。"
                )

        # Handle build constraints
        build_constraints = getattr(options, "build_constraints", [])

        env_installer: BuildEnvironmentInstaller
        if "inprocess-build-deps" in options.features_enabled:
            build_constraint_reqs = parse_constraint_files(
                build_constraints, finder, options, session
            )
            env_installer = InprocessBuildEnvironmentInstaller(
                finder=finder,
                build_tracker=build_tracker,
                build_constraints=build_constraint_reqs,
                verbosity=verbosity,
                wheel_cache=WheelCache(options.cache_dir),
            )
        else:
            env_installer = SubprocessBuildEnvironmentInstaller(
                finder,
                build_constraints=build_constraints,
            )

        if not options.build_isolation:
            build_isolation: BuildIsolationMode = "off"
        elif "venv-isolation" in options.features_enabled:
            build_isolation = "venv"
            if "inprocess-build-deps" in options.features_enabled:
                logger.warning(
                    "同时使用 --use-feature 'inprocess-build-deps' 与 'venv-isolation' 目前只是部分支持。若遇到异常行为，请只使用其中一个特性。"
                )
        else:
            build_isolation = "virtual"

        return RequirementPreparer(
            build_dir=temp_build_dir_path,
            src_dir=options.src_dir,
            download_dir=download_dir,
            build_isolation=build_isolation,
            build_isolation_installer=env_installer,
            check_build_deps=options.check_build_deps,
            build_tracker=build_tracker,
            session=session,
            progress_bar=options.progress_bar,
            finder=finder,
            require_hashes=options.require_hashes,
            use_user_site=use_user_site,
            lazy_wheel=lazy_wheel,
            verbosity=verbosity,
            legacy_resolver=legacy_resolver,
            allow_editables=allow_editables,
        )

    @classmethod
    def make_resolver(
        cls,
        preparer: RequirementPreparer,
        finder: PackageFinder,
        options: Values,
        wheel_cache: WheelCache | None = None,
        use_user_site: bool = False,
        ignore_installed: bool = True,
        ignore_requires_python: bool = False,
        force_reinstall: bool = False,
        upgrade_strategy: str = "to-satisfy-only",
        py_version_info: tuple[int, ...] | None = None,
    ) -> BaseResolver:
        "\n        为给定参数创建一个 Resolver 实例。\n        "
        make_install_req = partial(
            install_req_from_req_string,
            isolated=options.isolated_mode,
        )
        resolver_variant = cls.determine_resolver_variant(options)
        # The long import name and duplicated invocation is needed to convince
        # Mypy into correctly typechecking. Otherwise it would complain the
        # "Resolver" class being redefined.
        if resolver_variant == "resolvelib":
            import pip._internal.resolution.resolvelib.resolver

            return pip._internal.resolution.resolvelib.resolver.Resolver(
                preparer=preparer,
                finder=finder,
                wheel_cache=wheel_cache,
                make_install_req=make_install_req,
                use_user_site=use_user_site,
                ignore_dependencies=options.ignore_dependencies,
                only_dependencies=options.only_dependencies,
                ignore_installed=ignore_installed,
                ignore_requires_python=ignore_requires_python,
                force_reinstall=force_reinstall,
                upgrade_strategy=upgrade_strategy,
                py_version_info=py_version_info,
            )
        import pip._internal.resolution.legacy.resolver

        return pip._internal.resolution.legacy.resolver.Resolver(
            preparer=preparer,
            finder=finder,
            wheel_cache=wheel_cache,
            make_install_req=make_install_req,
            use_user_site=use_user_site,
            ignore_dependencies=options.ignore_dependencies,
            only_dependencies=options.only_dependencies,
            ignore_installed=ignore_installed,
            ignore_requires_python=ignore_requires_python,
            force_reinstall=force_reinstall,
            upgrade_strategy=upgrade_strategy,
            py_version_info=py_version_info,
        )

    def get_requirements(
        self,
        args: list[str],
        options: Values,
        finder: PackageFinder,
        session: PipSession,
    ) -> list[InstallRequirement]:
        "\n        把命令行参数解析为对应的依赖要求。\n        "
        requirements: list[InstallRequirement] = []
        requirement_sources, project_groups = _collect_requirement_sources(
            options.requirements, options.dependency_groups
        )

        if should_ignore_regular_constraints():
            # Inside an isolated build subprocess: apply the build constraints
            # (forwarded via --build-constraint) instead of the inherited ones.
            constraint_files = getattr(options, "build_constraints", [])
        else:
            constraint_files = options.constraints

        constraints = parse_constraint_files(constraint_files, finder, options, session)
        requirements.extend(constraints)

        for req in args:
            if not req.strip():
                continue
            req_to_add = install_req_from_line(
                req,
                comes_from=None,
                isolated=options.isolated_mode,
                user_supplied=True,
                config_settings=getattr(options, "config_settings", None),
            )
            requirements.append(req_to_add)

        if project_groups:
            for req in parse_dependency_groups(project_groups):
                req_to_add = install_req_from_req_string(
                    req,
                    isolated=options.isolated_mode,
                    user_supplied=True,
                )
                requirements.append(req_to_add)

        for req in options.editables:
            req_to_add = install_req_from_editable(
                req,
                user_supplied=True,
                isolated=options.isolated_mode,
                config_settings=getattr(options, "config_settings", None),
            )
            requirements.append(req_to_add)

        # NOTE: options.require_hashes may be set if --require-hashes is True
        for source in requirement_sources:
            if isinstance(source, _PylockRequest):
                logger.warning(
                    "把 pylock.toml 作为依赖要求来源属于实验性功能。它可能在未来的版本中被移除或修改，且不事先通知。"
                )
                for package, package_dist in select_from_pylock_path_or_url(
                    source.filename,
                    session=session,
                    format_control=options.format_control,
                    extras=source.extras,
                    dependency_groups=source.dependency_groups,
                    include_default_groups=source.include_default_groups,
                ):
                    req_to_add, locked_link = install_req_from_pylock_package(
                        package,
                        package_dist,
                        source.filename,
                        user_supplied=True,
                    )
                    requirements.append(req_to_add)
                    if locked_link:
                        finder.add_locked_link(package.name, locked_link)
                continue
            for parsed_req in parse_requirements(
                source, finder=finder, options=options, session=session
            ):
                req_to_add = install_req_from_parsed_requirement(
                    parsed_req,
                    isolated=options.isolated_mode,
                    user_supplied=True,
                    config_settings=(
                        parsed_req.options.get("config_settings")
                        if parsed_req.options
                        else None
                    ),
                )
                requirements.append(req_to_add)

        if options.requirements_from_scripts:
            if len(options.requirements_from_scripts) > 1:
                raise CommandError("--requirements-from-script 只能给出一次")

            script = options.requirements_from_scripts[0]
            try:
                script_metadata = pep723_metadata(script)
            except PEP723Exception as exc:
                raise CommandError(exc.msg)

            script_requires_python = script_metadata.get("requires-python", "")

            if script_requires_python and not options.ignore_requires_python:
                target_python = make_target_python(options)

                if not check_requires_python(
                    requires_python=script_requires_python,
                    version_info=target_python.py_version_info,
                ):
                    raise UnsupportedPythonVersion(
                        f"Script {script!r} 需要另一个 Python 版本：{target_python.py_version} not in {script_requires_python!r}"
                    )

            for req in script_metadata.get("dependencies", []):
                req_to_add = install_req_from_req_string(
                    req,
                    isolated=options.isolated_mode,
                    user_supplied=True,
                )
                requirements.append(req_to_add)

        if options.require_hashes and options.no_require_hashes:
            raise CommandError(
                "--require-hashes 与 --no-require-hashes 互斥"
            )

        # If any requirement has hash options, enable hash checking for all
        # requirements, unless this mechanism has been explicitly disabled
        # with --no-require-hashes.
        if not options.no_require_hashes and any(
            req.has_hash_options for req in requirements
        ):
            options.require_hashes = True

        if not (
            args
            or options.editables
            or options.requirements
            or options.dependency_groups
            or options.requirements_from_scripts
        ):
            opts = {"name": self.name}
            if options.find_links:
                raise CommandError(
                    "至少要给 {name} 提供一个依赖要求（你是不是想输入 \"pip {name} {links}\"？）".format(
                        **dict(opts, links=" ".join(options.find_links))
                    )
                )
            else:
                raise CommandError(
                    "至少要给 {name} 提供一个依赖要求（见 \"pip help {name}\"）".format(**opts)
                )

        return requirements

    @staticmethod
    def trace_basic_info(finder: PackageFinder) -> None:
        "\n        为传入的对象记录基本信息。\n        "
        # Display where finder is looking for packages
        search_scope = finder.search_scope
        locations = search_scope.get_formatted_locations()
        if locations:
            logger.info(locations)

    def _build_package_finder(
        self,
        options: Values,
        session: PipSession,
        target_python: TargetPython | None = None,
        ignore_requires_python: bool = False,
    ) -> PackageFinder:
        "\n        创建适合该依赖命令的包查找器。\n\n        :param ignore_requires_python: 是否忽略链接中不兼容的\n            “Requires-Python” 值。默认为 False。\n        "
        link_collector = LinkCollector.create(session, options=options)
        selection_prefs = SelectionPreferences(
            allow_yanked=True,
            format_control=options.format_control,
            release_control=options.release_control,
            prefer_binary=options.prefer_binary,
            ignore_requires_python=ignore_requires_python,
        )

        return PackageFinder.create(
            link_collector=link_collector,
            selection_prefs=selection_prefs,
            target_python=target_python,
            uploaded_prior_to=options.uploaded_prior_to,
        )
