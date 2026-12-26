# prompt-acceptance-first

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Tests: local 158 passed](https://img.shields.io/badge/tests-local%20158%20passed-brightgreen)](tests/selftest.py)

> 把提示词验收从「感觉更好」变成**可失败的验收条件**、一套**证据分级**口径，
> 以及一个可以在本地跑的**门禁**——无需注册、无需服务器、不上传 Key。

[English](./README.md) · 中文

---

## 立即试用

- **在线 demo（单文件工作台，浏览器内运行）：**
  [打开提示词验收工作台](https://prompts.viviai.com/tools/studio/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=demo)
- **本地运行：** 直接打开 [`demo/index.html`](demo/index.html)，或用任意静态
  文件服务器托管仓库根目录。demo 无构建步骤、无运行时依赖。
- **方法论文档站：** [prompts.viviai.com](https://prompts.viviai.com/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=docs)

## 解决什么问题

提示词上线后，「回答清晰」「语气专业」这类话无法核对。本项目帮你写出
**能判失败的提示词验收条件**：可观察的现象、阈值和检查项，对真实模型输出逐条
判定，并为每条结论标注证据等级。覆盖 **LLM 输出校验**，以及一份可复用的
**提示词护栏清单**，适用于写作、代码、数据、客服、研究与通用任务。

### 断言类型（与引擎、清单一一对应）

| 类型 | 参数写法 | 判定内容 |
|---|---|---|
| `must` 必含 | 逗号分隔词，或 `/正则/标志` | 必含词条是否出现 |
| `must_not` 禁含 | 逗号分隔词，或 `/正则/标志` | 禁词是否出现 |
| `format` 格式 | `json` / `list` / `headings` / `codeblock` | 输出是否可解析或符合约定结构 |
| `length` 长度 | `100-500`、`100+`、`-500` | 字符数是否落在区间 |
| `term` 术语 | `规范词=别名1,别名2` | 是否使用规范词、未出现非标准别名 |
| `manual` 人工核对 | 人工复核描述，可带证据提示 | 由人工确认；**永不自动 PASS** |

判定状态为 `PASS` / `FAIL` / `UNKNOWN`。人工项在人工确认前保持 `UNKNOWN`；
汇总不会把 `UNKNOWN` 或 `FAIL` 升级为全 PASS。

### 证据分级

- **A 级**：一手来源 + 本站实测复现，两者都有可点开链接；可写实测结果与数字。
- **B 级**：两个以上独立来源互证，本站未复现；只能写「多方来源一致」，不写性能数字。
- **C 级**：单源或社区二手转述；标注待验证，不作为门禁规则。

## 与提示词优化工具的差别

以优化为核心的工具主要改写措辞、让提示词看起来更利落；本项目聚焦另一半：
**可失败的验收条件**、**A/B/C 证据分级**，以及一个按条件判定输出的**本地执行器**。
配置模型 Key 后，浏览器直连所选厂商；Key 只存在浏览器本地存储，不经过本项目
服务器。这里只做范围上的事实对比，未复制任何其他项目的代码或文案。

## 仓库结构

```
prompt-acceptance-first/
├── demo/index.html            # 零依赖单文件工作台
├── tests/selftest.py          # 158 项本地回归（Playwright + Chromium）
├── docs/checklist.en.md       # 英文护栏清单
├── docs/checklist.zh-CN.md     # 中文验收清单
├── examples/assertions.json    # 两组断言示例
├── THIRD-PARTY/                # 上游许可署名
├── NOTICE                      # 非背书 + 商标 + 署名声明
└── LICENSE                     # Apache-2.0（代码、脚本、demo、规则、清单、软件随附文档）
```

文档站的长文留在站点侧承接搜索；仓库只放规则、引擎、门禁脚本、最小 demo
与摘要清单，并回链站点。

## 文档深链

- [可失败验收条件](https://prompts.viviai.com/rules/failable-acceptance/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=failable-acceptance)
- [证据等级 A/B/C](https://prompts.viviai.com/rules/evidence-grading/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=evidence-grading)
- [规则索引](https://prompts.viviai.com/rules/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=rules)
- [评测回环](https://prompts.viviai.com/evaluation/?utm_source=github&utm_medium=readme&utm_campaign=oss&utm_content=evaluation)

## 跑本地自测

```bash
python3 tests/selftest.py
```

依赖 Playwright for Python 与本机 Chromium（可用环境变量 `CHROMIUM` 指定二进制路径）。
退出码 0 表示 158 项全部通过。本仓库不依赖 CI；上方徽章记录的是**本地**测试结果，
不是持续集成流水线。

## demo 已包含

- **BYOK 多套配置**：保存、切换、删除多套厂商配置；Key 只存浏览器本地存储，不进入导出文件。
- **草稿历史**：保存任务快照并恢复较早的草稿。
- **变量替换**：在小弹窗里填 `{{占位符}}` 并应用结果。
- **断言 JSON 导入 / 导出**：下载当前断言集，也可把合法 JSON 集载回。
- **本地断言执行器**：规则判定全部在浏览器内完成，不上传提示词与输出。

## 尚未实现（如实标注）

以下属于未来可能的方向，**尚未**支持：C 级模型判官、流式输出、模板库、CORS 代理。
未配置 Key 时，本地断言生成与判定可离线完成；模型调用仅在你配置 Key 后出现。

## 贡献与安全

- [贡献指南](./CONTRIBUTING.md)
- [安全策略](./SECURITY.md)

## 许可

本仓全部内容——代码、脚本、`demo` 应用、JSON/YAML 规则、清单及软件随附文档——
均按 **Apache License 2.0** 授权，见 [`LICENSE`](LICENSE)。

签名评测集、付费技能包与商业/企业授权包**不在本仓**，相关权利全部保留；未来若提供
商业授权或公开评测集，将以单独条款发布。

第三方署名、非背书声明与商标条款见 [`NOTICE`](NOTICE)。本次发布不转让
「Viviai」名称与 logo 商标权。
