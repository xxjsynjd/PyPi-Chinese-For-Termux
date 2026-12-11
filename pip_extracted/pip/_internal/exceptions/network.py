"网络相关的 pip 异常。"

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pip._vendor.rich.markup import escape
from pip._vendor.rich.text import Text

from pip._internal.exceptions._base import DiagnosticPipError, PipError

if TYPE_CHECKING:
    from pip._vendor import urllib3
    from pip._vendor.requests.models import PreparedRequest, Request, Response

    from pip._internal.network.download import _FileDownload


class NetworkConnectionError(PipError):
    "HTTP 连接错误"

    def __init__(
        self,
        error_msg: str,
        response: Response | None = None,
        request: Request | PreparedRequest | None = None,
    ) -> None:
        "\n        用 `request` 与 `response` 对象初始化 NetworkConnectionError。\n        "
        self.response = response
        self.request = request
        self.error_msg = error_msg
        if (
            self.response is not None
            and not self.request
            and hasattr(response, "request")
        ):
            self.request = self.response.request
        super().__init__(error_msg, response, request)

    def __str__(self) -> str:
        return str(self.error_msg)


class ConnectionFailedError(DiagnosticPipError):
    reference = "connection-failed"

    def __init__(self, url: str, host: str, error: Exception) -> None:
        from http.client import RemoteDisconnected

        from pip._vendor.urllib3.exceptions import (
            NameResolutionError,
            NewConnectionError,
            ProtocolError,
        )

        details = str(error)
        if isinstance(error, NameResolutionError):
            parts = details.split("无法解析 ", maxsplit=1)
            if len(parts) == 2:
                details = "无法解析以下地址的 IP：" + parts[1]
        elif isinstance(error, NewConnectionError):
            parts = details.split("无法建立新连接：", maxsplit=1)
            if len(parts) == 2:
                _, details = parts
        elif isinstance(error, ProtocolError):
            try:
                reason = error.args[1]
            except IndexError:
                pass
            else:
                if isinstance(reason, (RemoteDisconnected, ConnectionResetError)):
                    details = (
                        "服务器未作任何回复便关闭了连接。"
                    )

        super().__init__(
            message=(
                f"无法连接到 [magenta]{escape(host)}[/]，抓取目标为 {escape(url)}"
            ),
            context=Text(details),
            hint_stmt=(
                f"你是否已接入互联网？如果是，请检查你的系统能否连接 [magenta]{escape(host)}[/] 后重试。可能有防火墙或代理阻止了连接。"
            ),
        )


class ConnectionTimeoutError(DiagnosticPipError):
    reference = "connection-timeout"

    def __init__(
        self,
        url: str,
        host: str,
        *,
        kind: Literal["connect", "read"],
        timeout: float,
    ) -> None:
        context = Text.assemble(
            (host, "magenta"), f" 未在以下时间内响应：{timeout} seconds"
        )
        if kind == "connect":
            context.append("（在建立连接时）")
        super().__init__(
            message=f"无法抓取 {escape(url)}",
            context=context,
            hint_stmt=(
                "这很可能是远程服务器或网络连接的临时问题。若该错误持续出现，请检查网络配置。可能有防火墙或代理阻止了连接。"
            ),
        )


class SSLMissingError(DiagnosticPipError):
    reference = "ssl-missing"

    def __init__(self, url: str) -> None:
        super().__init__(
            message=f"无法为以下地址建立安全连接：{escape(url)}",
            context="'ssl' 模块不可用，但 HTTPS URL 需要它",
            hint_stmt=None,
        )


class SSLVerificationError(DiagnosticPipError):
    reference = "ssl-verification-failed"

    def __init__(self, url: str, host: str, error: urllib3.exceptions.SSLError) -> None:
        message = (
            f"无法建立到 [magenta] 的安全连接{escape(host)}[/]，抓取目标为 {escape(url)}"
        )
        hint = "你可能需要使用 --cert，或检查代理/防火墙配置"
        super().__init__(message=message, context=Text(str(error)), hint_stmt=hint)


class ProxyConnectionError(DiagnosticPipError):
    reference = "proxy-connection-failed"

    def __init__(
        self, url: str, proxy: str, error: urllib3.exceptions.ProxyError
    ) -> None:
        super().__init__(
            message=(
                f"无法连接到代理 [magenta]{escape(proxy)}[/]，抓取目标为 {escape(url)}"
            ),
            context=Text(str(error)),
            hint_stmt="这很可能是代理配置问题。",
        )


class IncompleteDownloadError(DiagnosticPipError):
    "当下载器收到的字节数少于 Content-Length 头部所声明的字节数时抛出。"

    reference = "incomplete-download"

    def __init__(self, download: _FileDownload) -> None:
        # Dodge circular import.
        from pip._internal.utils.misc import format_size

        assert download.size is not None
        download_status = (
            f"{format_size(download.bytes_received)}/{format_size(download.size)}"
        )
        if download.reattempts:
            retry_status = f"after {download.reattempts + 1} attempts "
            hint = "用 --resume-retries 配置续传尝试次数上限。"
        else:
            # Download retrying is not enabled.
            retry_status = ""
            hint = "可以考虑使用 --resume-retries 启用下载续传。"
        message = Text(
            f"下载失败 {retry_status}，因为收到的字节数不足（{download_status})"
        )

        super().__init__(
            message=message,
            context=f"URL: {download.link.redacted_url}",
            hint_stmt=hint,
            note_stmt="这是网络连通性问题，不是 pip 的问题。",
        )
