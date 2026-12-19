# ReliabilityLab 软件可靠性分析课程设计报告


## 1. 需求与问题描述

测试中记录的是失效发生的时刻或各组的失效次数。课程课件 P13 从这些观测提出三个工程问题：还剩多少错误、当前失效强度是多少、任务可靠度能否达标。本系统先检查失效强度是否有下降或先升后降的迹象，再比较模型对未来失效间隔的预测，最后用选定模型估计可靠度和达标所需的追加测试时间。课件 P69、P74 要求现场运行系统、讲清模型原理与求解过程、展示精度对比及模型选择依据。

## 2. 失效数据与探索性分析

主实验使用 Rsrat 提取的 sys1 事件序列。原始失效间隔累加成时刻，最后一段无失效的观测时间形成右删失尾段。依据 Rsrat 文档使用 CPU 时间，代码单位标为 `cpu_seconds`，“秒”依据量级推断，原始出处待核实。tohma 分组计数用于检验另一种趋势与数据口径。NTDS 以日计的失效间隔用于拆解教材复现与正式留出预测的差别。零间隔保留原值并写入预处理日志，模型和指标按各自定义处理。数据来源 · NTDS 元数据 · ADR-004

![sys1 累计失效；rlab data inspect sys1；完整观测探索性分析](../../artifacts/submission/evidence/sys1-eda/01_cumulative.png)

![sys1 失效间隔或分组计数；rlab data inspect sys1；完整观测探索性分析](../../artifacts/submission/evidence/sys1-eda/02_observations.png)

![sys1 Laplace 趋势；rlab data inspect sys1；完整观测探索性分析](../../artifacts/submission/evidence/sys1-eda/03_laplace.png)

![tohma 累计失效；rlab data inspect tohma；完整观测探索性分析](../../artifacts/submission/evidence/tohma-eda/01_cumulative.png)

![tohma 失效间隔或分组计数；rlab data inspect tohma；完整观测探索性分析](../../artifacts/submission/evidence/tohma-eda/02_observations.png)

![tohma Laplace 趋势；rlab data inspect tohma；完整观测探索性分析](../../artifacts/submission/evidence/tohma-eda/03_laplace.png)

![ntds 累计失效；rlab data inspect ntds；完整观测探索性分析](../../artifacts/submission/evidence/ntds-eda/01_cumulative.png)

![ntds 失效间隔或分组计数；rlab data inspect ntds；完整观测探索性分析](../../artifacts/submission/evidence/ntds-eda/02_observations.png)

![ntds Laplace 趋势；rlab data inspect ntds；完整观测探索性分析](../../artifacts/submission/evidence/ntds-eda/03_laplace.png)

sys1 末值支持增长型，tohma 峰后独立检验支持 S 型。NTDS 作为教材数据，校准与正式留出采用不同协议。

## 3. 系统设计

```mermaid
flowchart TD
    presentation["展示层：CLI、实验编排、报告、绘图"]
    validation["验证层：评测、组合、决策"]
    solvers["算法层：极大似然、最小二乘、寻优"]
    models["模型层：统计结构、预测、求解器协议"]
    data["数据层：数据契约、数据读取、趋势"]
    presentation --> validation --> solvers --> models --> data
```

图中箭头表示代码依赖方向。模型声明求解问题和接口，编排层注入求解器，因此模型可以调用求解器而无需反向导入算法层。ADR-003

```mermaid
flowchart TD
    source["失效记录"] --> load["读取、校验、保留观测截止"]
    load --> split["按时序切分"]
    split --> train["训练数据：趋势、选择、拟合"]
    train --> predict["生成逐点预测及状态"]
    split --> observed["对应时刻的实测值"]
    predict --> score["共同评分、残差和预测分布诊断"]
    observed --> score
    score --> report["表格、图和 HTML 报告"]
    load --> fitall["截至当前的完整观测：另行拟合"]
    fitall --> decision["可靠性结论卡"]
```

实测值到达后用于评分，也可进入下一时点的历史。完整观测的结论卡与预测回测有各自的拟合和用途。CLI、FastAPI 和 React 工作台共用计算核心，实验持久化由 API 层负责。工作台支持查看求解过程、导出可复现包、查看多数据集报告及保存图表批注。可选的 DeepSeek 助手解释系统结果或提出候选公式，候选准入、拟合、共同点评分均由本地程序完成。

![真实系统 sys1 数据详情，SQLite 演示库导入原始数据](../../artifacts/submission/evidence/web/sys1.png)

![真实系统 NTDS 实验详情，JM、GO、MO 前 26 点训练及后 5 点条件预测](../../artifacts/submission/evidence/web/experiment.png)

## 4. 模型原理与公式

事件时刻记为 $`t_i`$，对应间隔为 $`x_i`$。对非齐次泊松过程（NHPP），$`m(t)`$ 表示截至 $`t`$ 的期望累计失效数，$`\lambda(t)=m'(t)`$ 表示失效强度。条件间隔的生存概率为 $`\exp[-(m(t+x)-m(t))]`$，因此条件中位数由期望增量等于 $`\ln 2`$ 确定。有界模型的剩余期望增量不足时，显式返回 `NO_FINITE_MEDIAN`。完整推导和约束见下列模型规格。教材式号索引

### JM（Jelinski–Moranda）

$$\lambda_i=\phi(N_0-i+1)\qquad (1)$$

假设每次失效排除一个故障，且单个剩余故障对强度的贡献恒定。第 $`i`$ 个间隔服从速率 $`\phi(N_0-i+1)`$ 的指数分布，条件点取中位数。冻结参数的多步路径使用各段失效率的倒数。参数用间隔似然估计，先剖面消去 $`\phi`$，再对 $`N_0`$ 求根。无有限内点时记录估计状态，故障排尽时报告 `EXHAUSTED`。教材式 5.1–5.8。JM 规格

### GO（Goel–Okumoto）

$$m(t)=a(1-e^{-bt}),\quad\lambda(t)=ab e^{-bt}\qquad (2)$$

假设失效强度指数递减，观测过程允许右删失。均值 $`m(t)=a(1-e^{-bt})`$、强度 $`\lambda(t)=ab e^{-bt}`$，分别对应教材式 5.11、5.12。参数 $`a`$ 为极限期望失效数，$`b`$ 为检出率。事件似然按式 5.14–5.16，分组似然按式 5.17–5.19。分组版根据区间期望增量来解释计数。

```text
输入事件时刻和观测截止 T，或分组边界与计数
检查观测窗口、口径及失效数 n
若为事件：
    设 F(b) 为 1 − exp(−bT)，似然保留到 T 的无失效尾段
    检查 nT/2 > Σtᵢ，若不满足，返回 NOT_IDENTIFIABLE
    定义剖面得分 n/b − Σtᵢ − nT/expm1(bT)
若为分组：
    令 gⱼ(b) = exp(−b eⱼ₋₁) − exp(−b eⱼ)，F(b) = Σgⱼ(b)
    以泊松区间增量建立似然
    定义剖面得分 Σ yⱼ g′ⱼ(b)/gⱼ(b) − n F′(b)/F(b)
    若得分在近零端非正，或搜索区间没有有限内点根，报告不可辨识
在正区间内对剖面得分求根，回代 â = n/F(b̂)
将所得内点交给注入的极大似然求解器并核查边界和收敛
求解失败时返回状态。成功时保存参数和可估计的标准误
一步预测解 m(t+x)−m(t)=ln 2。若剩余均值不足，报告无有限中位数
```

$`T`$ 取观测截止，相同的一串事件若之后仍观测到一段无失效时间，这一段会改变参数估计。GO 规格

### MO（Musa–Okumoto）

$$m(t)=\frac{\ln(1+\lambda_0\theta t)}{\theta},\quad\lambda(t)=\frac{\lambda_0}{1+\lambda_0\theta t}\qquad (3)$$

假设每次排错使失效强度按指数规律衰减，时间域上得到 $`m(t)=\ln(1+\lambda_0\theta t)/\theta`$ 和 $`\lambda(t)=\lambda_0/(1+\lambda_0\theta t)`$。采用纳入右删失的事件似然，对 $`\lambda_0\theta`$ 剖面求根再回代。均值无上界，结论卡的剩余错误数显示为不适用。教材式 5.20–5.25。MO 规格

### ISS（Inflection S-shaped）

$$m(t)=\frac{a(1-e^{-bt})}{1+\beta e^{-bt}}\qquad (4)$$

设早期部分故障需要其他故障先暴露，允许检测强度先升后降。均值 $`m(t)=a(1-e^{-bt})/(1+\beta e^{-bt})`$，强度取导数。先按事件或分组的似然剖面消去 $`a`$，再对正的 $`b,\beta`$ 做多起点优化。$`\beta\to0`$ 退化为 GO，仅在边界核验通过时允许预测并标注 `boundary_estimate`。均值公式见教材 p90，事件与分组估计见式 5.29、5.30。分子指数按模型规格勘正。ISS 规格

### ARIMA

$$\Phi(B)(1-B)^d x_t=\Theta(B)\varepsilon_t\qquad (5)$$

假设间隔序列差分后平稳。用滞后算子表达差分序列的自回归与移动平均关系 $`\Phi(B)(1-B)^d x_t=\Theta(B)\varepsilon_t`$，无差分时允许常数项。ADF 用于选择差分阶，候选阶数逐一做极大似然估计，在满足收敛条件的候选中按 AIC 定阶。预测转换回间隔尺度，分布用正态近似。教材式 6.7–6.16。ARIMA 规格

### BP 神经网络

$$\hat x=w^\mathsf T\tanh(Vz+b)+c\qquad (6)$$

假设最近一段间隔可用于学习下一间隔的非线性映射。用 $`\hat x=w^\mathsf{T}\tanh(Vz+b)+c`$ 对滑窗 $`z`$ 做回归，线性输出层给出点预测。训练段的最小值和最大值用于将输入窗口和目标线性缩放到 $[-1,1]$。预测用同一上下界逆变换，超出训练范围的输入按原线性关系变换。实现使用 L-BFGS 最小化带正则的平方误差，窗口与隐层宽度的网格搜索只用训练段内部验证尾段。教材式 6.28–6.35 描述网络和梯度更新，搜索适应度见式 6.54–6.55。BP 规格

### SVR（支持向量回归）

$$f(z)=\sum_j(\alpha_j^{(U)}-\alpha_j^{(L)})K(z_j,z)+b\qquad (7)$$

同样以历史间隔滑窗为输入，通过 $`\varepsilon`$ 不敏感损失约束误差带。回归函数为 $`f(z)=\sum_j(\alpha_j^{(U)}-\alpha_j^{(L)})K(z_j,z)+b`$，核函数 $`K(z_j,z)=\exp(-\gamma\lVert z_j-z\rVert^2)`$。求解带正则的凸二次规划，开启调参时在训练段内部以粒子群搜索超参数。教材式 6.40–6.52、6.54–6.57。SVR 规格

### GM(1,1) 灰色模型

$$\frac{dX}{dt}+aX=b\qquad (8)$$

假设最近的失效时刻经一次累加后可由一阶白化方程 $`\mathrm{d}X/\mathrm{d}t+aX=b`$ 近似。用紧邻均值构造回归矩阵，通过无正则最小二乘估计 $`a,b`$，累减时间响应还原下一失效时刻，再减去最后的实测时刻得到下一间隔。教材式 6.17–6.24 给出建模过程，式 6.27 用于诊断窗口拟合。GM(1,1) 规格

```text
输入已观测间隔和窗口宽度 m，累加为失效时刻，取最近 m 个为 u
检查历史长度、有限性和相对误差分母
计算 Xₖ = Σⱼ₌₁ᵏuⱼ
对 k 从 2 到 m，用 zₖ = (Xₖ + Xₖ₋₁)/2 构造 Bₖ = [−zₖ, 1]，Yₖ = uₖ
无正则最小二乘求 (a,b)，检查矩阵秩和 a 是否接近零
计算响应 X̂ₖ = (u₁−b/a)exp[−a(k−1)] + b/a
累减相邻响应得到还原时刻，用实测与还原时刻计算窗口诊断
下一时刻为 X̂ₘ₊₁−X̂ₘ，减最后实测时刻得到一步预测间隔
若窗口求解失败或间隔非有限，返回 FAILED 并记录原因
若间隔有限但为负，保留原值，状态为 OK，原因标为 negative_interval
滚动一步等下一条实测到达后更新窗口。固定起点多步递推时追加预测
```

### 组合模型

$$\hat x_t=\sum_jw_j(t)\hat x_t^{(j)}\qquad (9)$$

从事先固定的成员中按 $\hat x_t=\sum_jw_j(t)\hat x_t^{(j)}$ 加权。教材式 6.60–6.63 分别给出等权、平方误差开方后倒数、平方误差倒数及序列似然比权重。每一步的权重只从过去有效误差或历史预测密度估计。

## 5. 参数求解方法与评测

### 极大似然

~~~mermaid
flowchart TD
    N0[声明似然与参数域] --> N1[初值及剖面求解]
    N1[初值及剖面求解] --> N2[检查收敛和边界]
    N2[检查收敛和边界] --> N3[返回状态、参数及标准误]
    N1 --> F[不可用时报告失败原因]
~~~

### 最小二乘

~~~mermaid
flowchart TD
    N0[构造 AGO 和紧邻均值] --> N1[检查矩阵秩]
    N1[检查矩阵秩] --> N2[无正则最小二乘]
    N2[无正则最小二乘] --> N3[恢复时刻与预测间隔]
    N1 --> F[不可用时报告失败原因]
~~~

### 训练段内部寻优

~~~mermaid
flowchart TD
    N0[只切分已知训练段] --> N1[候选拟合及验证尾段一步预测]
    N1[候选拟合及验证尾段一步预测] --> N2[按适应度选择有效候选]
    N2[按适应度选择有效候选] --> N3[在完整训练段重新拟合]
    N1 --> F[不可用时报告失败原因]
~~~

### 滚动评测

~~~mermaid
flowchart TD
    N0[取第 i 步之前的实测历史] --> N1[拟合或复用参数]
    N1[拟合或复用参数] --> N2[生成预测及状态]
    N2[生成预测及状态] --> N3[揭晓实测并评分]
    N3[揭晓实测并评分] --> N4[进入下一步或结束]
    N1 --> F[不可用时报告失败原因]
~~~


- **固定训练段留出**。按时间先训练、后评分。条件模式冻结参数，每次只使用此前已到达的实测历史，经典模型统一取条件中位数。固定起点多步模式在测试段开始前发出全部预测，JM 取各步均值，NHPP 取逆均值路径的间隔增量，均标为 `expected_path`。两种口径的指标分别解读。
- **滚动一步**。从预定训练起点出发，使用截至当前的历史拟合或按配置重拟合，再预测下一间隔。初始调参仅用初始训练段内部验证尾段。预测发出后才读下一条实测，已发生的观测可用于下一步训练或更新组合权重。
- **评分点**。严格层取全部参评模型均给出有效预测的交集。可比层先逐个标记覆盖率低于 50% 的模型，再取剩余模型的交集。两层均以共同点 MAE 排序，报告同时给出点数。报告对相对指标差在 0.1% 内的模型写为并列。

设 $`e_i=y_i-\hat y_i`$，$`I`$ 为有有效预测的点集，$`J\subseteq I`$ 为其中实测非零的点。

| 教材式号 | 指标 | 计算式 |
| --- | --- | --- |
| 6.1 | MAE | $`\sum_{i\in I} \lvert e_i\rvert / \lvert I\rvert`$ |
| 6.2 | AE | $`\sum_{i\in J} \lvert e_i/y_i\rvert / \lvert J\rvert`$ |
| 6.3 | MSPE | $`\sqrt{\sum_{i\in J}(e_i/y_i)^2}/\lvert J\rvert`$ |
| 6.4 | RMSE | $`\sqrt{\sum_{i\in I}e_i^2/\lvert I\rvert}`$ |
| 6.5 | 决定系数 | $`R^2=1-\sum_{i\in I} e_i^2/\sum_{i\in I}(y_i-\bar y_I)^2`$ |

AE 以小数记录。MSPE 的实测非零点数在根号外。实测为零仍能参与 MAE 和 RMSE，AE 与 MSPE 单独记录其分母未定义。样本不足以估计实测方差或实测方差为零时，决定系数未定义。

### 创新点

- **H1 统一预测目标**。所有事件模型在同一时间窗口预测下一失效间隔，共同评分点保证模型间可比。验证使用 sys1 的两层排名、逐点状态，以及滚动因果性测试。
- **H2 可解释推荐**。以 Laplace 趋势、算术平均印证、数据口径和拟合状态构成证据链。用 sys1 和 tohma 验证趋势改变时推荐随之改变。实验中的推荐仅使用训练段。
- **H3 预测分布诊断**。u-plot 检查概率积分变换的校准，y-plot 检查随时间变化的偏差，PLR 在有成对预测密度的时点逐步累积对数似然差。用 sys1 生成曲线和终值，并用合成序列测试诊断对漂移的响应。对弱可辨识参数，可用似然曲面和剖面查看估计不确定性。
- **H4 发布决策结论卡**。从所选模型计算剩余错误数、当前强度、任务可靠度及达到目标所需时间。用 delta 方法和参数 bootstrap 分别给区间。delta 方法对正参数作相对扰动，按原参数差计算梯度，再与原参数尺度的协方差配合。结论卡同时报告模拟失败及无法达到目标的情形。以 sys1 GO 运行并核对点估计。
- **H5 组合权重泄漏审计**。复现由测试段定权的对照，另算训练段验证尾段定权和逐步更新定权。用 NTDS 检查同一成员池和测试窗口下权重来源对 MAE 的影响，并用扰动测试确认无泄漏分支不读取未来误差。

## 6. 算法伪代码

### JM

```text
输入事件间隔与删失尾段；计算 S、W
若 W/S ≤ (n−1)/2：返回 NOT_IDENTIFIABLE
求剖面得分根 N0，回代 phi；检查边界和收敛
按训练事件数冻结参数；逐步计算均值或条件中位数
无正强度时返回 EXHAUSTED
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/jm.py：JM.estimation_problem、JM.predict_next、JM.predict；solvers/mle.py：MLESolver。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### GO

```text
选择事件或分组似然，计算观测窗口
求 b 的剖面得分根并回代 a
若似然上确界位于 b→0：返回 NOT_IDENTIFIABLE
检查边界和收敛；冻结参数进行预测
条件中位数不存在时返回 NO_FINITE_MEDIAN
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/go.py：GO.estimation_problem、mean_value、inverse_mean；models/nhpp.py。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### MO

```text
输入事件与截止时刻；建立含删失尾段的似然
对 β 求剖面根，回代 θ、λ0；检查边界和收敛
冻结参数，反解均值函数得到多步路径或条件中位数
数值溢出返回 FAILED 并注明原因
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/mo.py：MO.estimation_problem、_conditional_mean、inverse_mean；models/nhpp.py。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### ISS

```text
输入：事件数据 (t₁…tₙ, T) 或分组数据 (e₀…e_K, n₁…n_K)
定义 F(t; b, β) = (1 − e^(−bt)) / (1 + βe^(−bt))
定义 剖面负对数似然 P(b, β) = −ln L(â, b, β)，â 使用上述对应观测窗口的闭式解
对 20 个起点 (b₀, β₀) 做 L-BFGS-B：min P(e^z₁, e^z₂)，z 有界
取最优 (b̂, β̂)
若 b̂ 在下界：返回 NOT_IDENTIFIABLE（b→0）
若 β̂ 或 b̂ 在上界：返回 NOT_IDENTIFIABLE（β→∞）
â ← n / F(T)；若 â > 1000n：返回 NOT_IDENTIFIABLE
以 (â, b̂, β̂) 为起点，MLESolver 三维确认
若 β 贴下界：状态 AT_BOUNDARY，注明“退化为 GO”
计算 log 空间 Hessian → 标准误；AIC = 6 − 2 ln L
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/iss.py：ISS.estimation_problem、_bound_kkt、predict_next；models/nhpp.py。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### GM11

```text
输入失效间隔，累加成时刻并取最近 m 个
计算 AGO 与紧邻均值，构造 B 和 Y
若 B 秩不足或 |a| 太小：报告失败
无正则最小二乘求 a、b，计算响应、还原及 α、C、P
一步：下一预测时刻减最后实测时刻
多步：将预测时刻追加到历史后重复
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/gm11.py：fit_window、_solve_window、GM11._one_step、predict。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### ARIMA

```text
输入：训练段间隔 y₁…yₙ（n ≥ 20）
for d in 0, 1, 2:
    若 ADF(diff(y, d)).p < 0.05：选定 d，跳出
否则 d ← 2，并记录“ADF 均未拒绝单位根”
记录 runs_z = 游程检验(diff(y, d)).Z；保存 ACF、PACF
for p in 0..3, q in 0..3:
    极大似然拟合 ARIMA(p, d, q)；记录 AIC、BIC、是否收敛
选 AIC 最小的 (p, q)；若与 BIC 最小者不同，记录说明
检验特征根；Ljung–Box 检验残差
若未收敛：状态 NOT_CONVERGED
预测：冻结参数，滤波后预测；负值保留并标记
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/arima.py：ARIMA._choose_d、_fit_order、_train、_one_step、predict。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### BP

```text
输入：训练段间隔 x₁…xₙ，窗口 d，隐层 k，种子 s
若 n − d < 2d：返回 FAILED（样本不足）
lo, hi ← min(x), max(x)；若 hi = lo：返回 FAILED
构造窗口样本 (X, y)；归一化到 [−1, 1]
MLP(d → k tanh → 1 linear) 用 L-BFGS 拟合，种子 s
若出现 ConvergenceWarning：状态 NOT_CONVERGED
预测：取最后 d 个间隔 → 归一化 → 网络输出 → 反归一化（负值保留并标记）

寻优（可选）：
  训练段切为 前 80%（拟合） + 后 20%（验证尾段）
  对网格中每组 (d, k)：拟合 → 逐点一步预测验证尾段 → 式 6.55 适应度
  取适应度最小者，用整个训练段重新训练
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/bp.py：BP._train、_one_step；solvers/tuning.py：TimeSeriesTuner。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### SVR

```text
输入：训练段间隔 x₁…xₙ，窗口 m
若 n − m < 2m 或 max(x) = min(x)：返回 FAILED
t_min, t_max ← min(x), max(x)；按式 6.54 归一化
构造窗口样本 (X, y)

寻优（--tune）：
  训练段切为 前 80%（拟合） + 后 20%（验证尾段）
  PSO 在 (ln C, ln σ) 上最小化：
      f(C, σ) = 在拟合部分训练 SVR → 逐点一步预测验证尾段 → 式 6.55 适应度
  取 gbest 的 (C, σ)

训练：SVR(kernel=RBF, C, ε, γ = 1/(2σ²)) 在整个训练段上用 SMO 求解
预测：取最后 m 个间隔 → 归一化 → f(x) → 按式 6.57 反变换（负值保留并标记）
```

核心源码根目录为 core/src/reliabilitylab，具体实现：models/svr.py：SVR._train、_one_step；solvers/pso.py；solvers/tuning.py。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

### 组合模型

```text
输入：各成员的 RollingResult（同一窗口）、方法 m、成员列表 M、warmup
若 m == plr: M = [j in M : 存在有限预测密度]，被排除者记入 plr_excluded
for t in 窗口内的每个目标序号:
    valid = [j in M : 第 t 步预测状态 OK 且点有限]
    if valid 为空:
        输出 FAILED，weights = {}
    elif m == equal or t 是前 warmup 步:
        weights = 等权(valid)
    elif m == mse:
        D_j = mean_{i<t, j 在 i 步有效} (x_i − x̂_i^j)²
        weights = softmax(−(1/2) log D_j)
    elif m == var:   # D_j 同上
        weights = softmax(−log D_j)
    elif m == plr:
        logPL_j = Σ_{i<t} log f̂_i^j(x_i)   # 仅在成员具备完整有限密度时
        weights = softmax(logPL_j)
    x̂_t = Σ_j weights_j · x̂_t^j
    记录 weights、members
```

核心源码根目录为 core/src/reliabilitylab，具体实现：ensemble/rolling.py：combine_rolling、combine_all；ensemble/weights.py。公共评测使用 validation/rolling.py 的 run_rolling、compare_rolling。

## 7. 结果与性能对比

### NTDS 教材校准与留出

独立复算时将表 5.1 的第 28 个失效间隔改取 47，累加后与表 5.2 一致。GO 用前 26 个时刻得到 $`\hat a=33.9935, \hat b=0.00579`$。教材正文所称的训练长度与复算不一致（E2），JM 的前段参数也有未复现项（E3）。第 28 个间隔的校正见 E1。

| 失效序号 | JM 样本内回算 | GM 窗口 $`m=7`$，教材口径 | GM 窗口 $`m=9`$，教材口径 |
| --- | ---: | ---: | ---: |
| 27 | 28.44 | 67.5691 | 67.1329 |
| 28 | 34.87 | 61.1801 | 69.6244 |
| 29 | 45.05 | 63.0292 | 63.0309 |
| 30 | 63.63 | 14.2001 | 28.7061 |
| 31 | 108.29 | 20.6027 | 10.6997 |

JM 回算使用全部 31 点，被预测点参与拟合。教材 GM 的表 6.4 首项以预测时刻减实测时刻，其余项以相邻预测时刻相减（E6）。表 6.4 的 AE 行用校正后的实测值，只取第 27–30 项（E5），可复现 GM 窗口 7、GM 窗口 9、JM、GO、MO 的 AE，依次为 1.3388、1.7880、2.4388、1.4796、2.2632。这里 GO、MO 的 AE 使用原表预测列复算，其中 MO 列与 GO 的回算一致，GO 列仍有未复现项（E4）。更详细的逐项核对见教材核对记录。

正式留出用前 26 点拟合、后 5 点评分，使用条件中位数，三个模型的有效点完整且相同。

| 模型 | MAE | AE | MSPE | RMSE | 决定系数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| JM | 39.70 | 1.4693 | 0.8994 | 43.59 | 0.1671 |
| MO | 47.59 | 0.6924 | 0.3253 | 64.95 | −0.8489 |
| GO | 47.86 | 1.4555 | 0.8108 | 56.13 | −0.3808 |

这个窗口中 JM 的 MAE 最小，MO 的相对误差指标更小。教材校准核对数值能否复现，留出实验衡量在新观测上的预测误差。可由复现命令生成其留出预测图和累计失效拟合图。指标柱状图和残差图由滚动命令生成。

### sys1 滚动一步

从前 68 个失效间隔开始，每步重拟合，开启 BP/SVR 调参。严格层和可比层均有 68 个共同评分点，覆盖不足的模型列表为空。窗口内有 1 个零间隔，AE 与 MSPE 每行均排除该点。表中 MAE 和 RMSE 的单位沿用数据标记。

| 两层 MAE 顺序 | 模型 | MAE | AE | MSPE | RMSE | 决定系数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | MO | 764.05 | 4.9483 | 1.9987 | 1272.12 | 0.0360 |
| 2 | ARIMA | 789.79 | 2.9812 | 1.0502 | 1392.16 | −0.1545 |
| 3 | SVR | 828.73 | 3.8178 | 1.4221 | 1440.30 | −0.2358 |
| 并列 | GO | 896.03 | 7.9237 | 3.2245 | 1269.72 | 0.0396 |
| 并列 | ISS | 896.03 | 7.9237 | 3.2245 | 1269.72 | 0.0396 |
| 6 | JM | 939.84 | 8.5764 | 3.4877 | 1292.66 | 0.0046 |
| 7 | GM(1,1) | 1107.01 | 8.4727 | 4.0369 | 1577.29 | −0.4820 |
| 8 | BP | 2004.15 | 4.0975 | 1.1817 | 5917.76 | −19.8613 |

在这两层同一组共同点上，MO 按 MAE 排首位，误差指标换为 RMSE 时 GO 与 ISS 并列最小。ISS 的 68 个预测都带边界估计标记，符合该序列上退化为 GO 的拟合结果。单独对经典模型用 GO 作分布诊断参考，MO 的 PLR 终值为 +6.5199，使用 68 个成对密度点。这是预测分布在该窗口中的证据，报告同时保留点预测和校准图。

### tohma 的 S 型对照

以分组观测做探索性趋势检查。111 个测试组中，Laplace 曲线在第 14 组后达到峰值 9.1764，之后 97 组单独检验得到 −15.8750，判为 `S_SHAPED`。sys1 全数据的末值为 −9.1067，判为 `GROWTH`。tohma 上 ISS 获首选，GO 作备选。在同一分组似然下，ISS 的 AIC 为 641.8545，GO 为 723.7555，用作探索性拟合证据。分组观测只有计数，保留其口径直接拟合。

### 泄漏审计

在 NTDS 的前 26 个训练点和后 5 个测试点上，固定成员 JM、GO、MO，训练段验证尾段为 4 点。以序贯似然比权重为例，测试段定权、验证尾段定权、逐步更新定权的 MAE 分别为 42.17、42.64、45.24。测试段定权在此窗口中给出更低的组合误差。最优单模型 JM 的 MAE 为 39.70，覆盖相同的 5 点。上述三种组合均未带来更低的 MAE。审计比较的是同一窗口中各权重构造的影响。

### 可靠性结论卡

用 sys1 截至观测终点的完整数据拟合 GO，示例任务时长为 1000，目标任务可靠度为 0.9。结论卡采用 200 次参数 bootstrap，种子为 0，本次失败数为 0。时间及其倒数的单位沿用 sys1 的 CPU 时间口径。

| 估计量 | 点估计 | delta 区间 | 参数 bootstrap 区间 |
| --- | ---: | ---: | ---: |
| 期望剩余错误数 | 5.93313 | 2.7322 至 12.8842 | 2.61812 至 12.5689 |
| 当前失效强度 | 0.000206523 | 0.000118605 至 0.000359612 | 0.000110399 至 0.000343467 |
| 任务可靠度 | 0.816303 | 0.705688 至 0.891723 | 0.712639 至 0.897534 |
| 达标还需的测试时间 | 18836.5 | 6450.03 至 55009.8 | 609.487 至 42760.5 |

按 GO 点估计，当前任务可靠度低于该目标。两种区间都显示追加测试时间的估计跨度较大。发布判断还取决于实际任务的时钟口径、目标以及失效强度递减假设能否继续成立。

![sys1 累计失效拟合；rlab run --dataset sys1 --models all --start 68 --tune；留出默认四分之一、滚动共同评分点](../../artifacts/submission/evidence/sys1/figures/cumulative.png)

![sys1 留出预测；rlab run --dataset sys1 --models all --start 68 --tune；留出默认四分之一、滚动共同评分点](../../artifacts/submission/evidence/sys1/figures/intervals.png)

![sys1 滚动预测对比；rlab run --dataset sys1 --models all --start 68 --tune；留出默认四分之一、滚动共同评分点](../../artifacts/submission/evidence/sys1/figures/rolling_forecasts.png)

![sys1 精度柱状图；rlab run --dataset sys1 --models all --start 68 --tune；留出默认四分之一、滚动共同评分点](../../artifacts/submission/evidence/sys1/figures/accuracy_bars.png)

![sys1 滚动残差分布；rlab run --dataset sys1 --models all --start 68 --tune；留出默认四分之一、滚动共同评分点](../../artifacts/submission/evidence/sys1/figures/residual_distributions.png)

![sys1 MO u-plot；rlab run --dataset sys1 --models all --start 68 --tune；留出默认四分之一、滚动共同评分点](../../artifacts/submission/evidence/sys1/figures/uplot_mo.png)

## 8. 结论与改进

- 在 sys1g 上，GO 报告 `NOT_IDENTIFIABLE` 且参数为空，原因是强度不递减、似然在 $`b\to0`$ 的极限处取上确界。JM 的边界拟合保持不可预测。对于线搜索异常，求解器只有在投影梯度满足收敛容差时才按收敛处理，并在结果保留说明。
- 有界过程可能给不出有限的下一间隔中位数。相应状态和缺失数保留在预测与指标表中。不同模型各自的有效点指标可以描述覆盖，但模型排序依共同点计算。
- BP 用固定随机种子，在当前环境可复跑。不同 BLAS 或库版本可能改变优化轨迹和预测值，比较时需保留运行环境及收敛状态。
- 自定义公式模型通过表达式约束和准入测试后仍需要数值求值及求解。复杂公式、重复拟合和输出大量图表都会增加运行时间。主报告的预算用标准内置模型测得，复杂公式的耗时需按具体实验测量。
- sys1 和 tohma 的数据来源与单位说明以提取元数据为准。上述结果描述各自的观测窗口及其模型假设，追加测试时间应结合实际执行环境解释。

## 9. 测试与质量保证

测试覆盖核心函数、教材黄金值、完整报告与端到端用户流程。教材基准见 `core/tests/golden/`，其中 NTDS 检查参数与预测口径，ISS 检查分组拟合和 GO 边界退化，GM 检查窗口复现与正式间隔预测。标题、数值表和 CSV 对照由报告集成测试检查。CI 包含计算核心、持久化、Web 和真实前后端冒烟，并用 import-linter 约束分层。

在本报告计算基线的 CI 中，核心测试 406 项、API 测试 137 项（含 MySQL 8）、Web 测试 44 项、真实前后端端到端测试 14 项全部通过。测试计数与日志链接见复现记录。

### 参考资料

- 张德平，《软件系统可靠性分析基础与实践（微课版）》，清华大学出版社。式号、教材页码及勘误见教材核对记录。
- 《软件可靠性分析课程设计教学课件 2026》，P13、P69、P74。引用页码按幻灯片页脚。
- 数据出处和固定上游版本见数据来源清单。
- 序贯分布诊断的文献与实现说明见PREQUENTIAL 规格。
