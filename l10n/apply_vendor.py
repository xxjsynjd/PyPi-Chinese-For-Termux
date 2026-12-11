"""把 _vendor 内第三方库的日志文案也汉化（pip -v 时这些行会直接打印出来）。"""
import ast
import json
import pathlib
import sys

ROOT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "src/pip/_vendor")

EN2ZH = {
    # ---- CacheControl ----
    'Looking up "%s" in the cache': '正在缓存中查找 "%s"',
    'Current age based on date: %i': '依据日期计算的当前年龄：%i',
    'Updating cache with response from "%s"': '正在用来自 "%s" 的响应更新缓存',
    'No cache entry available': '没有可用的缓存条目',
    'Cache entry deserialization failed, entry ignored': '缓存条目反序列化失败，已忽略该条目',
    'Request header has "no-cache", cache bypassed': '请求头带有 "no-cache"，已绕过缓存',
    'Request header has "max_age" as 0, cache bypassed': '请求头中的 "max_age" 为 0，已绕过缓存',
    'Ignoring cached response: no date': '忽略缓存的响应：缺少日期',
    'Freshness lifetime from max-age: %i': '由 max-age 得到的有效期：%i',
    'Freshness lifetime from request max-age: %i': '由请求中的 max-age 得到的有效期：%i',
    'Adjusted current age from min-fresh: %i': '按 min-fresh 调整后的当前年龄：%i',
    'The response is "fresh", returning cached response': '响应仍然“新鲜”，返回缓存的响应',
    'The cached response is "stale" with no etag, purging': '缓存的响应已“过期”且没有 etag，正在清除',
    'Status code %s not in %s': '状态码 %s 不在 %s 中',
    'Response header has "no-store"': '响应头带有 "no-store"',
    'Request header has "no-store"': '请求头带有 "no-store"',
    'Purging existing cache entry to honor "no-store"': '为遵循 "no-store"，正在清除已有的缓存条目',
    'Response header has "Vary: *"': '响应头带有 "Vary: *"',
    'Caching due to etag': '因 etag 而缓存',
    'Purging cached response: no date or etag': '清除缓存的响应：既无日期也无 etag',
    'Caching permanent redirect': '缓存永久重定向',
    'Ignoring unknown cache-control directive: %s': '忽略未知的 cache-control 指令：%s',
    'Freshness lifetime from expires: %i': '由 expires 得到的有效期：%i',
    'Invalid value for cache-control directive %s, must be %s': 'cache-control 指令 %s 的取值无效，必须为 %s',
    'Caching b/c date exists and max-age > 0': '因存在日期且 max-age > 0 而缓存',
    'Missing value for cache-control directive: %s': 'cache-control 指令缺少取值：%s',

    # ---- distlib ----
    '_find failed: %r %r': '_find 失败：%r %r',
    '_find worked: %r %r': '_find 成功：%r %r',
    'not copying %s (up-to-date)': '未复制 %s（已是最新）',
    'copying and adjusting %s -> %s': '正在复制并调整 %s -> %s',
    'Failed to open %s': '打开 %s 失败',
    '%s is an empty file (skipping)': '%s 是空文件（跳过）',
    'Skipping existing file %s': '跳过已存在的文件 %s',
    'Failed to write executable - trying to use .deleteme logic': '写入可执行文件失败，尝试改用 .deleteme 方式',
    'Able to replace executable using .deleteme logic': '已通过 .deleteme 方式替换可执行文件',
    'Copying %s to %s': '正在把 %s 复制到 %s',
    'Copying stream %s to %s': '正在把数据流 %s 复制到 %s',
    'Byte-compiling %s to %s': '正在把 %s 编译为字节码 %s',
    'Default location unusable, using %s': '默认位置不可用，改用 %s',
    'publish %s: args = %s, kwargs = %s, result = %s': '发布 %s：args = %s, kwargs = %s, result = %s',
    'Directory exists but is not writable: %s': '目录存在但不可写：%s',
    'Unexpected response for JSON request: %s': 'JSON 请求得到意外响应：%s',
    'Failed to get external data for %s: %s': '获取 %s 的外部数据失败：%s',
    "Directory '%s' is not private": "目录 '%s' 的权限不是私有的",
    'Removing directory tree at %s': '正在删除目录树 %s',
    'Removing %s %s': '正在删除 %s %s',
    'Unable to create %s': '无法创建 %s',
    'changing mode of %s': '正在修改 %s 的权限模式',
    'changing mode of %s to %o': '正在把 %s 的权限模式改为 %o',
    'Exception during event publication': '发布事件时发生异常',
    'Host verified: %s': '主机已验证：%s',

    # ---- distro ----
    'Name: %s': '名称：%s',
    'Version: %s': '版本：%s',
    'Codename: %s': '代号：%s',

    # ---- idna ----
    'a domain argument is required when stdin is a terminal': '当标准输入是终端时必须提供域名参数',

    # ---- packaging ----
    'pylock minor version %s is not supported': '不支持 pylock 的次版本 %s',
    "Config variable '%s' is unset, Python ABI tag may be incorrect": "配置变量 '%s' 未设置，Python ABI 标签可能不正确",

    # ---- urllib3 ----
    'Added a stderr logging handler to logger: %s': '已为记录器添加 stderr 日志处理器：%s',
    'Certificate did not match expected hostname: %s. Certificate: %s': '证书与预期主机名不匹配：%s。证书：%s',
    'Failed to parse headers (url=%s): %s': '解析响应头失败（url=%s）：%s',
    'Starting new HTTP connection (%d): %s:%s': '正在建立新的 HTTP 连接（%d）：%s:%s',
    'Starting new HTTPS connection (%d): %s:%s': '正在建立新的 HTTPS 连接（%d）：%s:%s',
    'Resetting dropped connection: %s': '重置已断开的连接：%s',
    "Retrying (%r) after connection broken by '%r': %s": "连接因 '%r' 中断，正在重试（%r）：%s",
    'Redirecting %s -> %s': '正在重定向 %s -> %s',
    'Retry: %s': '重试：%s',
    'Connection pool is full, discarding connection: %s. Connection pool size: %s': '连接池已满，正在丢弃连接：%s。连接池大小：%s',
    'A problem was encountered with the certificate that prevented urllib3 from finding the SubjectAlternativeName field. This can affect certificate validation. The error was %s': '处理证书时遇到问题，导致 urllib3 无法找到 SubjectAlternativeName 字段，这会影响证书校验。错误信息：%s',
    'Received response with both Content-Length and Transfer-Encoding set. This is expressly forbidden by RFC 7230 sec 3.3.2. Ignoring Content-Length and attempting to process response as Transfer-Encoding: chunked.': '收到的响应同时设置了 Content-Length 与 Transfer-Encoding，这是 RFC 7230 第 3.3.2 节明确禁止的。将忽略 Content-Length，按 Transfer-Encoding: chunked 处理该响应。',
    'Converted retries value: %r -> %r': '已转换重试取值：%r -> %r',
    "Incremented Retry for (url='%s'): %r": "已为 (url='%s') 增加重试次数：%r",
}

stats = {"files": 0, "replaced": 0}

for path in sorted(ROOT.rglob("*.py")):
    src = path.read_text(encoding="utf-8")
    if not any(k in src for k in EN2ZH):
        continue
    try:
        tree = ast.parse(src)
    except SyntaxError:
        continue
    data = src.encode("utf-8")
    offs = [0]
    for i, b in enumerate(data):
        if b == 10:
            offs.append(i + 1)

    edits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        fn = node.func
        if not (isinstance(fn, ast.Attribute) and fn.attr in {"info", "warning", "error", "critical", "debug", "exception"}):
            continue
        a = node.args[0]
        if not (isinstance(a, ast.Constant) and isinstance(a.value, str)):
            continue
        zh = EN2ZH.get(a.value)
        if zh is None:
            continue
        start = offs[a.lineno - 1] + a.col_offset
        end = offs[a.end_lineno - 1] + a.end_col_offset
        edits.append((start, end, json.dumps(zh, ensure_ascii=False).encode("utf-8")))

    if not edits:
        continue
    edits.sort(key=lambda e: e[0], reverse=True)
    out = data
    for start, end, rep in edits:
        out = out[:start] + rep + out[end:]
    new = out.decode("utf-8")
    try:
        ast.parse(new)
    except SyntaxError as e:
        print(f"!! 语法失败，跳过 {path}: {e}")
        continue
    path.write_text(new, encoding="utf-8")
    stats["files"] += 1
    stats["replaced"] += len(edits)

print(stats)
