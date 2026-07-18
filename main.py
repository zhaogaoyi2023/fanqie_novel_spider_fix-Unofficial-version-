"""
轻量级单章爬虫（后备方案）。

直接抓取阅读页 HTML + 字体字典解码，无需 Playwright。
优点：依赖少、启动快；缺点：易被风控（参见 Issue #3）。

如需可靠抓取或整本爬取，请使用 src/book_spider.py（Playwright 方案）。
"""
import os
import sys
import argparse
import requests
from lxml import etree
import ast

# 默认示例 URL
DEFAULT_URL = "https://fanqienovel.com/reader/7076047336530510370"
DEFAULT_CHARMAP = os.path.join(os.path.dirname(__file__), "output", "charmap_dic.txt")
DEFAULT_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")


def spider(url, charmap_dic):
    headers = {
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
        "accept-language": "zh-CN,zh;q=0.9,en;q=0.8",
        "cache-control": "max-age=0",
        "priority": "u=0, i",
        "referer": "https://shimo.im/",
        "sec-ch-ua": "\"Google Chrome\";v=\"131\", \"Chromium\";v=\"131\", \"Not_A Brand\";v=\"24\"",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "\"Windows\"",
        "sec-fetch-dest": "document",
        "sec-fetch-mode": "navigate",
        "sec-fetch-site": "cross-site",
        "sec-fetch-user": "?1",
        "upgrade-insecure-requests": "1",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    }

    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    et = etree.HTML(response.text)
    p_elements = et.xpath('//div[@class="muye-reader-content noselect"]//p')
    article = "\n".join([p.text for p in p_elements if p.text])

    # 加载字符映射字典
    with open(charmap_dic, "r", encoding="utf-8") as f:
        content = f.read().strip()
        dic = ast.literal_eval(content)  # 解析为字典

    right_article = ""
    for letter in article:
        key = str(ord(letter)) + ".jpg"
        if key in dic:
            right_article += dic[key].strip()
        else:
            right_article += letter
    return right_article


def main():
    parser = argparse.ArgumentParser(description="番茄小说单章正文爬取与解码")
    parser.add_argument("url", nargs="?", default=DEFAULT_URL,
                        help=f"小说章节 URL（默认：{DEFAULT_URL}）")
    parser.add_argument("-c", "--charmap", default=DEFAULT_CHARMAP,
                        help=f"字符映射字典路径（默认：{DEFAULT_CHARMAP}）")
    parser.add_argument("-o", "--output", default=None,
                        help="解码结果保存路径（不填则仅打印，保存到 output 目录）")
    args = parser.parse_args()

    if not os.path.exists(args.charmap):
        print(f"错误：找不到字符映射字典文件 {args.charmap}")
        print("请先运行 src/woff_to_jpg.py 和 src/jpg_to_dic.py 生成字典")
        sys.exit(1)

    try:
        result = spider(args.url, args.charmap)
    except requests.RequestException as e:
        print(f"请求失败：{e}")
        sys.exit(2)

    print(result)

    # 保存结果到文件
    out_path = args.output
    if out_path is None:
        os.makedirs(DEFAULT_OUTPUT_DIR, exist_ok=True)
        # 从 URL 末段提取文件名
        chapter_id = args.url.rstrip("/").rsplit("/", 1)[-1]
        out_path = os.path.join(DEFAULT_OUTPUT_DIR, f"{chapter_id}.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(result)
    print(f"\n[已保存到] {out_path}")


if __name__ == '__main__':
    main()
