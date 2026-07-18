"""
登录态持久化：打开可见浏览器让用户手动登录番茄小说，
保存 cookie 后供 headless 模式复用。

用法:
    python login.py                  # 保存到 ./login_cookies.json
    python login.py -o my_cookies.json
"""
import argparse
import json
import os

from playwright.sync_api import sync_playwright


WARMUP_URL = "https://fanqienovel.com/reader/7597808430463582782"


def save_login_cookies(output_path: str, headless: bool = False):
    """打开浏览器供用户登录，登录后保存 cookie。"""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context()
        page = context.new_page()
        page.goto(WARMUP_URL, wait_until="domcontentloaded")

        print("=" * 60)
        print("浏览器已打开，请在窗口中完成番茄小说登录")
        print("(扫描二维码或手机号登录任一方式均可)")
        print("登录完成后回到此终端按 Enter 继续...")
        print("=" * 60)
        input()

        cookies = context.cookies()
        if not cookies:
            print("警告：未获取到任何 cookie，请确认已登录")

        abs_path = os.path.abspath(output_path)
        with open(abs_path, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)
        print(f"\n[已保存] {abs_path}  (共 {len(cookies)} 条 cookie)")
        print(f"后续使用 book_spider.py --cookies {abs_path} 即可获取全书")

        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="番茄小说登录态持久化")
    parser.add_argument("-o", "--output", default="login_cookies.json",
                        help="cookie 保存路径（默认：./login_cookies.json）")
    args = parser.parse_args()
    save_login_cookies(args.output)
