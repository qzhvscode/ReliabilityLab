# SVR 算法设计文档

## 1. 问题描述与输入数据

通过 epsilon 不敏感损失实现滑窗核回归。 输入为事件间隔序列、训练段内部验证尾段。事件预测统一以失效间隔为目标；零间隔保留原值并在预处理日志记录。训练、预测、评测的时间窗口严格分离。

## 2. 基本假设

- 下一个失效间隔由前 m 个失效间隔决定，映射可以是非线性的；
- 落在 ε 间隔带内的偏差不计损失，因此对噪声和离群点不敏感（课件 P34）；
- 不需要失效机理假设；课件 P29 称 SVR “小样本下泛化性能好”，本项目在 sys3 上如实检验这一说法。

## 3. 数学原理与教材勘误

$$f(z)=\sum_j(\alpha_j^{(U)}-\alpha_j^{(L)})K(z_j,z)+b,\quad K=e^{-\gamma\|z_j-z\|^2}$$

**ε-不敏感损失**（式 6.43）：

$$L\big(y,f(x)\big)=\begin{cases}0,&|y-f(x)|\le\varepsilon\\|y-f(x)|-\varepsilon,&\text{否则}\end{cases}$$

**原始问题**（式 6.40–6.42）：

$$\min_{w,b,\xi}\ \tfrac12\|w\|^2+C\sum_{i}\big(\xi_i^{(L)}+\xi_i^{(U)}\big)\quad
\text{s.t. } -\varepsilon-\xi_i^{(L)}\le y_i-w^{\mathsf T}\varphi(x_i)-b\le\varepsilon+\xi_i^{(U)},\ \xi\ge0$$

**对偶问题**（式 6.45）：

$$\max_{\alpha}\ \sum_i y_i\big(\alpha_i^{(U)}-\alpha_i^{(L)}\big)-\varepsilon\sum_i\big(\alpha_i^{(U)}+\alpha_i^{(L)}\big)
-\tfrac12\sum_{i,j}\big(\alpha_i^{(U)}-\alpha_i^{(L)}\big)\big(\alpha_j^{(U)}-\alpha_j^{(L)}\big)K(x_i,x_j)$$

约束为 Σ(α⁽ᵁ⁾ − α⁽ᴸ⁾) = 0，0 ≤ α ≤ C。间隔带内样本的 α = 0；只有间隔带外和边界上的样本才是支持向量（式 6.46–6.49 的 KKT 条件）。

**回归函数**（式 6.51）：

$$f(x)=\sum_i\big(\alpha_i^{(U)}-\alpha_i^{(L)}\big)K(x_i,x)+b$$

**径向基核**（式 6.52）：K(xᵢ, x) = exp(−‖xᵢ − x‖² / (2σ²))。scikit-learn 把同一个核写成 exp(−γ‖xᵢ − x‖²)，因此 **γ = 1/(2σ²)**，γ 写入 `params["gamma"]`。

教材以张德平《软件系统可靠性分析基础与实践（微课版）》为依据，具体校正依教材核对报告。缩放互逆、PSO、时序验证尾段与未来扰动测试。

## 4. 参数估计与约束

| 参数 | 默认值 | 寻优范围 | 说明 |
|---|---|---|---|
| m | 5 | 固定 | 窗口宽度，教材“m 一般取 5–15” |
| C | 10 | [0.1, 1000]（对数尺度） | 惩罚因子：越大，对间隔带外的样本惩罚越重，越容易过拟合 |
| σ | 1 | [0.01, 10]（对数尺度） | 核宽度：越小，模型越复杂 |
| ε | 0.01 | 固定 | 不敏感带宽（在归一化后的 [0.1, 0.9] 尺度上） |

**归一化**（式 6.54）与反变换（式 6.57），t_min、t_max **只取自训练段**：

$$t'=\frac{0.8}{t_{\max}-t_{\min}}\,t+\Big(0.9-\frac{0.8\,t_{\max}}{t_{\max}-t_{\min}}\Big)=\frac{0.8\,(t-t_{\min})}{t_{\max}-t_{\min}}+0.1,\qquad
t=\frac{(t'-0.1)(t_{\max}-t_{\min})}{0.8}+t_{\min}$$

测试段数值可以超出 [0.1, 0.9]，不做截断。

- 给定 (C, σ, ε)，对偶问题用 libsvm 的 SMO 算法求解（`sklearn.svm.SVR`），这是确定性算法，结果可复现；
- **PSO**（`solvers/pso.py`，式 6.56）：

$$v_i\leftarrow w\,v_i+c_1r_1(\text{pbest}_i-x_i)+c_2r_2(\text{gbest}-x_i),\qquad x_i\leftarrow x_i+v_i$$

  - c₁ = c₂ = 2 取自教材；教材没有给出惯性权重 w，取 0.7，处于 Shi & Eberhart (1998) 建议的 0.4–0.9 区间内；
  - 20 个粒子，迭代 50 代；在 (ln C, ln σ) 空间中搜索；
  - 速度限制为区间宽度的 20%；越界粒子放回边界（这是对搜索过程的约束，不是对模型输出的修饰）；
  - 种子默认取 `FitConfig.seed`，每代最优适应度记录在 `TuningResult.history`，可用于作收敛曲线图。
- **适应度**：与 BP 相同（`TimeSeriesTuner`），在训练段内部留出最后 20% 作为验证尾段，用式 6.55 计算归一化后的平均相对误差。**测试段不参与寻优。**
- **网格对照**：C ∈ {0.1, 1, 10, 100, 1000} × σ ∈ {0.01, 0.1, 1, 10}，共 20 组，用于和 PSO 比较适应度与耗时。

## 5. 算法流程

~~~mermaid
flowchart TD
    A[读取可用训练数据] --> B{数据口径和样本量合格?}
    B -- 否 --> F[报告失败与原因]
    B -- 是 --> C[SMO 求解凸二次规划，PSO 寻优]
    C --> D{训练成功且参数有限?}
    D -- 否 --> F
    D -- 是 --> E[冻结参数或历史权重并预测]
    E --> G[记录状态与评分]
    F --> H[终止本次计算]
    G --> H
~~~

## 6. 伪代码和实现位置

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

## 7. 一步与多步预测

与 BP 相同：`predict_next` 冻结参数做一步预测（`regression_point`），`predict` 递推多步（`recursive_point`）。负预测不截断，`reason = "negative_interval"`。

滚动一步在时刻 i 仅使用 i 之前的实际数据；条件中位数、期望路径、回归点和递推点分别标识。

## 8. 实验图表和结果分析

数据 sys1，起点 68，每步重拟合，BP/SVR 仅在训练段内部调参。图中观测为真实间隔，预测为系统输出；指标使用共同评分点，零实测值对 AE、MSPE 按教材定义排除。

| MAE | AE（小数） | MSPE | RMSE | R² | 共同评分点 |
|---:|---:|---:|---:|---:|---:|
| 828.732 | 3.81776 | 1.42213 | 1440.3 | -0.235755 | 68 |


完整 sys1 的默认配置探索性拟合（未调参，非下表滚动模型参数）：

| 状态 | 参数（原始单位或模型内部尺度） |
|---|---|
| ok | m=5；C=10；sigma=1；gamma=0.5；epsilon=0.01；n_train=136；n_samples=131；n_support=105；scale_min=0；scale_max=6150 |


![sys1 滚动一步预测，命令 rlab run --dataset sys1 --models all --start 68 --tune](../../../artifacts/submission/evidence/model-plots/SVR.png)

该窗 MAE 低于 JM/GO，但 R² 为负且缺少预测密度。

## 9. 失败路径、边界条件与局限

| 状态 | 条件 |
|---|---|
| `FAILED` | 窗口样本数少于 2m；训练段间隔全部相同；输入为分组数据；历史间隔少于 m 个 |
| `OK` | SMO 收敛（libsvm 在本问题规模下总能给出解） |

对于任何不可用预测保留状态和原因，不能用零填补。正式排名采用严格和可比两层共同评分点，覆盖不足需单独报告。

## 10. 测试与教材校准

| # | 内容 |
|---|---|
| S1 | PSO 求二维球函数最小值 < 10⁻⁶；同一种子两次结果完全相同；history 单调不增 |
| S2 | PSO 求 Rosenbrock 函数，50 代内进入 (1, 1) ± 0.05 |
| S3 | 式 6.54 把训练段 min、max 映射为 0.1、0.9；超出范围的值不截断；归一化与反变换互逆；γ = 1/(2σ²) |
| S4 | 寻优只用训练段：拟合 32 个、验证 8 个；所有试探点都在搜索框内 |
| S5 | 同一种子的 PSO 寻优结果和预测完全相同 |
| S6 | sys1（100）、sys3（25）能运行 |

缩放互逆、PSO、时序验证尾段与未来扰动测试。 测试位于 core/tests/golden 和 core/tests/unit；使用 pytest 执行。教材回算与留出、滚动预测分别报告，避免将样本内回算视为未来预测。
