"wheel 相关的 pip 异常。"

from pip._internal.exceptions._base import InstallationError


class InvalidWheelFilename(InstallationError):
    "无效的 wheel 文件名。"


class UnsupportedWheel(InstallationError):
    """Unsupported wheel."""


class InvalidWheel(InstallationError):
    "无效（例如已损坏）的 wheel。"

    def __init__(self, location: str, name: str):
        self.location = location
        self.name = name

    def __str__(self) -> str:
        return f"Wheel '{self.name}' 位于 {self.location} 无效。"
