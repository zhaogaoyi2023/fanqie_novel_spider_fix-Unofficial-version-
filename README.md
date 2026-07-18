# 番茄小说爬虫

> **项目来源声明**：本项目基于开源项目 [fanqie_novel_spider](https://github.com/huixiaheyu/fanqie_novel_spider) 改进而来，在原项目基础上进行了以下重要改进：
> - 新增 Playwright 高级方案（`reader_api.py` + `book_spider.py`），绕过 `a_bogus`/`msToken` 签名限制，支持整本爬取
> - 新增登录态持久化功能（`login.py`），支持获取需要登录的章节内容
> - 修复中文 referer 编码异常问题
> - 改进路径处理逻辑，支持从项目根目录直接运行
> - 优化代码结构和错误处理

## 1. 简介

番茄小说页面含有大量小说资源，本项目是一个爬虫，用于爬取番茄小说网站上的小说资源。

番茄小说采用了 **WOFF 字体反爬** + **接口签名（a_bogus / msToken）** 双重反爬：
- 正文 HTML 中字符使用自定义字体渲染，直接抓取得到乱码
- 接口请求需要 a_bogus + msToken 签名，签名由页面内 SDK 生成，本地无法计算

本项目提供两套互补方案：
- **轻量方案（`main.py`）**：直接抓取阅读页 HTML + 字体字典解码，单章可用
- **高级方案（`src/reader_api.py` + `src/book_spider.py`）**：Playwright 浏览器内调用 API，自动签名，支持整本爬取

### 2. 项目结构

```plaintext
fanqie_novel_spider/
├─data
│      dc027189e0ba4cd.woff2          # 番茄反爬字体
│      dc027189e0ba4cd-500.woff2
│      dc027189e0ba4cd-700.woff2
│      fontcreator15alpha1汉化版x64.exe
├─output
│  │  charmap_dic.txt                # 字符映射字典（已生成，可直接使用）
│  └─wait_for_identify_images        # 字形图片
├─src
│      reader_api.py                 # 【新】Playwright reader API 封装
│      book_spider.py                # 【新】整本小说批量爬虫
│      login.py                      # 【新】登录态持久化
│      page_spider.py                # 搜索接口示例
│      jpg_to_dic.py                 # OCR 识别 + 人工校对 → 字典
│      UI.py                         # 人工校对用的 Tkinter 弹窗
│      woff_to_jpg.py                # WOFF 字体 → 字形图片
├─ main.py                           # 【轻量方案】单章正文抓取与解码
├─ requirements.txt
└─ README.md
```

### 3. 使用方法

#### 3.1 整本小说爬取（推荐，高级方案）

```shell
# 通过关键词搜索并抓取第 1 个结果
python src/book_spider.py "惊鸿"

# 直接指定 book_id
python src/book_spider.py --book-id 6883748331202284558

# 调试时只抓前 5 章
python src/book_spider.py "惊鸿" --max-chapters 5

# 已登录用户抓取完整内容（需先用 login.py 保存 cookie）
python src/book_spider.py "惊鸿" --cookies login_cookies.json
```

未登录状态下默认可获取前 ~10 章完整内容，后续章节为预览。如需全书：

```shell
# 1. 打开可见浏览器手动登录（首次）
python src/login.py

# 2. 后续抓取时注入 cookie
python src/book_spider.py "惊鸿" --cookies login_cookies.json
```

#### 3.2 单章正文快速抓取（轻量方案，无需 Playwright）

```shell
# 使用默认示例 URL，结果保存到 output/<chapter_id>.txt
python main.py

# 指定章节 URL
python main.py https://fanqienovel.com/reader/7076047336530510370

# 指定输出路径
python main.py -o /path/to/chapter.txt
```

#### 3.3 仅搜索小说（不下载）

```shell
python src/page_spider.py "惊鸿"
python src/page_spider.py "惊鸿" --crawl 1   # 搜索后直接抓第 1 个结果
```

#### 3.4 重新生成字符映射字典（仅当番茄更换字体时需要）

需要桌面环境（Tkinter）以弹出人工校对窗口：
1. `python src/woff_to_jpg.py` — 将 `data/*.woff2` 渲染为字形图片
2. `python src/jpg_to_dic.py` — OCR 识别 + 人工校对，写入 `output/charmap_dic.txt`

### 4. 依赖安装

```shell
# 兼容 Python 3.8 ~ 3.14（推荐 3.10+）
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 使用高级方案还需下载浏览器二进制（约 300MB，仅首次）
playwright install chromium
```

> 备注：
> - `ddddocr` 1.5.x 旧版本要求 Python<3.13，3.13+ 会自动安装 1.6.x（API 兼容）
> - `brotli` 是解析 woff2 字体的必需依赖
> - `playwright` 是高级方案的必需依赖，轻量方案（`main.py`）可不安装

### 5. 方案对比

| 维度 | 轻量方案 (main.py) | 高级方案 (book_spider.py) |
|---|---|---|
| 依赖 | requests + lxml | + Playwright + Chromium |
| 签名处理 | 不涉及（直接抓 HTML） | 浏览器内自动签名 |
| 抓取范围 | 单章 | 整本 |
| 登录态 | 不支持 | 支持（cookie 持久化） |
| 抗风控 | 较弱 | 强（真实浏览器） |
| 适用场景 | 快速验证、单章获取 | 完整爬取整本小说 |

### 6. 原理说明

#### 6.1 接口签名机制
番茄 API 的 `a_bogus` 和 `msToken` 由页面内 SDK 生成：
- `msToken`：服务端生成，通过响应头 `x-ms-token` 返回，~148 字符 Base64
- `a_bogus`：客户端 SDK 生成，~55 字符 Base64 变体，不同 itemId 不同、不可复用
- SDK 加载 8 个 CDN 脚本后初始化 JSVMP 字节码虚拟机，自动拦截 XHR 追加签名

详见 [Issue #3](https://github.com/huixiaheyu/fanqie_novel_spider/issues/3) 的分析。

高级方案的核心思路：在 Playwright 打开的页面里调用 `fetch()`，让已加载的 SDK 自动追加签名，无需本地实现签名算法。

#### 6.2 字体反爬
正文中乱码字符（如 `&#xe924;`）是 Unicode 私有区编码，通过 `charmap_dic.txt`（约 370 条映射）做替换即可还原。

### 7. 未来计划
1. 实现 msToken/a_bogus 签名本地生成（摆脱 Playwright 依赖）
2. 增量更新（仅抓新书章节）
3. ...

### 8. 注意事项
1. 本项目仅用于学习交流，禁止用于商业用途。
2. 请遵守法律法规，不要爬取违法资源。
3. 请勿频繁爬取，以免对服务器造成压力。
4. OCR + 人工校对流程（`jpg_to_dic.py`）需要桌面环境（Tkinter）支持。
5. 高级方案首次运行会下载约 300MB Chromium 浏览器二进制。
