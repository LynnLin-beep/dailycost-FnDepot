# 日摊 · 生活成本账本

> 买的时候心疼，用的时候忘记。日摊把一次性支出摊到每一天，告诉你这件东西**每天到底花多少钱**、**已经用回多少本**。

为飞牛 fnOS 做的原生应用：Python 标准库 + SQLite，零第三方依赖，数据只保存在 NAS 本地。

![概览](docs/screenshots/01-overview.png)

## 它回答三个问题

1. **每天多少钱？** 价格、残值、预计使用时长 → 日均折旧；电器再叠加电费与耗材。
2. **已经回本多少？** 两种口径：按使用进度，或按「替代方案省下的钱」。
3. **什么时候真正回本？** 给出预计回本日，以及距离今天还有多少天。

## 功能

| 模块 | 说明 |
| --- | --- |
| **日均成本** | `(价格 − 残值) ÷ 预计使用天数`，购买当天算第 1 天，全部按自然日计算 |
| **电费估算** | 运行功率、每天用几小时、每周用几天、待机功率、电价；自动算日耗电、日电费、年电费 |
| **耗材 / 维护** | 滤芯、刷头、保养、订阅等按天摊入 |
| **两种回本口径** | 使用进度（用够寿命）与替代节省（每天比替代方案省多少） |
| **回本日历** | 预计回本日、已回本金额、回本进度、超期天数 |
| **清单与详情** | 搜索、分类筛选、排序、卡片 / 表格两种视图；详情含累计花费曲线与完整算式 |
| **汇总** | 今日生活成本、本月 / 今年预计、总投入、账面剩余、已回本、日均用电、分类构成、成本排行 |
| **数据** | SQLite 本地存储，JSON / CSV 导出，JSON 导入（合并或替换），示例数据一键载入 / 移除 |
| **界面** | 中文、响应式、深色模式、键盘可操作、无外部字体与 CDN |

## 快速开始（不装 fnOS 也能跑）

需要 Python 3.8+（fnOS 自带 python3 即可）。

```bash
export PYTHONPATH=src
python3 -m dailycost demo --data-dir ./dailycost-data     # 可选：写入示例数据
python3 -m dailycost serve --data-dir ./dailycost-data --port 8897
```

浏览器打开 <http://127.0.0.1:8897>。数据目录里只有一个 `dailycost.db`。

其他命令：

```bash
python3 -m dailycost doctor            # 环境自检
python3 -m dailycost export --format json > backup.json
python3 -m dailycost export --format csv > backup.csv
```

## 安装到飞牛 fnOS

安装包：`dailycost/fpk/dailycost-1.0.0.fpk`（应用名 `dailycost`，桌面入口「日摊」，端口 **8897**）。

1. 打开 fnOS「应用中心 → 手动安装」，选择 `.fpk`，选一个存储卷。
2. 安装向导无需填写内容；安装完成后在桌面或应用中心打开「日摊」。
3. 首次打开是空账本，可以「记第一笔」或「先看看示例」。

升级会保留数据库；卸载不会主动删除数据（`$TRIM_PKGVAR/dailycost.db`，通常在 `/vol*/@appdata/dailycost/`）。如需彻底清理，卸载后手动删除该目录。

> 也可以把仓库根目录作为 FnDepot V2 三方应用源：`fnpack.json` 已按规范生成，指向 `dailycost/` 下的图标、说明和 FPK。

## 怎么用

### 记一笔

- **名称 / 分类 / 购买日期 / 价格**：必填。残值选填，填 0 就是「用到报废」。
- **预计使用时长**：按天 / 月 / 年均可，月与年按真实日历换算（1 月 31 日 + 1 个月 = 2 月 28/29 日）。
- **电器**：打开「这是电器」，填运行功率与使用时长；不知道功率就看铭牌上的「额定功率 / 输入功率」。
- **回本方式**：
  - 使用进度：用到预计寿命的一半，就是回本 50%。
  - 替代节省：填「如果不买它，每天要花多少钱」，例如每天外卖咖啡 24 元。

表单右侧会实时估算，保存后以服务端计算为准。

### 两种回本口径

**使用进度（默认）**

```
已回本   = 日均折旧 × 已用天数（封顶于可折旧金额）
回本进度 = 已回本 ÷ (价格 − 残值)
回本日   = 购买日 + 预计使用天数 − 1
```

适合手机、电脑、家具这类「用够本就值」的东西。

**替代节省**

```
每天净省 = 替代方案日成本 − (日电费 + 日均耗材)
已回本   = 每天净省 × 已用天数（封顶于购买价）
回本日   = 购买日 + ⌈购买价 ÷ 每天净省⌉ − 1
```

适合咖啡机、洗碗机、自行车这类「买它是为了替代某项持续支出」的东西。净省为负时不会回本，界面会如实显示。

### 电费

```
日耗电 = (运行功率 × 每日小时 × 每周天数 + 待机功率 × (168 − 每日小时 × 每周天数)) ÷ 1000 ÷ 7
日电费 = 日耗电 × 电价
```

- 默认电价在「设置」里改，单件物品可以覆盖。
- 不填待机功率按 0 算；变频电器的实际功率随负载变化，结果只适合做量级判断。
- 每月按 30.4375 天折算，年按 365 天。

## 数据与隐私

- 所有数据在 NAS 的 SQLite 数据库里，前端不加载任何第三方脚本、字体、统计代码。
- 备份 = 「设置 → 导出备份」得到的 JSON；导入默认按 id 合并（同 id 覆盖，其余保留）。
- CSV 带 BOM，Excel 直接打开不乱码。

## 界面

| 概览 | 清单 |
| --- | --- |
| ![概览](docs/screenshots/01-overview.png) | ![清单](docs/screenshots/02-items.png) |

| 详情 | 记一笔 |
| --- | --- |
| ![详情](docs/screenshots/03-detail.png) | ![表单](docs/screenshots/04-form.png) |

深色模式与手机端：

| 深色 | 手机 |
| --- | --- |
| ![深色](docs/screenshots/07-overview-dark.png) | ![手机](docs/screenshots/08-mobile-overview.png) |

## 开发

### 目录结构

```
src/dailycost/
├── calc.py          # 纯函数计算引擎（折旧、电费、回本、汇总、曲线）
├── store.py         # SQLite 存储、设置、导入导出、示例数据
├── web.py           # 标准库 HTTP 服务 + JSON API + 静态资源
├── cli.py           # serve / demo / doctor / export
└── static/          # 前端：index.html / style.css / app.js / calc.js
fnpack/              # fnOS 包骨架：manifest、生命周期脚本、权限、桌面入口
scripts/             # 图标生成、FPK 构建、计算向量生成、截图
tests/               # 单元 / 接口 / 打包 / 前端计算一致性测试
tools/fnpack         # 官方 fnpack 1.3.3（x86_64）
```

### 测试

```bash
make test          # Python 单元与接口测试
node tests/js_calc.test.mjs   # 前端计算镜像 vs Python 测试向量
```

`tests/fixtures/calc_vectors.json` 由 `python3 scripts/gen_calc_vectors.py` 生成，包含 80+ 组随机与边界用例；Node 测试逐字段比对 Python 与 `calc.js`，保证表单实时预览不会和服务端算得不一样。

### 构建 FPK

```bash
python3 scripts/make_icons.py     # 生成 64 / 256 图标
python3 scripts/build_fpk.py      # 产出 dailycost/fpk/dailycost-<version>.fpk
```

构建脚本会同步源码、校验清单、调用官方 `fnpack build --nosign`，并更新 `fnpack.json` 三方源索引。

### 视觉回归

```bash
# 一次性安装 Playwright 浏览器（开发机）
PLAYWRIGHT_BROWSERS_PATH=./.browsers npx playwright install chromium
PLAYWRIGHT_BROWSERS_PATH=./.browsers node scripts/screenshot.mjs
```

截图输出到 `screenshots/`，同时收集控制台错误与失败请求。

## 兼容性

- fnOS ≥ 0.9.27（x86_64 / ARM 均可，应用本身是纯 Python，无二进制依赖）。
- Python ≥ 3.8，标准库 `sqlite3`。
- 浏览器：Chromium / Safari / Firefox 近三年版本；fnOS 桌面 iframe 与手机浏览器均可。
- 端口 8897（manifest 与桌面入口一致），可在安装后通过「设置」类配置修改端口（需同步修改桌面入口，默认不建议）。

## 已知限制

- 折旧是线性的；现实中二手价值并不线性，残值由用户自己估。
- 电费按铭牌功率估算，不含峰谷电价、阶梯电价。
- 单实例、单账本，没有多用户与权限隔离；适合个人 / 家庭 NAS 内网使用。
- 没有云同步；跨设备共享依赖同一台 NAS。

## 更多文档

- [设计说明](docs/design.md)：计算口径、数据模型、架构取舍、测试策略
- [安装与排障](docs/INSTALL.md)：fnOS 安装、文件位置、端口修改、常见问题

## License

MIT
