# datasets

本目录提交**提取脚本**和**处理后的数据**（CSV + metadata.yaml），不提交原始 `.rda` 文件。

## 数据来源

| 来源 | 内容 | 许可 | 用途 |
|---|---|---|---|
| [SwReliab/Rsrat](https://github.com/SwReliab/Rsrat) `data/dacs.rda` | John Musa 收集的 16 个真实系统失效数据：`sys1`…`ss4`（CPU 时间失效间隔，末尾负值为右删失时长）及对应分组版本 `*g`（按工作日分组计数）；Tohma 分组数据 `tohma` | MIT | 主展示集与对照集 |
| 教材《软件系统可靠性分析基础与实践》 | NTDS 数据、GM(1,1) 算例 | 教材引用 | 黄金测试（校准） |
| SRA-1 参考原型内置 DS-A ~ DS-E | 来源不明的演示数组 | — | 仅用于鲁棒性测试，**标注为合成/待溯源** |

## 目录

```text
scripts/extract_rsrat.py      从固定 commit 下载并提取（任务卡 T1.2）
processed/<name>/data.csv     标准化数据
processed/<name>/metadata.yaml 来源、许可、单位、口径、删失、SHA-256
```

## 规则

- 提取过程可重复：固定上游 commit，校验 SHA-256。
- 不对数据插值、平滑或删除异常值；异常值只在分析阶段标记。
- 右删失时长写入 metadata，不混入数据列。
