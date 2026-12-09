# FnDepot · 日摊应用源

飞牛 fnOS 的第三方应用源，遵循 [FnDepot 外部源 V2 规范](https://github.com/EWEDLCM/FnDepot)。当前上架：

| 应用 | 版本 | 分类 | 平台 | 安装包 |
| --- | --- | --- | --- | --- |
| **日摊 · 生活成本账本** | 1.2.2 | 生活服务 | all | [dailycost-1.2.2.fpk](dailycost/fpk/dailycost-1.2.2.fpk) |

开发者 / 维护者：**LynnLin-beep**（<https://github.com/LynnLin-beep>）

日摊把一次性支出摊到每一天：输入购买时间、价格、预计使用时长，算出**日均生活成本**；电器可叠加功率、电价、待机功耗与**峰谷分时电价**；商品支持**一级 / 二级标签**（两级均可自己新增）；并给出**已回本金额、回本进度与预计回本日**。纯 Python 标准库 + SQLite，零第三方依赖，数据只保存在 NAS。

![概览](dailycost/Preview/1.png)

## 添加到 FnDepot

1. 打开 FnDepot 客户端 →「添加源」；
2. 填入本仓库地址：

   ```text
   https://github.com/LynnLin-beep/dailycost-FnDepot
   ```

3. 同步后，在「生活服务」分类中找到「日摊 · 生活成本账本」。

> **仓库命名**：当前仓库为 `dailycost-FnDepot`。FnDepot 聚合器按仓库名检索 `fndepot`，因此仓库名必须包含该词（大小写不敏感）；根目录必须存在严格 JSON 的 `fnpack.json`。

也可以不走应用源，直接把 [dailycost-1.2.2.fpk](dailycost/fpk/dailycost-1.2.2.fpk) 下载到本地，在飞牛「应用中心 → 手动安装」中选择安装。

## 界面

| 概览 | 物品清单 | 电器详情 |
| --- | --- | --- |
| ![概览](dailycost/Preview/1.png) | ![清单](dailycost/Preview/2.png) | ![详情](dailycost/Preview/3.png) |

| 记一笔 | 手机端 |
| --- | --- |
| ![表单](dailycost/Preview/4.png) | ![手机](dailycost/Preview/5.png) |

## 推送到 GitHub

1. 在 GitHub 创建一个 **public** 仓库，名称建议为 `FnDepot`（仓库名需包含 `fndepot`，聚合器才会检索到）；
2. 默认分支保持 `main`；
3. 推送：

   ```bash
   git remote add origin https://github.com/LynnLin-beep/dailycost-FnDepot.git
   git branch -M main
   git push -u origin main
   ```

4. 在 FnDepot 客户端添加 `https://github.com/LynnLin-beep/dailycost-FnDepot`，确认能同步出「日摊」；
5. 之后每次发布新版本，按下面的「发布新版本」流程提交 FPK 与 `fnpack.json` 即可。

> GitHub 仓库必须是公开仓库：FnDepot 客户端通过 GitHub API 与 raw 地址读取 `fnpack.json` 和安装包。

## 仓库结构

```text
.
├── fnpack.json              # FnDepot V2 源索引（GitHub 根目录固定文件名）
├── dailycost/               # 上架应用目录
│   ├── ICON.PNG             # 64×64 图标
│   ├── ICON_256.PNG
│   ├── Preview/1..5.png     # 应用预览图
│   ├── README.md            # 应用详情页
│   ├── RELEASE_NOTES.md
│   └── fpk/
│       ├── dailycost-1.0.0.fpk
│       ├── dailycost-1.1.0.fpk
│       ├── dailycost-1.2.0.fpk
│       ├── dailycost-1.2.1.fpk
│       └── dailycost-1.2.2.fpk
├── dev/                     # 开发源码与工具（不参与源索引）
│   ├── src/dailycost/       # Python 计算引擎、存储、HTTP 服务、前端
│   ├── fnpack/              # fnOS 包骨架（manifest / 生命周期 / 权限 / 桌面入口）
│   ├── tests/               # 125 条 Python 测试 + JS 一致性 + Playwright E2E
│   ├── scripts/             # 构建、图标、校验、截图
│   ├── docs/                # 设计说明、安装排障、界面截图
│   └── tools/fnpack         # 官方 fnpack 1.3.3（x86_64）
├── .github/workflows/ci.yml # 校验源索引 + 跑测试
├── LICENSE
└── README.md
```

FnDepot V2 不强制目录布局，只要求根目录 `fnpack.json` 与其中相对 URL 一致；这里沿用 FnDepot 常见的「按应用分目录」布局。

## 发布新版本

```bash
cd dev
# 1. 修改 src/dailycost/__init__.py 的 __version__
# 2. 更新 ../dailycost/README.md 的版本号与 ../dailycost/RELEASE_NOTES.md
python3 scripts/make_icons.py
python3 scripts/build_fpk.py --changelog "本版本更新内容"
python3 scripts/validate_source.py
cd ..
git add -A
git commit -m "release: dailycost <version>"
git push
```

`build_fpk.py` 会同步源码、校验 manifest、调用官方 `fnpack build --nosign`、复制产物到 `dailycost/fpk/`，并更新根目录 `fnpack.json` 的 `releases`（含 SHA256、大小、更新时间）。

已发布的「版本号 + 架构」文件视为不可变：修改安装包内容必须发布新版本，不能静默替换同版本 FPK。

## 开发

```bash
cd dev
make test          # Python 单元 / 接口 / 打包测试
make test-js       # 前端计算镜像 vs Python 测试向量
make validate      # FnDepot V2 索引校验
make run           # 本地启动（默认 127.0.0.1:8897）
make demo          # 写入示例数据
```

详见 [开发说明](dev/README.md)、[设计文档](dev/docs/design.md)、[安装与排障](dev/docs/INSTALL.md)。

## 说明

- 上游应用源码与打包工程在 [`dev/`](dev)，上架产物在 [`dailycost/`](dailycost)。
- 当前 FPK 为未签名包（`fnpack build --nosign`），适合本地 / 自用安装；上架飞牛官方应用中心需使用开发者证书重新签名。
- 应用数据只保存在 NAS 本地；应用本身不加载任何第三方脚本、字体或统计代码。

## License

MIT
