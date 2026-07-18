"""
番茄小说搜索接口示例（重构版）。

修复了原版两个问题：
1. 中文 referer 触发 latin-1 编码异常
2. msToken/a_bogus 签名问题 —— 实测搜索接口在合法 UA + 编码后的 referer 下
   不强制校验签名，可直接返回结果

可与 reader_api / book_spider 联动：搜索 → 选书 → 抓取整本。
"""
import argparse
import sys
from urllib.parse import quote

import requests

from book_spider import search_novel, crawl_book


def do_search(keyword: str, limit: int = 10):
    """执行搜索并打印结果。"""
    print(f"[search] 关键词: {keyword}")
    try:
        results = search_novel(keyword, limit=limit)
    except RuntimeError as e:
        print(f"搜索失败：{e}")
        return []
    if not results:
        print("未搜索到结果")
        return []
    print(f"\n找到 {len(results)} 个结果:")
    for i, b in enumerate(results, 1):
        print(f"  [{i}] 《{b.get('book_name')}》  "
              f"作者: {b.get('author')}  "
              f"分类: {b.get('category', '')[:40]}  "
              f"book_id: {b.get('book_id')}")
    return results


def main():
    parser = argparse.ArgumentParser(description="番茄小说搜索接口示例")
    parser.add_argument("keyword", nargs="?", default="惊鸿",
                        help="搜索关键词（默认：惊鸿）")
    parser.add_argument("--limit", type=int, default=10, help="返回结果数（默认 10）")
    parser.add_argument("--crawl", type=int, default=None, metavar="N",
                        help="搜索后直接抓取第 N 个结果的整本（N 从 1 开始）")
    parser.add_argument("--max-chapters", type=int, default=None,
                        help="配合 --crawl：最多抓取章节数")
    args = parser.parse_args()

    results = do_search(args.keyword, limit=args.limit)
    if not results:
        sys.exit(1)

    if args.crawl:
        idx = args.crawl - 1
        if not (0 <= idx < len(results)):
            print(f"无效序号: {args.crawl}，应在 1~{len(results)}")
            sys.exit(2)
        book = results[idx]
        print(f"\n[crawl] 开始抓取《{book['book_name']}》 (book_id={book['book_id']})")
        crawl_book(
            book_id=book["book_id"],
            max_chapters=args.max_chapters,
        )


if __name__ == "__main__":
    main()
