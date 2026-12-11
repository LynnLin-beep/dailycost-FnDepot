# FnDepot · 日摊应用源

> **维护状态：已并入 [LynnLin-beep/FnDepot](https://github.com/LynnLin-beep/FnDepot) 统一维护。**
> 本仓库保留 v1.2.2 与历史版本；后续更新与 FnDepot 安装源请使用合并后的仓库。


当前上架：

| 应用 | 版本 | 分类 | 平台 | 安装包 |
| --- | --- | --- | --- | --- |
| **日摊 · 生活成本账本** | 1.2.2 | 生活服务 | all | [dailycost-1.2.2.fpk](dailycost/fpk/dailycost-1.2.2.fpk) |

开发者 / 维护者：**LynnLin-beep**（<https://github.com/LynnLin-beep>）

日摊把一次性支出摊到每一天：输入购买时间、价格、预计使用时长，算出**日均生活成本**；电器可叠加功率、电价、待机功耗与**峰谷分时电价**；商品支持**一级 / 二级标签**（两级均可自己新增）；并给出**已回本金额、回本进度与预计回本日**。

![概览](dailycost/Preview/1.png)

## 添加到 FnDepot

1. 打开 FnDepot 客户端 →「添加源」；
2. 填入本仓库地址：

   ```text
   https://github.com/LynnLin-beep/dailycost-FnDepot
   ```

3. 同步后，可在「生活服务」分类中找到「日摊 · 生活成本账本」。

当然，也可以不走应用源（
直接把 [dailycost-1.2.2.fpk](dailycost/fpk/dailycost-1.2.2.fpk) 下载到本地，在飞牛「应用中心 → 手动安装」中选择安装。

## 界面

| 概览 | 物品清单 | 电器详情 |
| --- | --- | --- |
| ![概览](dailycost/Preview/1.png) | ![清单](dailycost/Preview/2.png) | ![详情](dailycost/Preview/3.png) |

| 记一笔 | 手机端 |
| --- | --- |
| ![表单](dailycost/Preview/4.png) | ![手机](dailycost/Preview/5.png) |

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
## License

MIT