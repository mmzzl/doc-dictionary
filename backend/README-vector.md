# 向量语义搜索使用说明

> 本文件内容已整合进项目根目录的 `README.md`（含完整部署、使用、API 与排错说明）。此处保留作为向量模块的补充说明，两者如有出入以根目录 README 为准。

## 原理

使用 `BAAI/bge-small-zh-v1.5` 中文embedding模型（512维，约130MB，纯CPU可运行），
把每个词条编码为向量存到 `data/vectors.npy`。查询时把问题也编码成向量，
用余弦相似度找最相关的词条。相比关键词匹配，能理解语义——比如查"怎么给请求加上身份验证"，
即使词条里写的是"中间件"，语义搜索也能找到。

## 首次启用（Ubuntu 服务器）

```bash
cd backend
source .venv/bin/activate
pip install -r requirements.txt          # 含 sentence-transformers
python vector.py --build                 # 下载模型 + 构建索引（只需一次）
```

构建完成后会生成：
- `data/vectors.npy` — 词条向量矩阵
- `data/vector_ids.json` — 向量对应的词条 ID

## 维护

导入新书后需要重建索引（`--force` 强制重编码）：
```bash
python vector.py --build --force
```

也可通过 API 触发：`POST /api/vector/build?force=true`

检查状态：`GET /api/vector/status`

## 三种查询模式

前端搜索页可切换，也可直接调 API：

| mode | 说明 | 依赖模型 |
|---|---|---|
| `keyword` | 关键词匹配（默认，最快） | 否 |
| `semantic` | 纯向量语义检索 | 是 |
| `hybrid` | 两路结果 RRF 融合（推荐） | 是 |

```
GET /api/search?q=怎么限制上传大小&mode=hybrid&limit=20
```

### 可调参数

- `alpha`（0~1，默认 0.5）：混合模式下关键词与语义的权重。
  0=纯关键词，1=纯语义。前端有滑块可实时调。
- `rerank`（true/false，默认 false）：启用 CrossEncoder 二次精排。
  对候选 Top-N 逐条计算相关性重新排序，精度更高但更慢（CPU 约 1~2 秒）。
  模型为 `BAAI/bge-reranker-base`（约 1.1GB），首次使用需下载。

```
GET /api/search?q=怎么限制上传大小&mode=hybrid&alpha=0.3&rerank=true
```

### FAISS 加速

安装了 `faiss-cpu` 后，构建索引时会同时生成 `data/vectors.faiss`，
检索走 FAISS 的内积索引；未安装则自动回退 numpy 矩阵乘法，功能一致。
条目上万后 FAISS 的速度优势会明显体现。

```bash
pip install faiss-cpu
python vector.py --build --force    # 生成 .faiss 索引
```

## 模型下载提速（国内服务器）

若 HuggingFace 下载慢，设置镜像后重试：
```bash
export HF_ENDPOINT=https://hf-mirror.com
python vector.py --build
```

## 降级说明

- 未安装 `sentence-transformers` 或未构建索引时，关键词查询完全正常；
- 切到语义/混合模式时前端会提示"语义索引未就绪"，API 返回明确的 503 错误；
- 模型只在第一次语义查询时才加载进内存，不会拖慢服务启动。
