"""
整本小说批量爬虫：搜索 → 获取目录 → 逐章抓取 → 拼接保存为 txt。

基于 reader_api 的 Playwright 方案，规避 a_bogus/msToken 签名问题。

用法:
    python book_spider.py "惊鸿"
    python book_spider.py --book-id 6883748331202284558
    python book_spider.py "惊鸿" --max-chapters 20 --cookies login.json
"""
import argparse
import os
import re
import sys
import time
from typing import Optional

import requests
from urllib.parse import quote

from reader_api import ReaderAPI, load_charmap, decode_content, SEARCH_API


DEFAULT_CHARMAP = os.path.join(os.path.dirname(__file__), "..", "output", "charmap_dic.txt")
DEFAULT_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "output")


def search_novel(novel_name: str, limit: int = 5) -> list:
    """
    搜索小说，返回候选列表。

    注意：该接口在频繁请求或环境指纹不匹配时会返回 HTTP 200 + 空 body
    （参见 Issue #3 的分析）。此时建议改用 Playwright 高级方案。
    """
    headers = {
        "accept": "application/json, text/plain, */*",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
        "referer": f"https://fanqienovel.com/search/{quote(novel_name)}",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    }
    params = {
        "filter": "127,127,127,127",
        "page_count": str(limit),
        "page_index": "0",
        "query_type": "0",
        "query_word": novel_name,
    }
    resp = requests.get(SEARCH_API, headers=headers, params=params, timeout=10)
    resp.raise_for_status()
    if not resp.text:
        raise RuntimeError(
            "搜索接口返回空 body —— 可能触发了风控（参见 Issue #3）。\n"
            "建议改用 Playwright 方案：python src/book_spider.py --book-id <id>"
        )
    data = resp.json()
    return data.get("data", {}).get("search_book_data_list", [])


def _safe_filename(name: str) -> str:
    """把书名转为文件系统安全的字符串。"""
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "untitled"


def crawl_book(
    book_id: str,
    charmap_file: str = DEFAULT_CHARMAP,
    output_dir: str = DEFAULT_OUTPUT_DIR,
    max_chapters: Optional[int] = None,
    cookies_file: Optional[str] = None,
    delay_s: float = 1.0,
    headless: bool = True,
) -> str:
    """
    抓取整本小说并保存为 txt。
    :return: 输出文件路径
    """
    charmap = load_charmap(charmap_file)
    os.makedirs(output_dir, exist_ok=True)

    with ReaderAPI(headless=headless, cookies_file=cookies_file) as api:
        # 1. 获取目录
        print(f"[book_spider] 获取目录: book_id={book_id}")
        dir_data = api.fetch_directory(book_id)
        if dir_data.get("code") != 0:
            raise RuntimeError(f"获取目录失败: {dir_data.get('message')}")

        # 目录结构: data.chapterListWithVolume 是 [[{itemId, title, ...}, ...], ...] 嵌套列表
        # 备选: data.allItemIds 是 ["itemId1", "itemId2", ...] 字符串列表（无标题）
        all_chapters = []
        root = dir_data.get("data", {})
        cvv = root.get("chapterListWithVolume")
        if cvv and isinstance(cvv, list) and cvv and isinstance(cvv[0], list):
            # 新版嵌套结构
            for vol in cvv:
                for ch in vol:
                    all_chapters.append((str(ch["itemId"]), ch.get("title", "")))
        elif cvv and isinstance(cvv, list) and cvv and isinstance(cvv[0], dict):
            # 旧版扁平结构
            for ch in cvv:
                all_chapters.append((str(ch["itemId"]), ch.get("title", "")))
        elif "allItemIds" in root:
            # 退化方案：只有 itemId 无标题
            for item_id in root["allItemIds"]:
                all_chapters.append((str(item_id), ""))
        else:
            raise RuntimeError(f"未知目录结构: {list(root.keys())}")

        if max_chapters:
            all_chapters = all_chapters[:max_chapters]

        print(f"[book_spider] 共 {len(all_chapters)} 章，开始抓取")

        # 2. 逐章抓取
        book_lines = []
        for i, (item_id, title) in enumerate(all_chapters, 1):
            try:
                ch_data = api.fetch_chapter(item_id)
                chapter = ch_data.get("data", {}).get("chapterData", {})
                content_html = chapter.get("content", "")
                decoded = decode_content(content_html, charmap)
                book_lines.append(f"{title}\n\n{decoded}")
                print(f"  [{i}/{len(all_chapters)}] {title}  ({len(decoded)} 字)")
            except Exception as e:
                book_lines.append(f"{title}\n\n[抓取失败: {e}]")
                print(f"  [{i}/{len(all_chapters)}] {title}  失败: {e}")

            if delay_s and i < len(all_chapters):
                time.sleep(delay_s)

    # 3. 保存
    out_path = os.path.join(output_dir, f"{book_id}.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(book_lines))
    print(f"\n[book_spider] 全书已保存到 {out_path}")
    return out_path


def main():
    parser = argparse.ArgumentParser(description="番茄小说整本爬虫（Playwright 方案）")
    parser.add_argument("keyword", nargs="?", help="小说名搜索关键词")
    parser.add_argument("--book-id", help="直接指定 book_id，跳过搜索")
    parser.add_argument("-c", "--charmap", default=DEFAULT_CHARMAP,
                        help=f"字符映射字典路径（默认：{DEFAULT_CHARMAP}）")
    parser.add_argument("-o", "--output-dir", default=DEFAULT_OUTPUT_DIR,
                        help=f"输出目录（默认：{DEFAULT_OUTPUT_DIR}）")
    parser.add_argument("--max-chapters", type=int, default=None,
                        help="最多抓取章节数（调试用，不填则抓全书）")
    parser.add_argument("--cookies", default=None, help="登录 cookie 文件路径")
    parser.add_argument("--delay", type=float, default=1.0, help="每章间隔秒数")
    parser.add_argument("--headed", action="store_true", help="显示浏览器窗口")
    args = parser.parse_args()

    if not args.book_id and not args.keyword:
        parser.error("必须提供 keyword 或 --book-id")

    # 通过关键词定位 book_id
    book_id = args.book_id
    if not book_id:
        print(f"[search] 搜索: {args.keyword}")
        candidates = search_novel(args.keyword, limit=5)
        if not candidates:
            print("未搜索到任何结果")
            sys.exit(1)

        print(f"\n找到 {len(candidates)} 个候选:")
        for i, b in enumerate(candidates, 1):
            print(f"  [{i}] 《{b.get('book_name')}》 "
                  f"作者: {b.get('author')}  "
                  f"book_id: {b.get('book_id')}  "
                  f"字数: {b.get('word_count')}")

        if len(candidates) == 1:
            book_id = candidates[0]["book_id"]
            print(f"\n仅 1 个结果，自动选择: {book_id}")
        else:
            choice = input("\n请输入序号选择 (回车=第1个): ").strip()
            idx = int(choice) - 1 if choice else 0
            book_id = candidates[idx]["book_id"]

    print(f"\n[start] book_id={book_id}")
    crawl_book(
        book_id=book_id,
        charmap_file=args.charmap,
        output_dir=args.output_dir,
        max_chapters=args.max_chapters,
        cookies_file=args.cookies,
        delay_s=args.delay,
        headless=not args.headed,
    )


if __name__ == "__main__":
    main()
