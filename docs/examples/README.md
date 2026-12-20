# 示例文件

| 文件 | 说明 |
|---|---|
| `tandem_release1.csv` | 演示“导入外部数据”用。Tandem 公司某软件第 1 版系统测试 20 周，每周新增缺陷数，合计 100 个 |
| `plugin_duane.py` | Python 插件示例 |
| `sys1-report.html` | sys1 的完整报告示例 |

## tandem_release1.csv 的来源

Alan Wood. *Software Reliability Growth Models*. Tandem Technical Report 96.1, 1996，表 3-1，Release 1。

原表给出每周末的累计缺陷数：16、24、27、33、41、49、54、58、69、75、81、86、90、93、96、98、99、100、100、100。文件中的 `new_defects` 是相邻两周相减得到的新增数。报告注明，为了保密，数据按比例换算过，Release 1 的缺陷总数设为 100，因此它反映真实的变化趋势，但不是原始的缺陷个数。

导入时的选项：使用的列选 `new_defects`，口径为分组计数，单位填 `weeks`。
