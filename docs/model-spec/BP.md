# BP 神经网络（多层感知器）

## 1. 假设

- 下一个失效间隔由前 d 个失效间隔决定，映射关系可以是任意非线性的；
- 不需要失效机理假设，规律完全从数据中学习（教材 6.3，p106）；
- 训练段与测试段来自同一个过程（同一种测试强度和时钟）。

## 2. 数学定义（教材 6.3.1，式 6.28–6.35，p107–109；图 6.7）

三层前馈网络：输入层 d 个节点、隐含层 k 个节点、输出层 1 个节点。

$$y_j=f\Big(\sum_{i=1}^{d}v_{ij}x_i+b_j\Big),\quad f=\tanh\qquad\text{（隐层，式 6.28–6.29）}$$

$$O=\sum_{j=1}^{k}w_jy_j+c\qquad\text{（输出层，线性 purelin，式 6.30）}$$

$$E=\tfrac12\,(d-O)^2\qquad\text{（误差函数，式 6.31–6.33）}$$

教材的权值按梯度下降更新（式 6.34–6.35：Δw = ηδy）。本实现用 L-BFGS 拟牛顿法最小化同一个平方误差加 L2 正则项（α = 10⁻⁴，sklearn 默认值），理由见第 5 节。

**样本构造**（课件 P32，教材表 6.6）：第 i 个样本的输入为 (x_{i−d}, …, x_{i−1})，目标为 xᵢ，其中 xᵢ 是第 i 个失效间隔。

## 3. 输入数据口径

失效间隔序列（事件数据）。教材例题预测的是失效时刻，本项目统一预测失效间隔（RFC 的 H1 主靶）；需要和教材对照时，用“上一次失效时刻 + 预测间隔”换算成时刻。

## 4. 参数与约束

| 参数 | 默认值 | 说明 |
|---|---|---|
| d | 5 | 窗口宽度，即输入节点数。教材：“d = 5 时能达到较好的预测效果” |
| k | 10 | 隐层节点数 |
| seed | `FitConfig.seed` | 权值初始化种子，写入 `params["seed"]` |
| max_iter | 5000 | L-BFGS 最大迭代次数 |

**归一化**：输入和输出都用**训练段**间隔的最小值 lo、最大值 hi 线性映射到 [−1, 1]（与 tanh 的值域一致）：

$$x'=\frac{2(x-lo)}{hi-lo}-1,\qquad x=\frac{(x'+1)(hi-lo)}{2}+lo$$

测试段数值可以超出 [−1, 1]，不做截断。lo、hi 写入 `params` 供核查。

## 5. 参数估计方法

- `sklearn.neural_network.MLPRegressor(hidden_layer_sizes=(k,), activation="tanh", solver="lbfgs")`；
- **为什么用 L-BFGS 而不用随机梯度下降**：失效数据样本少（几十到一百多个窗口样本）。L-BFGS 是全批量的确定性算法，同一种子结果完全可复现，收敛判定也明确。课件 P33 示例用默认的 Adam 优化器并取 max_iter = 2000；在本项目的数据上，L-BFGS 需要约 3000 次迭代才收敛，因此默认取 5000，不通过加大正则项来强行收敛；
- **超参数寻优**（`solvers/tuning.py`，算法层）：在训练段内部按时间顺序留出最后 20% 的间隔作为验证尾段。每组候选在前 80% 上训练，再对验证尾段逐点做一步预测，用教材式 6.54–6.55 计算适应度：

$$f=\frac1m\sum\left|\frac{\hat t'_i-t'_i}{t'_i}\right|,\qquad t'=\frac{0.8\,(t-t_{\min})}{t_{\max}-t_{\min}}+0.1$$

其中 t_min、t_max 只取自前 80% 的训练部分。网格为 d ∈ {3, 4, 5, 6, 8}、k ∈ {5, 10, 20}。选出最优组合后，用整个训练段重新训练。**测试段不参与寻优的任何环节**（AGENTS.md 红线 4）。命令行用法：`rlab board course <数据> ... --tune`。

## 6. 预测

| 方法 | 做法 | basis |
|---|---|---|
| `predict_next(history)` | 取 history 最后 d 个间隔，冻结权值做一步预测 | `regression_point` |
| `predict(steps)` | 每步把上一步的预测值放进窗口，递推 | `recursive_point` |

负预测不截断，`reason = "negative_interval"`；历史间隔少于 d 个时返回 `FAILED`。

## 7. 失败状态

| 状态 | 条件 |
|---|---|
| `FAILED` | 窗口样本数少于 2d；训练段间隔全部相同（无法归一化）；输入为分组数据 |
| `NOT_CONVERGED` | L-BFGS 在 max_iter 内未收敛（sklearn `ConvergenceWarning`），此时预测返回 `NOT_FITTED` |

## 8. 测试与教材对照（`core/tests/unit/test_bp_tuning.py`）

| # | 内容 |
|---|---|
| B1 | 同一种子两次拟合的预测完全相同；换种子后不同 |
| B2 | 把测试段改成 10⁶，归一化参数、训练损失和预测都不变 |
| B3 | 寻优时模型见到的序列长度始终小于训练段长度 |
| B4 | 输出为负时保留负值，并标记 `negative_interval` |
| B5 | 样本不足、间隔全部相同时返回 `FAILED` |
| B6 | sys1（100 个训练间隔）、sys3（25 个）能运行 |

**与教材表 6.7（p110）对照**（hydraulic45，前 40 次失效即 35 个窗口样本训练，后 5 个检验，与教材的划分相同；d = 5，k = 10，种子 0）：

| 失效序号 | 实测时刻 | 教材 BP | 本项目 BP |
|---|---|---|---|
| 41 | 3908 | 3893.06 | 3952.55 |
| 42 | 3920 | 3917.43 | 3928.03 |
| 43 | 3950 | 3933.89 | 3949.87 |
| 44 | 3975 | 3950.71 | 3950.91 |
| 45 | 3982 | 3967.52 | 3982.74 |
| MAE | | 14.48 | 15.51 |

两者误差量级相同，**不能逐值复现**，原因有三：
1. 神经网络的结果依赖权值初始化，教材没有给出种子；
2. 教材建的是“失效时刻 → 失效时刻”的映射，本项目建的是“间隔 → 间隔”；
3. 教材文中写“输入层 6 个节点、两个隐层分别 500 和 300 个节点”，与 d = 5 的窗口描述不一致，而且 35 个样本训练 15 万个以上的权值会严重过拟合。本项目采用课件 P33 的单隐层结构。

## 9. 伪代码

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

## 参考文献

- Rumelhart, D. E., Hinton, G. E., & Williams, R. J. (1986). Learning representations by back-propagating errors. *Nature*, 323, 533–536.
- Liu, D. C., & Nocedal, J. (1989). On the limited memory BFGS method for large scale optimization. *Mathematical Programming*, 45, 503–528.
- Karunanithi, N., Whitley, D., & Malaiya, Y. K. (1992). Prediction of software reliability using connectionist models. *IEEE Transactions on Software Engineering*, 18(7), 563–574.
