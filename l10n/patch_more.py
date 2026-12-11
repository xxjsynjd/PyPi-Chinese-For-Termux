"""补齐上一轮因长度阈值（>300 字符）与短字符串阈值被漏掉的用户可见英文文案。"""
import pathlib

EDITS = []


def add(path, old, new):
    EDITS.append((path, old, new))


B = "src/pip/_internal/"

# ---- 短提示 ----
add(B + "operations/prepare.py", 'logger.info("Saved %s", download_path)',
    'logger.info("已保存 %s", download_path)')
add(B + "req/req_install.py", 'logger.info("Saved %s", display_path(archive_path))',
    'logger.info("已保存 %s", display_path(archive_path))')
add(B + "cli/base_command.py", '"Exception information:"', '"异常信息："')
add(B + "cli/base_command.py", '"Exception:"', '"异常："')
add(B + "commands/cache.py", '"Cache contents:\\n"', '"缓存内容：\\n"')

# ---- root 运行警告 ----
add(B + "utils/misc.py",
    '''        "Running pip as the 'root' user can result in broken permissions and "
        "conflicting behaviour with the system package manager, possibly "
        "rendering your system unusable. "
        "It is recommended to use a virtual environment instead: "
        "https://pip.pypa.io/warnings/venv. "
        "Use the --root-user-action option if you know what you are doing and "
        "want to suppress this warning."''',
    '''        "以 'root' 用户运行 pip 可能导致权限错乱，并与系统包管理器发生冲突，"
        "甚至可能使系统无法使用。"
        "建议改用虚拟环境：https://pip.pypa.io/warnings/venv。"
        "如果清楚自己在做什么并希望屏蔽此警告，请使用 --root-user-action 选项。"''')

# ---- 选项帮助（超长，上一轮被跳过）----
add(B + "cli/cmdoptions.py",
    """Only use wheels compatible with Python abi <abi>, e.g. 'pypy_41'. If not specified, then the current interpreter abi tag is used. Use this option multiple times to specify multiple abis supported by the target interpreter. Generally you will need to specify --implementation, --platform, and --python-version when using this option.""",
    """只使用与 Python abi <abi> 兼容的 wheel，例如 'pypy_41'。未指定时使用当前解释器的 abi 标签。可多次使用以指定目标解释器支持的多个 abi。使用本选项时通常还需要同时指定 --implementation、--platform 和 --python-version。""")

add(B + "cli/cmdoptions.py",
    """Take only the dependencies of the provided requirements into account, not the requirements themselves. Cannot be used in combination with --no-deps, --group, --requirement, or --requirements-from-script. No user-supplied requirements will be handled, even if they were dependencies of other user-supplied requirements.""",
    """只考虑所给依赖要求的依赖，而不处理依赖要求本身。不能与 --no-deps、--group、--requirement 或 --requirements-from-script 同时使用。不会处理任何用户给出的依赖要求，即使它们也是其他用户依赖要求的依赖。""")

add(B + "cli/cmdoptions.py",
    """Only consider packages uploaded prior to the given value. Accepts an ISO 8601 datetime (e.g., '2023-01-01T00:00:00Z', uses local timezone if none specified) or duration in integer days with syntax `P<n>D` (e.g., 'P3D' for packages uploaded at least 3 days ago). Only effective when using indexes that provide upload-time metadata.""",
    """只考虑在给定时间之前上传的包。接受 ISO 8601 日期时间（如 '2023-01-01T00:00:00Z'，未指定时区时按本地时区）或整数天数形式的时长，语法为 `P<n>D`（如 'P3D' 表示至少 3 天前上传的包）。仅在使用提供了上传时间元数据的索引时有效。""")

add(B + "cli/cmdoptions.py",
    """Do not download binary packages. Cached binary packages may still be used. Can be supplied multiple times, and each time adds to the existing value. Accepts either ':all:' to disable all binary packages, ':none:' to empty the set (notice the colons), or one or more package names with commas between them (no colons). Note that some packages are tricky to compile and may fail to install when this option is used on them.""",
    """不下载二进制包。已缓存的二进制包仍可能被使用。可多次提供，每次都会追加到已有取值。接受 ':all:'（禁用全部二进制包）、':none:'（清空该集合，注意带冒号），或一个及以上用逗号分隔的包名（不带冒号）。注意某些包较难编译，对本选项涉及的这类包可能会安装失败。""")

add(B + "cli/cmdoptions.py",
    """Do not use source packages. Can be supplied multiple times, and each time adds to the existing value. Accepts either ":all:" to disable all source packages, ":none:" to empty the set, or one or more package names with commas between them. Packages without binary distributions will fail to install when this option is used on them.""",
    """不使用源码包。可多次提供，每次都会追加到已有取值。接受 ':all:'（禁用全部源码包）、':none:'（清空该集合），或一个及以上用逗号分隔的包名。没有二进制分发包的包在本选项生效时会安装失败。""")

add(B + "cli/cmdoptions.py",
    """Allow all release types (including pre-releases) for a package. Can be supplied multiple times, and each time adds to the existing value. Accepts either ":all:" to allow pre-releases for all packages, ":none:" to empty the set (notice the colons), or one or more package names with commas between them (no colons). Cannot be used with --pre.""",
    """允许某个包的所有发布类型（包括预发布）。可多次提供，每次都会追加到已有取值。接受 ':all:'（对所有包允许预发布）、':none:'（清空该集合，注意带冒号），或一个及以上用逗号分隔的包名（不带冒号）。不能与 --pre 同时使用。""")

add(B + "cli/cmdoptions.py",
    """Only allow final releases (no pre-releases) for a package. Can be supplied multiple times, and each time adds to the existing value. Accepts either ":all:" to disable pre-releases for all packages, ":none:" to empty the set, or one or more package names with commas between them. Cannot be used with --pre.""",
    """只允许某个包的正式版本（不使用预发布）。可多次提供，每次都会追加到已有取值。接受 ':all:'（对所有包禁用预发布）、':none:'（清空该集合），或一个及以上用逗号分隔的包名。不能与 --pre 同时使用。""")

add(B + "commands/install.py",
    """Installation prefix where lib, bin and other top-level folders are placed. Note that the resulting installation may contain scripts and other resources which reference the Python interpreter of pip, and not that of ``--prefix``. See also the ``--python`` option if the intention is to install packages into another (possibly pip-free) environment.""",
    """安装前缀，lib、bin 等顶层目录会放在这里。注意生成的安装内容中的脚本等资源引用的可能是 pip 自身的 Python 解释器，而不是 ``--prefix`` 对应的解释器。若想把包装进另一个（可能没有 pip 的）环境，请参见 ``--python`` 选项。""")

add(B + "commands/install.py",
    """Determines how dependency upgrading should be handled [default: %default]. "eager" - dependencies are upgraded regardless of whether the currently installed version satisfies the requirements of the upgraded package(s). "only-if-needed" -  are upgraded only when they do not satisfy the requirements of the upgraded package(s).""",
    """决定如何处理依赖升级 [默认：%default]。'eager'：无论当前已安装版本是否满足被升级包的要求，都会升级依赖。'only-if-needed'：仅当已安装版本不满足被升级包的要求时才升级。""")

add(B + "commands/install.py",
    """Generate a JSON file describing what pip did to install the provided requirements. Can be used in combination with --dry-run and --ignore-installed to 'resolve' the requirements. When - is used as file name it writes to stdout. When writing to stdout, please combine with the --quiet option to avoid mixing pip logging output with JSON output.""",
    """生成一个 JSON 文件，描述 pip 为安装所给依赖要求所做的操作。可与 --dry-run、--ignore-installed 组合，用于“解析”依赖要求。文件名用 - 时写入标准输出。写入标准输出时请配合 --quiet 选项，避免 pip 的日志输出与 JSON 输出混在一起。""")

# ---- --require-hashes 错误长文案 ----
add(B + "exceptions/hashes.py",
    """Hashes are required in --require-hashes mode, but they are missing from some requirements. Here is a list of those requirements along with the hashes their downloaded archives actually had. Add lines like these to your requirements files to prevent tampering. (If you did not enable --require-hashes manually, note that it turns on automatically when any package has a hash.)""",
    """在 --require-hashes 模式下必须提供哈希值，但部分依赖要求缺少哈希。下面是这些依赖要求及其下载归档实际的哈希值。请把类似的行加入依赖要求文件，以防内容被篡改。（如果你并未手动开启 --require-hashes，请注意只要有任一包带有哈希，该模式就会自动开启。）""")

for f, old, new in EDITS:
    p = pathlib.Path(f)
    s = p.read_text(encoding="utf-8")
    if old not in s:
        assert new in s, (f, old[:40])
        continue
    p.write_text(s.replace(old, new), encoding="utf-8")
print("补译条目：", len(EDITS))
