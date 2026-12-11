"\n用于与安装方案相关联的类型。\n\n关于可用方案及其上下文的总体说明，见\nhttps://docs.python.org/3/install/index.html#alternate-installation。\n"

from dataclasses import dataclass

SCHEME_KEYS = ["platlib", "purelib", "headers", "scripts", "data"]


@dataclass(frozen=True, slots=True)
class Scheme:
    "Scheme 保存作为基准目录的各类路径，\n    这些目录存放与 Python 包相关的产物。\n    "

    platlib: str
    purelib: str
    headers: str
    scripts: str
    data: str
