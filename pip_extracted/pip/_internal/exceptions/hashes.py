"哈希校验相关的 pip 异常。"

from __future__ import annotations

from itertools import chain, groupby, repeat
from typing import TYPE_CHECKING

from pip._internal.exceptions._base import InstallationError

if TYPE_CHECKING:
    from hashlib import _Hash

    from pip._internal.req.req_install import InstallRequirement


class HashErrors(InstallationError):
    "把多个 HashError 实例合并成一个用于报告"

    def __init__(self) -> None:
        self.errors: list[HashError] = []

    def append(self, error: HashError) -> None:
        self.errors.append(error)

    def __str__(self) -> str:
        lines = []
        self.errors.sort(key=lambda e: e.order)
        for cls, errors_of_cls in groupby(self.errors, lambda e: e.__class__):
            lines.append(cls.head)
            lines.extend(e.body() for e in errors_of_cls)
        if lines:
            return "\n".join(lines)
        return ""

    def __bool__(self) -> bool:
        return bool(self.errors)


class HashError(InstallationError):
    """
    A failure to verify a package against known-good hashes

    :cvar order: An int sorting hash exception classes by difficulty of
        recovery (lower being harder), so the user doesn't bother fretting
        about unpinned packages when he has deeper issues, like VCS
        dependencies, to deal with. Also keeps error reports in a
        deterministic order.
    :cvar head: A section heading for display above potentially many
        exceptions of this kind
    :ivar req: The InstallRequirement that triggered this error. This is
        pasted on after the exception is instantiated, because it's not
        typically available earlier.

    """

    req: InstallRequirement | None = None
    head = ""
    order: int = -1

    def body(self) -> str:
        """Return a summary of me for display under the heading.

        This default implementation simply prints a description of the
        triggering requirement.

        :param req: The InstallRequirement that provoked this error, with
            its link already populated by the resolver's _populate_link().

        """
        return f"    {self._requirement_name()}"

    def __str__(self) -> str:
        return f"{self.head}\n{self.body()}"

    def _requirement_name(self) -> str:
        "返回触发该异常的依赖要求的描述。\n\n        该默认实现返回依赖要求的详细描述，并带上行号\n\n        "
        return str(self.req) if self.req else "unknown package"


class VcsHashUnsupported(HashError):
    "为基于版本控制系统的依赖要求提供了哈希值，但我们没有对\n    这类来源计算哈希的方法。"

    order = 0
    head = (
        "无法校验这些依赖要求的哈希，因为我们没有对版本控制仓库计算哈希的方法："
    )


class DirectoryUrlHashUnsupported(HashError):
    "为基于版本控制系统的依赖要求提供了哈希值，但我们没有对\n    这类来源计算哈希的方法。"

    order = 1
    head = (
        "无法校验这些 file:// 依赖要求的哈希，因为它们指向目录："
    )


class HashMissing(HashError):
    "某个依赖要求需要哈希值，但缺失了。"

    order = 2
    head = (
        "Hashes are required in --require-hashes mode, but they are "
        "missing from some requirements. Here is a list of those "
        "requirements along with the hashes their downloaded archives "
        "actually had. Add lines like these to your requirements files to "
        "prevent tampering. (If you did not enable --require-hashes "
        "manually, note that it turns on automatically when any package "
        "has a hash.)"
    )

    def __init__(self, gotten_hash: str) -> None:
        "\n        :param gotten_hash: 我们刚刚下载的（可能被篡改的）归档文件的\n            哈希值\n        "
        self.gotten_hash = gotten_hash

    def body(self) -> str:
        # Dodge circular import.
        from pip._internal.utils.hashes import FAVORITE_HASH

        package = None
        if self.req:
            # In the case of URL-based requirements, display the original URL
            # seen in the requirements file rather than the package name,
            # so the output can be directly copied into the requirements file.
            package = (
                self.req.original_link
                if self.req.is_direct
                # In case someone feeds something downright stupid
                # to InstallRequirement's constructor.
                else getattr(self.req, "req", None)
            )
        return "    {} --hash={}:{}".format(
            package or "unknown package", FAVORITE_HASH, self.gotten_hash
        )


class HashUnpinned(HashError):
    "某个依赖要求指定了哈希值，但没有固定到具体版本。"

    order = 3
    head = (
        "在 --require-hashes 模式下，所有依赖要求都必须用 == 固定版本。以下这些没有："
    )


class HashMismatch(HashError):
    "\n    分发包文件的哈希值不匹配。\n\n    :ivar package_name: 触发哈希不匹配的包名。可以在这之后写入该属性\n        以改进错误消息。\n\n    "

    order = 4
    head = (
        "这些包与依赖要求文件中的哈希值不匹配。如果你更新了包版本，请同步更新哈希值。否则请仔细检查包的内容：可能有人篡改了它们。"
    )

    def __init__(self, allowed: dict[str, list[str]], gots: dict[str, _Hash]) -> None:
        "\n        :param allowed: 算法名到允许的十六进制摘要列表的字典\n        :param gots: 算法名到我们从可疑文件中实际得到的哈希值的字典\n        "
        self.allowed = allowed
        self.gots = gots

    def body(self) -> str:
        return f"    {self._requirement_name()}:\n{self._hash_comparison()}"

    def _hash_comparison(self) -> str:
        """
        Return a comparison of actual and expected hash values.

        Example::

               Expected sha256 abcdeabcdeabcdeabcdeabcdeabcdeabcdeabcdeabcde
                            or 123451234512345123451234512345123451234512345
                    Got        bcdefbcdefbcdefbcdefbcdefbcdefbcdefbcdefbcdef

        """

        def hash_then_or(hash_name: str) -> chain[str]:
            # For now, all the decent hashes have 6-char names, so we can get
            # away with hard-coding space literals.
            return chain([hash_name], repeat("    or"))

        lines: list[str] = []
        for hash_name, expecteds in self.allowed.items():
            prefix = hash_then_or(hash_name)
            lines.extend((f"        Expected {next(prefix)} {e}") for e in expecteds)
            lines.append(
                f"             Got        {self.gots[hash_name].hexdigest()}\n"
            )
        return "\n".join(lines)
