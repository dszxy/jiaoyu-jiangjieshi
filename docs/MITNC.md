# MITNC-1.1 许可证集成说明

DSH教育插件 **教育讲解师 / Live instructor**采用 **MIT + No Capture License（MITNC-1.1）**。

- 上游项目：<https://github.com/the-shop/mitnc>
- 使用版本：`v1.1`
- 上游许可证原文：<https://github.com/the-shop/mitnc/blob/v1.1/LICENSE>
- 上游 README：<https://github.com/the-shop/mitnc>

## 本项目做了什么

1. 将上游 `v1.1/LICENSE` 原文保存到 [docs/mitnc/LICENSE-MITNC-1.1.txt](mitnc/LICENSE-MITNC-1.1.txt) 作为来源存档。
2. 按上游 README 的 “How to Apply MITNC-1.1” 方法，仅把版权人一行由 `Copyright (c) 2026 The Shop` 替换为 `Copyright (c) 2026 教育讲解师 contributors`，生成根目录 [LICENSE](../LICENSE)。其余条款未修改。
3. 复制上游 `templates/tdmrep.json` 到仓库根目录 [tdmrep.json](../tdmrep.json)，保留 `TDM-Reservation: 1` 声明原文。
4. 将 `package.json` 的 `license` 字段从 `MIT` 改为 npm 自定义许可证写法 `SEE LICENSE IN LICENSE`。
5. 在 README 标题区与许可证章节加入 MITNC-1.1 badge 和完整说明，英文文档同步说明。
6. 新增本说明文件，记录来源、版本、变更和注意事项。

## 重要说明（不是法律意见）

- **MITNC 的 NC 是 “No Capture”，不是 Creative Commons 的 NonCommercial**。上游说明：商业使用、fork、转售对未触发排除条款的任何人免费。
- 它是 **source-available** 许可证，**不是 OSI 开源许可证**；GitHub 的许可证识别可能显示为 `Other`。
- 许可证禁止的是上游定义的 **Excluded Party**（其 Controlled Group 一边在公开作品上训练通用 AI、一边对公众不对称地限制研究或 VIP 门控）以及代表其运行的数据抓取/训练/评估等行为，并包含 30 天可验证治愈后恢复权利的条款、安全港和覆盖范围细节。
- 具体权利义务、排除对象定义、安全港、TDM 保留与争议条款以根目录 [LICENSE](../LICENSE) 的完整文本为准。本说明只是集成记录，不替代完整许可证，也不构成法律意见。
- 上游是另一个项目仓库，本项目只是**采用其许可证并保留上游来源说明**；本项目不是上游的官方分支，也未向上游声明背书。

## 上游文件保留

`docs/mitnc/` 下的文件为上游原样副本（版权归 The Shop 及上游贡献者，按 MITNC-1.1 许可）：

- `LICENSE-MITNC-1.1.txt`（来自 `v1.1` 分支）
- `tdmrep.json`（来自 `main` 分支 `templates/tdmrep.json`）
