# 组合模型（ENS-EQ / ENS-MSE / ENS-VAR / ENS-PLR）

## 1. 假设与适用范围

组合模型不重新拟合任何成员，只在 H1 滚动一步预测的结果上加权。成员是已经按时间顺序拟合、并对第 `t` 个失效间隔给出一步预测的模型；组合模型本身不参与参数估计，也不使用测试段的真实值来选择成员或权重方法。

教材 6.4.1（p117–119）的四种权重：

| 方法 | 权重 | 式号 |
|---|---|---|
| 等权重 | `w_j = 1/J` | 6.60 |
| 均方误差倒数 | `w_j = D_j^(-1/2) / Σ_k D_k^(-1/2)` | 6.61 |
| 方差倒数 | `w_j = D_j^(-1) / Σ_k D_k^(-1)` | 6.62 |
| 序列似然比（动态） | `w_j(t) = PL_t^j / Σ_k PL_t^k` | 6.63 |

其中 `D_j = (1/n_j) Σ_{i<t, j 在 i 步有效} (x_i − x̂_i^(j))²`，即**按该成员自己的有效点数取平均**；`PL_t^j = Π_{i<t} f̂_i^j(x_i)`。

**为什么要取平均**：若用平方误差总和，缺预测点的成员因为求和的项少，`D_j` 会偏小，反而拿到更高权重。取平均后，同样“平均每点差 1”的成员权重相同。教材式 6.61 的 `D` 在成员覆盖一致时与总和等价，取平均是覆盖不一致时的必要修正，不改变教材在等覆盖情形下的数值。

**注意**：教材的“均方误差倒数法”实际使用的是 `D^(-1/2)`（`D` 开方后取倒数），不是 `1/MSE`。代码按教材的 −1/2 次幂实现，`D` 如上所述按有效点取平均。

## 2. 无泄漏规则（红线 4）

第 `t` 步的组合预测 `x̂_t = Σ_j w_j(t) x̂_t^(j)` 只能使用第 `t` 步之前已经观测到的信息：

- 静态方法（MSE、方差）在 `t` 步使用 `i < t` 的平均平方误差 `D_j`，等权不使用误差；
- 序列似然比在 `t` 步使用 `i < t` 的预测密度 `f̂_i^j(x_i)`；
- 第 `t` 步的真实值 `x_t` 只用于计算该步的误差或密度，供第 `t+1` 步更新权重，**不参与第 `t` 步自身的权重**；
- 前 `warmup` 步（默认 5）历史不足，统一用等权重，并在 `tuning["ensemble"]["warmup"]` 中注明；
- 成员只按事先指定的列表选择，不能根据测试段误差挑选。
- PLR 的成员集合在开始时即固定为**具备预测密度**的那些成员；没有密度的成员（GM11、BP、SVR）不进入 PLR，warmup 的等权也只在有密度的成员之间分配。若一个可用成员都没有，`combine_rolling` 抛 `ValueError`，`combine_all` 则不生成 `ENS-PLR`。

## 3. 数值实现

- 序列似然比用对数累加：`log PL_t^j = Σ_{i<t} log f̂_i^j(x_i)`；归一化用 log-sum-exp，避免长序列连乘下溢。
- `predictive_logpdf` 由各模型提供：
  - JM：指数分布，速率 `φ(N₀−i)`；EXHAUSTED 时没有密度。
  - GO、MO、ISS：`f(x)=λ(t+x)exp[−(m(t+x)−m(t))]`；GO、ISS 的有界分布是亏损分布，按原式返回，不归一化。
  - ARIMA：正态近似，均值与方差取自 `get_forecast(1)`；statsmodels 0.14 只暴露 `var_pred_mean`，代码加上 `sigma2` 作为一步预测总方差。
  - GM11、BP、SVR 没有概率模型，不提供 `predictive_logpdf`，不能参与 PLR；结果中逐个列为 `plr_excluded`。
- 成员在某一步没有有效预测（状态非 OK、点缺失或非有限）时，该步只在有效成员之间归一化权重；`RollingPoint.members` 记录实际参与的成员，`weights` 记录权重。
- 若某成员在历史步没有可用的误差/密度，静态方法在该步不把它计入权重；PLR 要求该成员在全部历史步都有有限对数密度，否则该步排除它。若没有任何可用成员，退回等权重。
- 累计平方误差为 0 的成员在该步获得全部权重；多个 0 误差成员平分权重。

## 4. 输出

- 四个组合结果的名称为 `ENS-EQ`、`ENS-MSE`、`ENS-VAR`、`ENS-PLR`，作为普通 `RollingResult` 进入 `compare_rolling`，与单模型一起参与严格层和可比层排名。
- 组合点的 `basis="ensemble"`，`point` 为加权组合值；`median`、`mean` 留空。
- `RollingResult.tuning["ensemble"]` 保存方法、实际成员（`members`）、请求的成员（`requested_members`）、warmup、被 PLR 排除的成员（`plr_excluded`）和部分参与步数（`n_steps_partial`）。对 PLR，`members` 已是排除后的成员池。

## 5. 伪代码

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

## 6. 测试

| # | 内容 |
|---|---|
| E1 | 3 成员 4 步手算：等权、`D^(-1/2)`、`D^(-1)` 的权重和组合值逐项一致 |
| E2 | 改变第 k 步实测值，第 1…k 步权重和组合预测不变，第 k+1 步之后变化 |
| E3 | 两个成员的密度一个始终更高，PLR 权重单调上升；对数累加与直接连乘一致 |
| E4 | 某步成员缺失，其余成员权重和为 1，并记录参与成员 |
| E6 | PLR 只保留有密度的成员，warmup 的等权也不含无密度成员；`members` 与 `plr_excluded` 记录正确 |
| E7 | 误差按有效点取平均：两个成员每点都差 1，其中一个缺两个预测点，权重仍为各 0.5（若用总和，缺点的成员会拿到约 0.63） |
| E5（slow） | sys1，n₀ = 68：四种组合与 8 个单模型一起排名，输出严格层与可比层表 |
