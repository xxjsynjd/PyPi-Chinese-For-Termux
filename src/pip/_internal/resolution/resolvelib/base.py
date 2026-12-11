from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Optional

from pip._vendor.packaging.specifiers import SpecifierSet
from pip._vendor.packaging.utils import NormalizedName
from pip._vendor.packaging.version import Version

from pip._internal.models.link import Link, links_equivalent
from pip._internal.req.req_install import InstallRequirement
from pip._internal.utils.hashes import Hashes

CandidateLookup = tuple[Optional["Candidate"], InstallRequirement | None]


def format_name(project: NormalizedName, extras: frozenset[NormalizedName]) -> str:
    if not extras:
        return project
    extras_expr = ",".join(sorted(extras))
    return f"{project}[{extras_expr}]"


@dataclass(frozen=True)
class Constraint:
    specifier: SpecifierSet
    hashes: Hashes
    hash_options: dict[str, list[str]]
    links: frozenset[Link]

    @classmethod
    def empty(cls) -> Constraint:
        return Constraint(SpecifierSet(), Hashes(), {}, frozenset())

    @classmethod
    def from_ireq(cls, ireq: InstallRequirement) -> Constraint:
        links = frozenset([ireq.link]) if ireq.link else frozenset()
        hash_options = {alg: list(v) for alg, v in ireq.hash_options.items()}
        return Constraint(
            ireq.specifier,
            ireq.hashes(trust_internet=False),
            hash_options,
            links,
        )

    def __bool__(self) -> bool:
        return bool(self.specifier) or bool(self.hashes) or bool(self.links)

    def __and__(self, other: InstallRequirement) -> Constraint:
        if not isinstance(other, InstallRequirement):
            return NotImplemented
        specifier = self.specifier & other.specifier
        hashes = self.hashes & other.hashes(trust_internet=False)
        if not self.hash_options:
            hash_options = {alg: list(v) for alg, v in other.hash_options.items()}
        elif not other.hash_options:
            hash_options = {alg: list(v) for alg, v in self.hash_options.items()}
        else:
            hash_options = {
                alg: [v for v in other.hash_options[alg] if v in self.hash_options[alg]]
                for alg in self.hash_options.keys() & other.hash_options.keys()
            }
        links = self.links
        if other.link:
            links = links.union([other.link])
        return Constraint(specifier, hashes, hash_options, links)

    def is_satisfied_by(self, candidate: Candidate) -> bool:
        # Reject if there are any mismatched URL constraints on this package.
        if self.links and not all(_match_link(link, candidate) for link in self.links):
            return False
        # We can safely always allow prereleases here since PackageFinder
        # already implements the prerelease logic, and would have filtered out
        # prerelease candidates if the user does not expect them.
        return self.specifier.contains(candidate.version, prereleases=True)

    def format_for_error(self) -> str:
        s = str(self.specifier)
        if self.links:
            s += f" (from {', '.join(str(link) for link in self.links)})"
        return s


class Requirement:
    @property
    def project_name(self) -> NormalizedName:
        "依赖要求的“项目名”。\n\n        若该依赖要求包含附加项，则与 ``name`` 不同：此时 ``name`` 会包含\n        ``[...]`` 部分，而本属性指项目本身的名称。\n        "
        raise NotImplementedError("子类应覆盖此属性")

    @property
    def name(self) -> str:
        "在解析器中标识该依赖要求的名称。\n\n        若该依赖要求包含附加项，则与 ``project_name`` 不同：此时\n        ``project_name`` 不含 ``[...]`` 部分。\n        "
        raise NotImplementedError("子类应覆盖此属性")

    def is_satisfied_by(self, candidate: Candidate) -> bool:
        return False

    def get_candidate_lookup(self) -> CandidateLookup:
        raise NotImplementedError("子类应覆盖此属性")

    def format_for_error(self) -> str:
        raise NotImplementedError("子类应覆盖此属性")


def _match_link(link: Link, candidate: Candidate) -> bool:
    if candidate.source_link:
        return links_equivalent(link, candidate.source_link)
    return False


class Candidate:
    @property
    def project_name(self) -> NormalizedName:
        "候选的“项目名”。\n\n        若该候选包含附加项，则与 ``name`` 不同：此时 ``name`` 会包含\n        ``[...]`` 部分，而本属性指项目本身的名称。\n        "
        raise NotImplementedError("请在子类中覆盖")

    @property
    def name(self) -> str:
        "在解析器中标识该候选的名称。\n\n        若该候选包含附加项，则与 ``project_name`` 不同：此时\n        ``project_name`` 不含 ``[...]`` 部分。\n        "
        raise NotImplementedError("请在子类中覆盖")

    @property
    def version(self) -> Version:
        raise NotImplementedError("请在子类中覆盖")

    @property
    def is_installed(self) -> bool:
        raise NotImplementedError("请在子类中覆盖")

    @property
    def is_editable(self) -> bool:
        raise NotImplementedError("请在子类中覆盖")

    @property
    def source_link(self) -> Link | None:
        raise NotImplementedError("请在子类中覆盖")

    def iter_dependencies(self, with_requires: bool) -> Iterable[Requirement | None]:
        raise NotImplementedError("请在子类中覆盖")

    def get_install_requirement(self) -> InstallRequirement | None:
        raise NotImplementedError("请在子类中覆盖")

    def format_for_error(self) -> str:
        raise NotImplementedError("子类应覆盖此属性")
