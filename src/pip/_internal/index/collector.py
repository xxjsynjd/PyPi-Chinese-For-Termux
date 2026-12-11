"\n本模块的主要目的是暴露 LinkCollector.collect_sources()。\n"

from __future__ import annotations

import collections
import email.message
import functools
import itertools
import json
import logging
import os
import urllib.parse
from collections.abc import Callable, Iterable, MutableMapping, Sequence
from dataclasses import dataclass
from html.parser import HTMLParser
from optparse import Values
from typing import (
    NamedTuple,
    Protocol,
)

from pip._vendor.packaging.utils import canonicalize_name
from pip._vendor.requests import Response
from pip._vendor.requests.exceptions import RetryError

from pip._internal.exceptions import (
    ConnectionFailedError,
    ConnectionTimeoutError,
    NetworkConnectionError,
    ProxyConnectionError,
    SSLMissingError,
    SSLVerificationError,
)
from pip._internal.models.link import Link
from pip._internal.models.search_scope import SearchScope
from pip._internal.network.session import PipSession
from pip._internal.network.utils import raise_for_status
from pip._internal.utils.filetypes import is_archive_file
from pip._internal.utils.misc import redact_auth_from_url
from pip._internal.utils.urls import url_to_path
from pip._internal.vcs import vcs

from .sources import CandidatesFromPage, LinkSource, build_source

logger = logging.getLogger(__name__)

ResponseHeaders = MutableMapping[str, str]


def _match_vcs_scheme(url: str) -> str | None:
    "在 URL 中查找 VCS 方案。\n\n    返回匹配到的 VCS 方案；若无匹配则返回 None。\n    "
    for scheme in vcs.schemes:
        if url.lower().startswith(scheme) and url[len(scheme)] in "+:":
            return scheme
    return None


class _NotAPIContent(Exception):
    def __init__(self, content_type: str, request_desc: str) -> None:
        super().__init__(content_type, request_desc)
        self.content_type = content_type
        self.request_desc = request_desc


def _ensure_api_header(response: Response) -> None:
    "\n    检查 Content-Type 头部，确保响应包含 Simple API 内容。\n\n    若内容类型不是有效的内容类型，则抛出 `_NotAPIContent`。\n    "
    content_type = response.headers.get("Content-Type", "Unknown")

    content_type_l = content_type.lower()
    if content_type_l.startswith(
        (
            "text/html",
            "application/vnd.pypi.simple.v1+html",
            "application/vnd.pypi.simple.v1+json",
        )
    ):
        return

    raise _NotAPIContent(content_type, response.request.method)  # type: ignore[arg-type]


class _NotHTTP(Exception):
    pass


def _ensure_api_response(url: str, session: PipSession) -> None:
    "\n    向该 URL 发送 HEAD 请求，并确保响应包含 simple API 内容。\n\n    若该 URL 不可用于 HEAD 请求，则抛出 `_NotHTTP`；\n    若内容类型不是有效的内容类型，则抛出 `_NotAPIContent`。\n    "
    scheme, netloc, path, query, fragment = urllib.parse.urlsplit(url)
    if scheme not in {"http", "https"}:
        raise _NotHTTP()

    resp = session.head(url, allow_redirects=True)
    raise_for_status(resp)

    _ensure_api_header(resp)


def _get_simple_response(
    url: str,
    session: PipSession,
    force_revalidate: bool = False,
) -> Response:
    """Access an Simple API response with GET, and return the response.

    This consists of three parts:

    1. If the URL looks suspiciously like an archive, send a HEAD first to
       check the Content-Type is HTML or Simple API, to avoid downloading a
       large file. Raise `_NotHTTP` if the content type cannot be determined, or
       `_NotAPIContent` if it is not HTML or a Simple API.
    2. Actually perform the request. Raise HTTP exceptions on network failures.
    3. Check the Content-Type header to make sure we got a Simple API response,
       and raise `_NotAPIContent` otherwise.
    """
    if is_archive_file(Link(url).filename):
        _ensure_api_response(url, session=session)

    logger.debug("正在获取页面 %s", redact_auth_from_url(url))

    headers = {
        "Accept": ", ".join(
            [
                "application/vnd.pypi.simple.v1+json",
                "application/vnd.pypi.simple.v1+html; q=0.1",
                "text/html; q=0.01",
            ]
        ),
    }

    if force_revalidate:
        # Using max-age=0 rather than no-cache still supports conditional
        # requests, minimizing traffic when the page hasn't changed.
        # See pypa/pip#5670.
        logger.debug("正在刷新包索引响应。")
        headers["Cache-Control"] = "max-age=0"

    resp = session.get(url, headers=headers)
    raise_for_status(resp)

    # The check for archives above only works if the url ends with
    # something that looks like an archive. However that is not a
    # requirement of an url. Unless we issue a HEAD request on every
    # url we cannot know ahead of time for sure if something is a
    # Simple API response or not. However we can check after we've
    # downloaded it.
    _ensure_api_header(resp)

    logger.debug(
        "已获取页面 %s（类型 %s）",
        redact_auth_from_url(url),
        resp.headers.get("Content-Type", "Unknown"),
    )

    return resp


def _get_encoding_from_headers(headers: ResponseHeaders) -> str | None:
    "判断头部中是否包含任何编码信息。"
    if headers and "Content-Type" in headers:
        m = email.message.Message()
        m["content-type"] = headers["Content-Type"]
        charset = m.get_param("charset")
        if charset:
            return str(charset)
    return None


class CacheablePageContent:
    def __init__(self, page: IndexContent) -> None:
        assert page.cache_link_parsing
        self.page = page

    def __eq__(self, other: object) -> bool:
        return isinstance(other, type(self)) and self.page.url == other.page.url

    def __hash__(self) -> int:
        return hash(self.page.url)


class ParseLinks(Protocol):
    def __call__(self, page: IndexContent) -> Iterable[Link]: ...


def with_cached_index_content(fn: ParseLinks) -> ParseLinks:
    "\n    给定一个从 IndexContent 解析 Iterable[Link] 的函数，缓存该函数的结果\n    （以 CacheablePageContent 为键），除非 IndexContent 的 `page` 满足\n    `page.cache_link_parsing == False`。\n    "

    @functools.cache
    def wrapper(cacheable_page: CacheablePageContent) -> list[Link]:
        return list(fn(cacheable_page.page))

    @functools.wraps(fn)
    def wrapper_wrapper(page: IndexContent) -> list[Link]:
        if page.cache_link_parsing:
            return wrapper(CacheablePageContent(page))
        return list(fn(page))

    return wrapper_wrapper


@with_cached_index_content
def parse_links(page: IndexContent) -> Iterable[Link]:
    "\n    解析 Simple API 的索引内容，并把其中的锚点元素作为 Link 对象逐个产出。\n    "

    content_type_l = page.content_type.lower()
    if content_type_l.startswith("application/vnd.pypi.simple.v1+json"):
        data = json.loads(page.content)
        for file in data.get("files", []):
            link = Link.from_json(file, page.url)
            if link is None:
                continue
            yield link
        return

    parser = HTMLLinkParser(page.url)
    encoding = page.encoding or "utf-8"
    parser.feed(page.content.decode(encoding))

    url = page.url
    base_url = parser.base_url or url
    for anchor in parser.anchors:
        link = Link.from_element(anchor, page_url=url, base_url=base_url)
        if link is None:
            continue
        yield link


@dataclass(frozen=True)
class IndexContent:
    """Represents one response (or page), along with its URL.

    :param encoding: the encoding to decode the given content.
    :param url: the URL from which the HTML was downloaded.
    :param cache_link_parsing: whether links parsed from this page's url
                               should be cached. PyPI index urls should
                               have this set to False, for example.
    """

    content: bytes
    content_type: str
    encoding: str | None
    url: str
    cache_link_parsing: bool = True

    def __str__(self) -> str:
        return redact_auth_from_url(self.url)


class HTMLLinkParser(HTMLParser):
    "\n    保留第一个 base HREF 及所有锚点元素属性的 HTMLParser。\n    "

    def __init__(self, url: str) -> None:
        super().__init__(convert_charrefs=True)

        self.url: str = url
        self.base_url: str | None = None
        self.anchors: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "base" and self.base_url is None:
            href = self.get_href(attrs)
            if href is not None:
                self.base_url = href
        elif tag == "a":
            self.anchors.append(dict(attrs))

    def get_href(self, attrs: list[tuple[str, str | None]]) -> str | None:
        for name, value in attrs:
            if name == "href":
                return value
        return None


def _handle_get_simple_fail(
    link: Link,
    reason: str | Exception,
    meth: Callable[..., None] | None = None,
) -> None:
    if meth is None:
        meth = logger.debug
    meth("无法获取 URL %s：%s —— 已跳过", link, reason)


def _make_index_content(
    response: Response, cache_link_parsing: bool = True
) -> IndexContent:
    encoding = _get_encoding_from_headers(response.headers)
    return IndexContent(
        response.content,
        response.headers["Content-Type"],
        encoding=encoding,
        url=response.url,
        cache_link_parsing=cache_link_parsing,
    )


def _get_index_content(
    link: Link,
    *,
    session: PipSession,
    force_revalidate: bool = False,
) -> IndexContent | None:
    url = link.url.split("#", 1)[0]

    # Check for VCS schemes that do not support lookup as web pages.
    vcs_scheme = _match_vcs_scheme(url)
    if vcs_scheme:
        logger.warning(
            "无法访问 %s URL %s，因为它不支持以网页形式查找。",
            vcs_scheme,
            link,
        )
        return None

    # Tack index.html onto file:// URLs that point to directories
    if url.startswith("file:") and os.path.isdir(url_to_path(url)):
        # add trailing slash if not present so urljoin doesn't trim
        # final segment
        if not url.endswith("/"):
            url += "/"
        # TODO: In the future, it would be nice if pip supported PEP 691
        #       style responses in the file:// URLs, however there's no
        #       standard file extension for application/vnd.pypi.simple.v1+json
        #       so we'll need to come up with something on our own.
        url = urllib.parse.urljoin(url, "index.html")
        logger.debug(" file: URL 指向目录，正在获取 %s", url)

    try:
        resp = _get_simple_response(
            url, session=session, force_revalidate=force_revalidate
        )
    except _NotHTTP:
        logger.warning(
            "跳过页面 %s，因为它看起来是归档文件，无法通过 HTTP HEAD 请求检查。",
            link,
        )
    except _NotAPIContent as exc:
        logger.warning(
            "跳过页面 %s，因为 %s 请求得到的 Content-Type 为 %s。仅支持 application/vnd.pypi.simple.v1+json、application/vnd.pypi.simple.v1+html 与 text/html 三种内容类型",
            link,
            exc.request_desc,
            exc.content_type,
        )
    except (RetryError, NetworkConnectionError) as exc:
        _handle_get_simple_fail(link, exc)
    except (SSLVerificationError, SSLMissingError) as exc:
        reason = f"确认 SSL 证书时出现问题：{exc.context}"
        _handle_get_simple_fail(link, reason, meth=logger.info)
    except ConnectionFailedError as exc:
        _handle_get_simple_fail(link, f"连接错误：{exc.context}")
    except ProxyConnectionError as exc:
        _handle_get_simple_fail(link, f"代理连接错误：{exc.context}")
    except ConnectionTimeoutError as exc:
        _handle_get_simple_fail(link, str(exc.context))
    else:
        return _make_index_content(resp, cache_link_parsing=link.cache_link_parsing)
    return None


class CollectedSources(NamedTuple):
    find_links: Sequence[LinkSource | None]
    index_urls: Sequence[LinkSource | None]


class LinkCollector:
    "\n    负责从所有已配置的位置收集 Link 对象，必要时发起网络请求。\n\n    本类的主要方法是 collect_sources()。\n    "

    def __init__(
        self,
        session: PipSession,
        search_scope: SearchScope,
    ) -> None:
        self.search_scope = search_scope
        self.session = session

    @classmethod
    def create(
        cls,
        session: PipSession,
        options: Values,
        suppress_no_index: bool = False,
    ) -> LinkCollector:
        "\n        :param session: 用于发起请求的会话。\n        :param suppress_no_index: 构造 SearchScope 对象时是否忽略\n            --no-index 选项。\n        "
        index_urls = [options.index_url] + options.extra_index_urls
        if options.no_index and not suppress_no_index:
            logger.debug(
                "忽略索引：%s",
                ",".join(redact_auth_from_url(url) for url in index_urls),
            )
            index_urls = []

        # Make sure find_links is a list before passing to create().
        find_links = options.find_links or []

        search_scope = SearchScope.create(
            find_links=find_links,
            index_urls=index_urls,
            no_index=options.no_index,
        )
        link_collector = LinkCollector(
            session=session,
            search_scope=search_scope,
        )
        return link_collector

    @property
    def find_links(self) -> list[str]:
        return self.search_scope.find_links

    def fetch_response(
        self, location: Link, package_name: str | None = None
    ) -> IndexContent | None:
        "\n        抓取包含包链接的 HTML 页面。\n        "
        # By default we may return cached /simple/ responses. Users can force
        # revalidation to ensure newly uploaded distributions become visible
        # immediately after publication. See pypa/pip#5670.
        force_revalidate = self.session.refresh_package
        should_force_revalidate = ":all:" in force_revalidate or (
            package_name is not None
            and canonicalize_name(package_name) in force_revalidate
        )
        return _get_index_content(
            location,
            session=self.session,
            force_revalidate=should_force_revalidate,
        )

    def collect_sources(
        self,
        project_name: str,
        candidates_from_page: CandidatesFromPage,
    ) -> CollectedSources:
        # The OrderedDict calls deduplicate sources by URL.
        index_url_sources = collections.OrderedDict(
            build_source(
                loc,
                candidates_from_page=candidates_from_page,
                page_validator=self.session.is_secure_origin,
                expand_dir=False,
                cache_link_parsing=False,
                project_name=project_name,
            )
            for loc in self.search_scope.get_index_urls_locations(project_name)
        ).values()
        find_links_sources = collections.OrderedDict(
            build_source(
                loc,
                candidates_from_page=candidates_from_page,
                page_validator=self.session.is_secure_origin,
                expand_dir=True,
                cache_link_parsing=True,
                project_name=project_name,
            )
            for loc in self.find_links
        ).values()

        if logger.isEnabledFor(logging.DEBUG):
            lines = [
                f"* {s.link}"
                for s in itertools.chain(find_links_sources, index_url_sources)
                if s is not None and s.link is not None
            ]
            lines = [
                f"{len(lines)} 个位置，用于搜索以下包的版本：{project_name}:"
            ] + lines
            logger.debug("\n".join(lines))

        return CollectedSources(
            find_links=list(find_links_sources),
            index_urls=list(index_url_sources),
        )
