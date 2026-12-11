"基于 HTTP 的惰性 ZIP"

from __future__ import annotations

__all__ = ["HTTPRangeRequestUnsupported", "dist_from_wheel_url"]

from bisect import bisect_left, bisect_right
from collections.abc import Generator
from contextlib import contextmanager
from tempfile import NamedTemporaryFile
from typing import Any
from zipfile import BadZipFile, ZipFile

from pip._vendor.packaging.utils import NormalizedName
from pip._vendor.requests.models import CONTENT_CHUNK_SIZE, Response

from pip._internal.metadata import BaseDistribution, MemoryWheel, get_wheel_distribution
from pip._internal.network.session import PipSession
from pip._internal.network.utils import HEADERS, raise_for_status, response_chunks


class HTTPRangeRequestUnsupported(Exception):
    pass


def dist_from_wheel_url(
    name: NormalizedName, url: str, session: PipSession
) -> BaseDistribution:
    "从给定的 wheel URL 返回分发包对象。\n\n    它会使用 HTTP 范围请求，只抓取 wheel 中包含元数据的那部分，\n    刚好足够构造该对象。若服务器不支持这类请求，\n    则抛出 HTTPRangeRequestUnsupported。\n    "
    with LazyZipOverHTTP(url, session) as zf:
        # For read-only ZIP files, ZipFile only needs methods read,
        # seek, seekable and tell, not the whole IO protocol.
        wheel = MemoryWheel(zf.name, zf)  # type: ignore
        # After context manager exit, wheel.name
        # is an invalid file by intention.
        return get_wheel_distribution(wheel, name)


class LazyZipOverHTTP:
    "映射到基于 HTTP 的 ZIP 文件的类文件对象。\n\n    它使用 HTTP 范围请求惰性抓取文件内容，内容预期会交给 ZipFile 处理。\n    若服务器不支持这类请求，则在初始化时抛出 HTTPRangeRequestUnsupported。\n    "

    def __init__(
        self, url: str, session: PipSession, chunk_size: int = CONTENT_CHUNK_SIZE
    ) -> None:
        head = session.head(url, headers=HEADERS)
        raise_for_status(head)
        assert head.status_code == 200
        self._session, self._url, self._chunk_size = session, url, chunk_size
        self._length = int(head.headers["Content-Length"])
        self._file = NamedTemporaryFile()
        self.truncate(self._length)
        self._left: list[int] = []
        self._right: list[int] = []
        if "bytes" not in head.headers.get("Accept-Ranges", "none"):
            raise HTTPRangeRequestUnsupported("不支持范围请求")
        self._check_zip()

    @property
    def mode(self) -> str:
        "打开模式，始终为 rb。"
        return "rb"

    @property
    def name(self) -> str:
        "底层文件的路径。"
        return self._file.name

    def seekable(self) -> bool:
        "返回是否支持随机访问，结果为 True。"
        return True

    def close(self) -> None:
        "关闭文件。"
        self._file.close()

    @property
    def closed(self) -> bool:
        "文件是否已关闭。"
        return self._file.closed

    def read(self, size: int = -1) -> bytes:
        "从对象中读取最多 size 个字节并返回。\n\n        为方便起见，若未指定 size 或 size 为 -1，\n        则返回直到 EOF 的全部字节。若已到达 EOF，\n        返回的字节数可能少于 size。\n        "
        download_size = max(size, self._chunk_size)
        start, length = self.tell(), self._length
        stop = length if size < 0 else min(start + download_size, length)
        start = max(0, stop - download_size)
        self._download(start, stop - 1)
        return self._file.read(size)

    def readable(self) -> bool:
        "返回文件是否可读，结果为 True。"
        return True

    def seek(self, offset: int, whence: int = 0) -> int:
        """Change stream position and return the new absolute position.

        Seek to offset relative position indicated by whence:
        * 0: Start of stream (the default).  pos should be >= 0;
        * 1: Current position - pos may be negative;
        * 2: End of stream - pos usually negative.
        """
        return self._file.seek(offset, whence)

    def tell(self) -> int:
        "返回当前位置。"
        return self._file.tell()

    def truncate(self, size: int | None = None) -> int:
        "把流调整为给定的字节大小。\n\n        若未指定 size，则调整到当前位置。\n        当前流位置不变。\n\n        返回新的文件大小。\n        "
        return self._file.truncate(size)

    def writable(self) -> bool:
        """Return False."""
        return False

    def __enter__(self) -> LazyZipOverHTTP:
        self._file.__enter__()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._file.__exit__(*exc)

    @contextmanager
    def _stay(self) -> Generator[None, None, None]:
        "返回一个保持当前位置的上下文管理器。\n\n        代码块结束时，回到原来的位置。\n        "
        pos = self.tell()
        try:
            yield
        finally:
            self.seek(pos)

    def _check_zip(self) -> None:
        "检查并下载，直到文件成为有效的 ZIP。"
        end = self._length - 1
        for start in reversed(range(0, end, self._chunk_size)):
            self._download(start, end)
            with self._stay():
                try:
                    # For read-only ZIP files, ZipFile only needs
                    # methods read, seek, seekable and tell.
                    ZipFile(self)
                except BadZipFile:
                    pass
                else:
                    break

    def _stream_response(
        self, start: int, end: int, base_headers: dict[str, str] = HEADERS
    ) -> Response:
        "返回从 start 到 end 的范围请求的 HTTP 响应。"
        headers = base_headers.copy()
        headers["Range"] = f"bytes={start}-{end}"
        # TODO: Get range requests to be correctly cached
        headers["Cache-Control"] = "no-cache"
        return self._session.get(self._url, headers=headers, stream=True)

    def _merge(
        self, start: int, end: int, left: int, right: int
    ) -> Generator[tuple[int, int], None, None]:
        """Return a generator of intervals to be fetched.

        Args:
            start (int): Start of needed interval
            end (int): End of needed interval
            left (int): Index of first overlapping downloaded data
            right (int): Index after last overlapping downloaded data
        """
        lslice, rslice = self._left[left:right], self._right[left:right]
        i = start = min([start] + lslice[:1])
        end = max([end] + rslice[-1:])
        for j, k in zip(lslice, rslice):
            if j > i:
                yield i, j - 1
            i = k + 1
        if i <= end:
            yield i, end
        self._left[left:right], self._right[left:right] = [start], [end]

    def _download(self, start: int, end: int) -> None:
        "下载从 start 到 end（含两端）的字节。"
        with self._stay():
            left = bisect_left(self._right, start)
            right = bisect_right(self._left, end)
            for start, end in self._merge(start, end, left, right):
                response = self._stream_response(start, end)
                response.raise_for_status()
                self.seek(start)
                for chunk in response_chunks(response, self._chunk_size):
                    self._file.write(chunk)
