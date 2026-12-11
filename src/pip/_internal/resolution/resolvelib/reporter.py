from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from logging import getLogger
from typing import Any

from pip._vendor.resolvelib.reporters import BaseReporter

from .base import Candidate, Constraint, Requirement

logger = getLogger(__name__)


class PipReporter(BaseReporter[Requirement, Candidate, str]):
    def __init__(self, constraints: Mapping[str, Constraint] | None = None) -> None:
        self.reject_count_by_package: defaultdict[str, int] = defaultdict(int)
        self._constraints = constraints or {}

        # Only true after a second candidate of this package is rejected.
        self._messages_at_reject_count = {
            2: (
                "pip 正在查看 {package_name} 的多个版本，以确定哪个版本与其他依赖要求兼容。这可能需要一些时间。"
            ),
            8: (
                "pip 仍在查看 {package_name} 的多个版本，以确定哪个版本与其他依赖要求兼容。这可能需要一些时间。"
            ),
            13: (
                "这比通常耗时更长。你可能需要为依赖解析器提供更严格的约束以减少运行时间。参见 https://pip.pypa.io/warnings/backtracking。若想中止本次运行，请按 Ctrl + C。"
            ),
        }

    def rejecting_candidate(self, criterion: Any, candidate: Candidate) -> None:
        "报告某个候选被拒绝。\n\n        同时记录拒绝次数消息（如适用）以及导致拒绝的依赖要求与约束详情。\n        "
        self.reject_count_by_package[candidate.name] += 1

        count = self.reject_count_by_package[candidate.name]
        if count in self._messages_at_reject_count:
            message = self._messages_at_reject_count[count]
            logger.info("INFO: %s", message.format(package_name=candidate.name))

        msg = "由于冲突，将尝试另一个候选："
        for req_info in criterion.information:
            req, parent = req_info.requirement, req_info.parent
            msg += "\n    "
            if parent:
                msg += f"{parent.name} {parent.version} 依赖于 "
            else:
                msg += "用户请求了 "
            msg += req.format_for_error()

        # Add any relevant constraints
        if self._constraints:
            name = candidate.name
            constraint = self._constraints.get(name)
            if constraint and constraint.specifier:
                constraint_text = f"{name}{constraint.format_for_error()}"
                msg += f"\n    用户请求了（约束）{constraint_text}"

        logger.debug(msg)


class PipDebuggingReporter(BaseReporter[Requirement, Candidate, str]):
    "对所见每个事件都记录一条 info 日志的报告器。"

    def starting(self) -> None:
        logger.info("Reporter.starting()")

    def starting_round(self, index: int) -> None:
        logger.info("Reporter.starting_round(%r)", index)

    def ending_round(self, index: int, state: Any) -> None:
        logger.info("Reporter.ending_round(%r, state)", index)
        logger.debug("Reporter.ending_round(%r, %r)", index, state)

    def ending(self, state: Any) -> None:
        logger.info("Reporter.ending(%r)", state)

    def adding_requirement(
        self, requirement: Requirement, parent: Candidate | None
    ) -> None:
        logger.info("Reporter.adding_requirement(%r, %r)", requirement, parent)

    def rejecting_candidate(self, criterion: Any, candidate: Candidate) -> None:
        logger.info("Reporter.rejecting_candidate(%r, %r)", criterion, candidate)

    def pinning(self, candidate: Candidate) -> None:
        logger.info("Reporter.pinning(%r)", candidate)
