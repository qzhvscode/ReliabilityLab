# Rsrat 数据来源与提取

来源为 [Rsrat dacs.rda](https://github.com/SwReliab/Rsrat/blob/443e37ab0f99a7eb2c30138758c6675147a26de4/data/dacs.rda)，固定 commit `443e37ab0f99a7eb2c30138758c6675147a26de4`，源文件 SHA-256 `f9891a48cbdf0776d97512d8bc4da17ff6f4811dd2434cab76b176656ac85ad7`。字段定义见同一 commit 的 [dacs.Rd](https://github.com/SwReliab/Rsrat/blob/443e37ab0f99a7eb2c30138758c6675147a26de4/man/dacs.Rd)。Rsrat 包采用 MIT 许可，原文保存在本目录 `RSRAT_LICENSE.txt`；此信息并不能单独确认原始数据的独立使用权范围。

用 `python datasets/scripts/extract_rsrat.py` 下载、校验源文件并输出 33 组数据；也可通过 `--input PATH` 指定已下载源文件、`--out PATH` 指定输出目录。每组包括 `data.csv` 和 `metadata.yaml`；CSV 的 SHA-256 写入元数据，原始 R 文件不提交。

未带 g 后缀的 Musa 数据是 CPU 时间间隔；源文件末尾负值的绝对值表示最后一次失效后的无失效时间，提取为 `censor_time`，零失效间隔按原值保留。按项目负责人明确决定记为 `cpu_seconds`；CPU time 依据 Rsrat 文档，单位“秒”依据量级推断，原始出处（Musa 1979 / Musa 1987）待核实。带 g 的是每工作日失效计数，Tohma 是每次测试的失效计数；源文件未给出绝对区间边界，按首组 `[0,1]`、其余组 `(k-1, k]` 假设，并在元数据说明。

出处：Musa, J. D. (1979), *Software Reliability Data*, Bell Telephone Laboratories / DACS；Okamura, Rsrat 1.6.4。Rsrat 的描述将两类数据分别归于 John Musa 和 Yoshihiro Tohma。

## 零间隔与 ADR-004

SYS1 有 3 个零间隔（第 33、61、104 项），SYS2 有 2 个，SYS3 有 1 个，SYS4 有 3 个，SYS5 有 21 个。数据保留原值。按 ADR-004 允许事件时刻单调不减，并由数据层记录零间隔警告；针对每个模型评估适用性。`sys1` 和 `sys1g` 的失效总数均为 136，但其时间口径分别是 CPU 时间和工作日，不能直接将边界或单位视为相同。

metadata.yaml 对间隔数据保存 `n_zero_intervals` 和从 1 开始编号的 `zero_interval_indices`；分组数据不适用，两个字段为 null。
