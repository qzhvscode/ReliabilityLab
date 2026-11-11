# 支持向量回归（ε-SVR）与 PSO 参数寻优

## 1. 假设

- 下一个失效间隔由前 m 个失效间隔决定，映射可以是非线性的；
- 落在 ε 间隔带内的偏差不计损失，因此对噪声和离群点不敏感（课件 P34）；
- 不需要失效机理假设；课件 P29 称 SVR “小样本下泛化性能好”，本项目在 sys3 上如实检验这一说法。

## 2. 数学定义（教材 6.3.2，p111–115）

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

## 3. 输入数据口径

失效间隔序列（事件数据）。样本构造与 BP 相同：输入 (x_{i−m}, …, x_{i−1})，目标 xᵢ（式 6.53）。

## 4. 参数与约束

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

## 5. 参数估计与 PSO 寻优（教材图 6.12）

- 给定 (C, σ, ε)，对偶问题用 libsvm 的 SMO 算法求解（`sklearn.svm.SVR`），这是确定性算法，结果可复现；
- **PSO**（`solvers/pso.py`，式 6.56）：

$$v_i\leftarrow w\,v_i+c_1r_1(\text{pbest}_i-x_i)+c_2r_2(\text{gbest}-x_i),\qquad x_i\leftarrow x_i+v_i$$

  - c₁ = c₂ = 2 取自教材；教材没有给出惯性权重 w，取 0.7，处于 Shi & Eberhart (1998) 建议的 0.4–0.9 区间内；
  - 20 个粒子，迭代 50 代；在 (ln C, ln σ) 空间中搜索；
  - 速度限制为区间宽度的 20%；越界粒子放回边界（这是对搜索过程的约束，不是对模型输出的修饰）；
  - 种子默认取 `FitConfig.seed`，每代最优适应度记录在 `TuningResult.history`，可用于作收敛曲线图。
- **适应度**：与 BP 相同（`TimeSeriesTuner`），在训练段内部留出最后 20% 作为验证尾段，用式 6.55 计算归一化后的平均相对误差。**测试段不参与寻优。**
- **网格对照**：C ∈ {0.1, 1, 10, 100, 1000} × σ ∈ {0.01, 0.1, 1, 10}，共 20 组，用于和 PSO 比较适应度与耗时。

## 6. 预测

与 BP 相同：`predict_next` 冻结参数做一步预测（`regression_point`），`predict` 递推多步（`recursive_point`）。负预测不截断，`reason = "negative_interval"`。

## 7. 失败状态

| 状态 | 条件 |
|---|---|
| `FAILED` | 窗口样本数少于 2m；训练段间隔全部相同；输入为分组数据；历史间隔少于 m 个 |
| `OK` | SMO 收敛（libsvm 在本问题规模下总能给出解） |

## 8. 测试（`core/tests/unit/test_svr_pso.py`）

| # | 内容 |
|---|---|
| S1 | PSO 求二维球函数最小值 < 10⁻⁶；同一种子两次结果完全相同；history 单调不增 |
| S2 | PSO 求 Rosenbrock 函数，50 代内进入 (1, 1) ± 0.05 |
| S3 | 式 6.54 把训练段 min、max 映射为 0.1、0.9；超出范围的值不截断；归一化与反变换互逆；γ = 1/(2σ²) |
| S4 | 寻优只用训练段：拟合 32 个、验证 8 个；所有试探点都在搜索框内 |
| S5 | 同一种子的 PSO 寻优结果和预测完全相同 |
| S6 | sys1（100）、sys3（25）能运行 |

## 9. 伪代码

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

## 参考文献

- Vapnik, V. N. (1995). *The Nature of Statistical Learning Theory*. Springer.
- Smola, A. J., & Schölkopf, B. (2004). A tutorial on support vector regression. *Statistics and Computing*, 14, 199–222.
- Kennedy, J., & Eberhart, R. (1995). Particle swarm optimization. *Proc. IEEE ICNN*, 1942–1948.
- Shi, Y., & Eberhart, R. (1998). A modified particle swarm optimizer. *Proc. IEEE ICEC*, 69–73.
- Pai, P.-F., & Hong, W.-C. (2006). Software reliability forecasting by support vector machines with simulated annealing algorithms. *Journal of Systems and Software*, 79(6), 747–755.

### 适应度中两类零值的记录

训练段划分后，`TuningResult` 分别记录验证尾段中原始零间隔和归一化后分母为零的数量及在训练序列中的一基位置。当前式 6.55 以归一化值为分母，沿用既有行为，仅跳过归一化后为零的点；原始零间隔未必映射为零。任务卡“实测值为 0 剔除并计数”与这一归一化口径的关系仍需明确，不能据此声称已排除所有原始零值，也不能静默改变既有排名。若全部候选适应度不可计算，错误信息中列出两类零值位置。
