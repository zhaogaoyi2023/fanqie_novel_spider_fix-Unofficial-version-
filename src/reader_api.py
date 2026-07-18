"""
番茄小说 reader API 封装（基于 Playwright 浏览器内调用方案）

原理：番茄接口需要 a_bogus + msToken 签名，签名由页面内加载的 SDK 生成，
本地无法计算。方案是让 Playwright 打开真实页面，页面加载完毕后 SDK 已就绪，
此时在页面内执行 fetch() —— SDK 会自动追加签名。

参考：https://github.com/huixiaheyu/fanqie_novel_spider/issues/3
"""
import json
import os
import time
from typing import Optional, List, Dict, Any

from playwright.sync_api import sync_playwright, Browser, BrowserContext, Page


# 任一阅读页都行，仅用于让 SDK 加载并初始化
DEFAULT_WARMUP_URL = "https://fanqienovel.com/reader/7597808430463582782"
READER_FULL_API = "https://fanqienovel.com/api/reader/full"
BOOK_DIR_API = "https://fanqienovel.com/api/reader/directory/detail"
SEARCH_API = "https://fanqienovel.com/api/author/search/search_book/v1"


def _wait_sdk_ready(page: Page, timeout_ms: int = 30000):
    """等待页面内 SDK 加载并初始化完成。"""
    page.wait_for_function(
        "typeof window._SdkGlueInit === 'function' && typeof window.bdms === 'object'",
        timeout=timeout_ms,
    )


class ReaderAPI:
    """番茄小说 reader API 客户端。"""

    def __init__(
        self,
        headless: bool = True,
        cookies_file: Optional[str] = None,
        browser: Optional[Browser] = None,
    ):
        """
        :param headless: 是否无头模式
        :param cookies_file: 登录 cookie 持久化文件路径；存在则自动加载
        :param browser: 可选，复用外部已启动的 Browser 实例
        """
        self.headless = headless
        self.cookies_file = cookies_file
        self._external_browser = browser
        self._owns_playwright = False
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None

    def __enter__(self) -> "ReaderAPI":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def start(self):
        if self._external_browser is not None:
            self._browser = self._external_browser
            self._context = self._browser.new_context()
        else:
            self._owns_playwright = True
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=self.headless)
            self._context = self._browser.new_context()

        # 加载已保存的登录 cookie
        if self.cookies_file and os.path.exists(self.cookies_file):
            with open(self.cookies_file, "r", encoding="utf-8") as f:
                cookies = json.load(f)
            self._context.add_cookies(cookies)
            print(f"[reader_api] 已加载登录 cookie: {self.cookies_file}")

        self._page = self._context.new_page()
        # 导航到任意阅读页让 SDK 加载
        self._page.goto(DEFAULT_WARMUP_URL, wait_until="domcontentloaded")
        _wait_sdk_ready(self._page)
        return self

    def close(self):
        try:
            if self._page:
                self._page.close()
            if self._context:
                self._context.close()
        finally:
            if self._external_browser is None and self._browser:
                self._browser.close()
            if self._owns_playwright and self._playwright:
                self._playwright.stop()

    def save_cookies(self, path: Optional[str] = None):
        """保存当前 context 的 cookie 以便后续 headless 复用登录态。"""
        target = path or self.cookies_file
        if not target:
            raise ValueError("未指定 cookie 保存路径")
        cookies = self._context.cookies()
        with open(target, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
        print(f"[reader_api] 已保存 cookie 到 {target}")

    def fetch_chapter(self, item_id: str) -> Dict[str, Any]:
        """获取单章正文（JSON）。"""
        js = f"""
        async () => {{
            const resp = await fetch("{READER_FULL_API}?itemId={item_id}");
            return await resp.json();
        }}
        """
        return self._page.evaluate(js)

    def fetch_directory(self, book_id: str) -> Dict[str, Any]:
        """获取整本书的章节目录（含 itemId 列表）。"""
        js = f"""
        async () => {{
            const resp = await fetch("{BOOK_DIR_API}?bookId={book_id}");
            return await resp.json();
        }}
        """
        return self._page.evaluate(js)

    def search(self, keyword: str, limit: int = 10) -> List[Dict[str, Any]]:
        """通过浏览器内调用搜索接口（规避环境指纹风控）。"""
        js = f"""
        async () => {{
            const url = "{SEARCH_API}?filter=127,127,127,127"
                + "&page_count=" + "{limit}"
                + "&page_index=0&query_type=0"
                + "&query_word=" + encodeURIComponent("{keyword}");
            const resp = await fetch(url);
            if (!resp.ok || resp.status === 0) return {{ code: -1, body: "" }};
            const text = await resp.text();
            if (!text) return {{ code: -1, body: "" }};
            return JSON.parse(text);
        }}
        """
        data = self._page.evaluate(js)
        if data.get("code") == -1:
            raise RuntimeError("浏览器内搜索也返回空 body，可能页面 SDK 未就绪")
        return data.get("data", {}).get("search_book_data_list", [])


def decode_content(html_content: str, charmap: Dict[int, str]) -> str:
    """
    解密章节 HTML 正文为纯文本。
    HTML 形如 <p>...&#xe924;...</p>，其中 &#xe924; 是 Unicode 私有区编码，
    通过 charmap 映射回真实字符。
    """
    import re
    paragraphs = re.findall(r"<p>(.*?)</p>", html_content, re.DOTALL)
    result = []
    for p in paragraphs:
        # 先把 HTML 实体 &#xxxxx; 转成字符
        def _entity_to_char(m):
            return chr(int(m.group(1)))
        decoded_html = re.sub(r"&#(\d+);", _entity_to_char, p)
        # 再做字体映射
        decoded = "".join(charmap.get(ord(ch), ch) for ch in decoded_html)
        result.append(decoded)
    return "\n".join(result)


def load_charmap(charmap_file: str) -> Dict[int, str]:
    """加载 charmap_dic.txt 为 {unicode_int: 真实字符} 字典。"""
    import ast
    with open(charmap_file, "r", encoding="utf-8") as f:
        raw = ast.literal_eval(f.read().strip())
    return {int(k.replace(".jpg", "")): v for k, v in raw.items()}


if __name__ == "__main__":
    # 简单自测：抓取单章并解码
    import argparse

    _default_charmap = os.path.join(os.path.dirname(__file__), "..", "output", "charmap_dic.txt")

    parser = argparse.ArgumentParser(description="番茄小说 reader API 抓取")
    parser.add_argument("item_id", help="章节 itemId")
    parser.add_argument("-c", "--charmap", default=_default_charmap,
                        help="字符映射字典路径")
    parser.add_argument("-o", "--output", default=None, help="输出文件路径")
    parser.add_argument("--headed", action="store_true", help="显示浏览器窗口（调试用）")
    args = parser.parse_args()

    charmap = load_charmap(args.charmap)

    with ReaderAPI(headless=not args.headed) as api:
        data = api.fetch_chapter(args.item_id)

    print(f"接口返回 code={data.get('code')}, message={data.get('message')}")
    chapter = data.get("data", {}).get("chapterData", {})
    title = chapter.get("title", "")
    content_html = chapter.get("content", "")
    print(f"章节标题: {title}")

    decoded = decode_content(content_html, charmap)
    print(decoded[:500] + ("..." if len(decoded) > 500 else ""))

    out_path = args.output
    if out_path is None:
        os.makedirs("../output", exist_ok=True)
        out_path = f"../output/{args.item_id}.txt"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(f"{title}\n\n{decoded}")
    print(f"\n[已保存到] {out_path}")
