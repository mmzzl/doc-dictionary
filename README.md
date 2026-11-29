# 文档字典（Doc Dictionary）

一个「输入关键词即可查询」的通用文档字典系统：FastAPI 后端负责把任意文档站或本地文件切成词条、建立关键词 + 语义双路索引；uniapp 前端提供查询、详情、书籍管理界面。**Gin 中文文档已作为第一本书导入（334 条词条），开箱即用。**

## 核心特性

- **通用导入**：填一个文档站 URL 自动 BFS 抓取同目录全部页面（适配 Starlight / Docusaurus，如 gin 文档站）；也可上传本地 `.md` / `.txt` 按标题切词条。
- **三种检索模式**：关键词匹配（零依赖、最快）、向量语义检索（理解自然语言提问）、混合检索（RRF 融合，推荐）。
- **可调混合权重**：`alpha` 滑块控制关键词 / 语义占比。
- **CrossEncoder 精排**：可选 `bge-reranker-base` 对候选 Top-N 二次排序，精度更高。
- **FAISS 加速**：向量检索走 FAISS，未安装时自动回退 numpy，条目上万后优势明显。
- **优雅降级**：不装任何 AI 依赖也能用关键词查询；语义相关功能按需启用，不拖慢服务启动。
- **跨平台前端**：uniapp 一套代码可发行 H5 / 微信小程序 / App。

## 目录结构

```
doc-dictionary/
├── README.md                  # 本文档
├── backend/                   # FastAPI 后端
│   ├── app.py                 # API 入口（所有接口）
│   ├── crawler.py             # 通用抓取器 + 词条切分
│   ├── search.py              # 关键词检索（n-gram + 字段加权）
│   ├── vector.py              # 向量索引（embedding + FAISS）
│   ├── reranker.py            # CrossEncoder 二次精排
│   ├── database.py            # SQLite 存储层
│   ├── import_gin.py          # gin 文档一键导入脚本
│   ├── start.sh               # Ubuntu 一键启动脚本
│   ├── requirements.txt       # Python 依赖
│   ├── README-vector.md       # 向量模块补充说明
│   └── data/
│       ├── dictionary.db      # 词库（已内置 gin 文档）
│       ├── vectors.npy        # 词条向量矩阵（334×512）
│       ├── vectors.faiss      # FAISS 索引
│       └── vector_ids.json    # 向量对应的词条 ID
├── frontend/                  # uniapp 前端
│   ├── api.js                 # 后端地址与所有 API 封装
│   ├── pages/search/          # 查询页（模式切换、权重滑块、精排开关）
│   ├── pages/detail/          # 词条详情
│   └── pages/books/           # 书籍管理 / 导入 / 后端地址配置
└── deploy/
    └── ubuntu-supervisor.conf # supervisor 进程守护配置
```

---

## 一、Ubuntu 部署（推荐）

以下假设项目放在 `/home/ubuntu/doc-dictionary`，按实际路径替换即可。

### 1. 系统依赖

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
```

### 2. 启动后端

```bash
cd /home/ubuntu/doc-dictionary/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

立即前台启动验证：

```bash
uvicorn app:app --host 0.0.0.0 --port 8000
```

浏览器打开 `http://服务器IP:8000/docs` 应看到 Swagger 接口文档；根路径 `http://服务器IP:8000/` 返回服务信息。确认无误后 `Ctrl+C` 退出，改用 supervisor 常驻。

> 也可直接执行 `bash start.sh`，它会建 venv、装依赖并前台启动服务。

### 3. 构建向量索引（启用语义搜索时必须，只需一次）

```bash
cd /home/ubuntu/doc-dictionary/backend
source .venv/bin/activate

# 国内服务器建议先设置 HuggingFace 镜像，否则模型下载很慢
export HF_ENDPOINT=https://hf-mirror.com

python vector.py --build          # 下载 ~130MB embedding 模型并编码全部词条
```

构建完成后 `data/` 下会生成 / 更新 `vectors.npy`、`vectors.faiss`、`vector_ids.json`。

精排模型（可选，约 1.1GB，首次用到才下载）可提前预热：

```bash
export HF_ENDPOINT=https://hf-mirror.com
python -c "import reranker; reranker._get_model()"
```

检查状态：

```bash
curl http://127.0.0.1:8000/api/vector/status
# {"available":true,"index_exists":true,"faiss_available":true,"faiss_index_exists":true,...}
```

### 4. supervisor 开机自启

```bash
sudo apt install -y supervisor
sudo cp /home/ubuntu/doc-dictionary/deploy/ubuntu-supervisor.conf /etc/supervisor/conf.d/dict.conf
# 按实际路径/用户名编辑 dict.conf 中的 command、directory、user

sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl status doc-dictionary
```

日志位置：`/var/log/doc-dictionary.out.log`、`/var/log/doc-dictionary.err.log`。

### 5. 前端配置与发行

用 HBuilderX 打开 `frontend/` 目录：

1. 先确认后端地址：运行后进入「书籍」页，在最下方「后端地址」填入 `http://服务器IP:8000`，点「保存地址」（保存在本地，App 重启后仍生效）。
   - 或直接改 `frontend/api.js` 第 3 行的 `BASE` 常量。
2. 发行：
   - **H5**：发行 → 网站 H5，把生成的静态文件放到 Nginx 即可；
   - **微信小程序 / App**：按 HBuilderX 对应流程发行。App 需在 manifest 中配置网络权限；H5 部署时若前后端不同域，后端 CORS 已配置为允许所有来源。

> 手机端与服务器需网络互通（同一局域网或公网），`127.0.0.1` 只在本机有效。

---

## 二、Windows 本地开发

```bash
cd D:/work/doc-dictionary/backend
pip install -r requirements.txt
python vector.py --build          # 可选，启用语义搜索
uvicorn app:app --host 127.0.0.1 --port 8000
```

前端用 HBuilderX 打开 `frontend/`，运行到浏览器时后端地址保持默认 `http://127.0.0.1:8000` 即可。

---

## 三、使用说明

### 1. 查询词条

打开前端首页，输入关键词（如 `中间件`、`binding`），点「查询」。结果卡片显示标题、来源书籍和高亮片段，点击可看全文。

搜索页顶部功能：

| 控件 | 作用 |
|---|---|
| 模式按钮 | 关键词 / 语义 / 混合（混合为推荐模式，需先构建向量索引） |
| 权重滑块 | 仅混合模式显示；0 = 全关键词，1 = 全语义 |
| 精排开关 | 开启后用 CrossEncoder 对结果二次排序（首次较慢） |
| 书籍筛选 | 可只看某一本书的结果 |
| 搜索历史 | 本地保存最近查询，点击可复用 |

实测例子：查询「限制上传文件的大小」（词条原文标题是「限制上传大小」，字面并不完全匹配）——关键词、语义、混合三种模式都能把「限制上传大小」排在第一。

### 2. 导入新书

进入「书籍」页：

- **从文档站导入**：填入入口 URL（可选书名），点「导入网址」。抓取器会 BFS 抓取同前缀页面，按 `<main>` / `<h1>` / `<h2>` 切成词条。
- **从本地文件导入**：点「选择文件导入」，选 `.md` / `.txt`，按 `#` 标题层级切词条。
- **删除书籍**：点对应书籍的「删除」，会连同其全部词条一起删除。

> 导入新书后，若启用了语义搜索，需重建索引（见下方维护）。

### 3. 三种检索模式怎么选

| 模式 | 原理 | 依赖 | 适用场景 |
|---|---|---|---|
| `keyword` | 字符 n-gram 覆盖度 + 字段权重打分 | 无 | 精确术语、API 名称、最快响应 |
| `semantic` | bge-small-zh 向量 + 余弦相似度 | embedding 模型 | 自然语言提问、「这个是干嘛的」类查询 |
| `hybrid` | 两路结果 RRF 融合 | embedding 模型 | 日常推荐，兼顾精确与语义 |

`alpha` 只影响混合模式：觉得语义结果太发散就调低（如 0.3），想放宽匹配就调高（如 0.7）。

---

## 四、API 参考

FastAPI 自动生成交互式文档：`http://服务器IP:8000/docs`

| 方法 | 路径 | 说明 | 主要参数 |
|---|---|---|---|
| GET | `/` | 服务信息 | — |
| GET | `/api/books` | 书籍列表（含词条数） | — |
| POST | `/api/import/url` | 从文档站导入 | JSON：`url`, `name`, `description`, `max_pages`(默认200), `prefix`, `replace`(默认true) |
| POST | `/api/import/file` | 上传 md/txt 导入 | multipart：`file`, `name`, `description`, `replace` |
| GET | `/api/entry/{id}` | 词条详情 | 路径参数 `id` |
| DELETE | `/api/books/{id}` | 删除书籍及词条 | 路径参数 `id` |
| GET | `/api/suggest` | 标题联想 | `prefix`, `limit`(默认10) |
| GET | `/api/search` | 词条查询 | `q`(必填), `book_id`, `limit`(≤100), `mode`, `alpha`(0~1), `rerank` |
| GET | `/api/vector/status` | 向量模块状态 | — |
| POST | `/api/vector/build` | 构建/重建索引 | `force`(bool，强制重编码) |

查询示例：

```bash
curl "http://127.0.0.1:8000/api/search?q=中间件&mode=hybrid&limit=5"

curl "http://127.0.0.1:8000/api/search?q=限制上传文件的大小&mode=hybrid&alpha=0.3&rerank=true"
```

导入网址示例：

```bash
curl -X POST "http://127.0.0.1:8000/api/import/url" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://gin-gonic.com/zh-cn/docs/","name":"Gin 中文文档","max_pages":200}'
```

---

## 五、维护与排错

### 导入新书后重建向量索引

```bash
cd backend && source .venv/bin/activate
python vector.py --build --force
# 或调 API：curl -X POST "http://127.0.0.1:8000/api/vector/build?force=true"
```

不重建的话，新书只能被关键词模式检索到，语义模式仍用旧索引。

### 模型下载慢

国内服务器设置镜像：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

### 性能说明

- 关键词模式零模型开销，毫秒级。
- 语义模式首次查询才加载 embedding 模型（~130MB），之后常驻内存。
- 精排首次查询还要加载 1.1GB 的 reranker 模型，在老 CPU 上可能要 1~2 分钟；模型常驻后单次精排约 1~2 秒。建议服务器内存 4GB 以上。
- 词条数上万后建议确认 FAISS 已启用（`/api/vector/status` 中 `faiss_available` 为 true）。

### 降级行为

- 未装 `sentence-transformers` 或未构建索引：关键词查询完全正常；切到语义 / 混合模式时前端提示「语义索引未就绪」，API 返回 503。
- 精排模型缺失或加载失败：自动退回原排序，不阻断查询（响应中 `reranked` 为 false）。
- 未装 `faiss-cpu`：向量检索自动回退 numpy 矩阵乘法，结果一致，只是大词库时稍慢。

### 常见问题

| 现象 | 排查 |
|---|---|
| 前端提示「后端未连接」 | 确认地址是 `http://IP:8000` 而非 `127.0.0.1`（手机端）；确认 8000 端口已开放 |
| 上传文件报 400 | 只支持 `.md` / `.txt` / `.markdown` |
| 导入后词条数为 0 | 该站结构可能不是 `<main>` + 标题分节，需调整 `crawler.py` 的 `html_to_entries` |
| 语义结果里有「另请参阅」等噪声 | 已内置 `NOISE_TITLES` 过滤（见 `crawler.py`），可继续补充 |

---

## 六、已内置数据

《Gin 中文文档》：从 `https://gin-gonic.com/zh-cn/docs/` 抓取切分，**334 条词条**，已建好向量索引。原始抓取 388 条，其中 54 条为「另请参阅 / 本节内容」类导航占位词条，已过滤。

验证过的查询：`中间件` → 中间件的工作原理 / 使用中间件；`binding` → 模型绑定和验证；`文件上传` → 文件上传 / 如何处理文件上传？

---

## 七、技术栈

- 后端：FastAPI + SQLite + httpx + BeautifulSoup4 + sentence-transformers + FAISS
- 前端：uniapp（Vue 3，H5 / 小程序 / App 条件编译）
- 检索：字符 n-gram 加权打分 + bge-small-zh-v1.5 向量 + bge-reranker-base 精排
