# 自定义候选模型库

所有条目表示累计均值函数 (m(t))，时间从零开始。参数严格为正。代码中 expm1(x) 表示 exp(x) − 1，写它是为了避免小量相消。原始外发摘要只含训练统计和模型库键、名称、标签。

| 键 | 原式核对位置和约束 |
|---|---|
| generalized_go | Goel 的累计均值 (a(1-e^{-bt^c}))，与 Okamura–Dohi 表 1 的 Weibull 检测时间一致。a 为期望缺陷总量，b 与 c 是尺度和形状参数。 |
| delayed_s | Yamada–Ohba–Osaki 延迟 S 型为 Erlang-2 检测过程，累计均值为 (a[1-(1+bt)e^{-bt}])。 |
| erlang_3 | Okamura–Dohi 式 2 及表 1 的 Gamma 检测时间，形状固定为 3。用整数形状的有限和精确计算。 |
| crow_amsaa | MIL-HDBK-189C 的 (μt^β) 表达式。Crow 原始章节无 DOI，Duane 1964 的 DOI 对应幂律增长背景。 |
| pareto_nhpp | Okamura–Dohi 式 2 及表 1 的 Pareto 检测时间，采用 Pareto II 生存函数。 |
| log_logistic | Okamura–Dohi 式 2 及表 1 对数 Logistic 检测时间。b 对应中位检测时间的 c 次幂。 |
| gompertz_wait | Okamura–Dohi 式 2 及表 1 左截断最小极值检测时间。把原生存函数除以零时刻生存概率，得到 exp(-b(expm1(ct)))。 |
| effort_exp | Yamada–Ohtera–Narihisa 单位测试投入下的检测均值与累计投入复合，投入采用 Weibull 形状为 1 的特例。 |
| effort_weibull | 同文的 Weibull 时间投入。检测率乘总投入合并为一个参数，这是代数等价重参数化。 |
| fault_linear | Yamada–Tokuno–Osaki 线性故障内容模型。按 (m'(t)=b(a+ct-m(t))) 和 (m(0)=0) 解得 (a(1-e^{-bt})+c[t-(1-e^{-bt})/b])。 |

## 原文

- [Goel 1985](https://doi.org/10.1109/TSE.1985.232177)
- [Yamada、Ohba、Osaki 1983](https://doi.org/10.1109/TR.1983.5221735)
- [Okamura、Dohi 2021，式 2 和表 1](https://doi.org/10.3390/math9090985)
- [Crow–AMSAA 手册](https://www.dote.osd.mil/Portals/97/docs/TEMPGuide/MIL-HDBK-189C.pdf) · [Duane 1964](https://doi.org/10.1109/TA.1964.4319640)
- [Yamada、Ohtera、Narihisa 1987](https://doi.org/10.1016/0026-2714(87)90469-0)
- [Yamada、Tokuno、Osaki 1992](https://doi.org/10.1080/00207729208949452)

## 匹配与评估

先排掉不支持数据形态的条目。标签每命中一个加 2 分，趋势命中加 1 分，同分按键排序，取前五个离线候选。标签是模型假设提示。候选名次用训练前缀内部的末尾 20% 滚动验证，在共同有效点评分，不足 5 个共同有效点时保留点数与可计算的 MAE，候选不排名，也不能从推荐结果选定。事件评分用间隔，分组评分用失效数。同候选只在用户选定后才评估外部测试段。

MAE 从小到大分组。相对组内最小 MAE 高不超过 0.1% 的候选并列，下一组按实际位置编号（例如 1、1、3）。AI 直接引用目录，或在参数改名及受支持的代数改写下与目录公式一致时，页面保留 AI 来源并显示相应目录项，只给目录项评分和排名。等价识别基于表达式，不使用预测值相同作为依据。

命令 `rlab models catalog` 列全库，`rlab advise tohma --n-train 83 --tags s_shaped` 演示离线分组推荐。将选定实验的 REST 详情 JSON 保存到本地后可运行 `rlab models replay experiment.json` 重算内置数据集的参数和 MAE。复跑先校验数据版本，再使用实验内的公式快照。

## 当前无法表达

- Pham–Zhang 一般式需要的自由参数超过四个。
- 一般非整数 Gamma 形状在等待时间 CDF 中需要不完全 Gamma 函数，受限公式不支持。
- 对数正态检测需要正态 CDF，受限公式不支持。
- 双缺陷类型的两指数候选在固定准入数据上未给出可辨识参数，没有纳入。