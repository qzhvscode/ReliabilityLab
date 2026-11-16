# 差分整合自回归移动平均模型（ARIMA）

## 1. 假设

- 失效间隔序列经过 d 阶差分后平稳（均值、方差不随时间变化）；
- 差分后的序列是过去观测值与随机误差的线性组合；
- 误差 εₜ 独立同分布于 N(0, σ²)，即白噪声；
- 不需要失效机理假设（教材 6.2，p101）。

## 2. 数学定义（教材 6.2.1，式 6.7–6.10，p101）

设 Yₜ 为失效间隔，Xₜ 为 Yₜ 的 d 阶差分（一阶差分 Xₜ = Yₜ − Yₜ₋₁），则 ARIMA(p, d, q) 为

$$X_t=\varphi_1X_{t-1}+\cdots+\varphi_pX_{t-p}+\varepsilon_t-\theta_1\varepsilon_{t-1}-\cdots-\theta_q\varepsilon_{t-q}\qquad(6.7)$$

- q = 0 时为 AR(p)（式 6.8）；
- p = 0 时为 MA(q)（式 6.9）；
- d = 0 时为 ARMA(p, q)（式 6.10）。

d = 0 时模型带常数项（相当于教材的零均值化后再加回均值），d ≥ 1 时不带常数项。

**平稳与可逆条件**（式 6.13、6.14）：φ(B) = 1 − Σφⱼ Bʲ = 0 和 θ(B) = 1 − Σθⱼ Bʲ = 0 的根都在单位圆外。

## 3. 输入数据口径

失效间隔序列（事件数据），按时间顺序。至少 20 个间隔，否则返回 `FAILED`。零间隔原样保留，不取对数（ADR-004）。

## 4. 参数与约束

| 参数 | 取值 | 选择方式 |
|---|---|---|
| d | 0, 1, 2 | 第一步平稳性检验 |
| p, q | 0–3 | 第三步按 AIC 定阶 |
| φ, θ, 常数项, σ² | 实数 | 精确极大似然（状态空间 Kalman 滤波，statsmodels） |

## 5. 建模步骤（课件 P43，教材图 6.2）

**① 平稳性检验。** 依次尝试 d = 0、1、2，取差分后序列 ADF 检验 p < 0.05 的最小 d（课件 P48）。同时报告教材使用的游程检验（p101）：

$$Z=\frac{R-E[R]}{\sqrt{\operatorname{Var}[R]}},\quad
E[R]=\frac{2n_1n_2}{n_1+n_2}+1,\quad
\operatorname{Var}[R]=\frac{2n_1n_2(2n_1n_2-n_1-n_2)}{(n_1+n_2)^2(n_1+n_2-1)}$$

其中 n₁、n₂ 分别是位于中位数上方、下方的值的个数，R 为游程数；等于中位数的值不计入。\|Z\| < 1.96 视为平稳。两种检验结论不一致时，以 ADF 定 d，游程统计量写入 `params["runs_z"]` 供报告讨论。

**② 模型识别。** 计算差分后序列的 ACF、PACF（式 6.11、6.12），保存在 `ARIMA.acf`、`ARIMA.pacf` 中供作图。按教材表 6.2 的截尾、拖尾规则人工辅助判断，**不用于自动定阶**，避免主观判断进入程序。

**③ 参数估计与定阶。** 对 16 个 (p, q) 组合逐一做极大似然估计，取 AIC = −2 ln L + 2k 最小者（课件 P46）；同时记录 SC（BIC = −2 ln L + k ln n）。两者选择不一致时按 AIC，并在 warnings 中注明。

**④ 模型检验。**
- 平稳性与可逆性：检查 AR、MA 特征根的模是否都大于 1，不满足时在 warnings 中注明；
- 残差白噪声：Ljung–Box 检验，滞后阶数取 min(10, n/5)。p < 0.05 时在 warnings 中注明“残差非白噪声”。

## 6. 预测

| 方法 | 做法 | basis |
|---|---|---|
| `predict_next(history)` | 用**已估计的参数**对 history 的间隔序列做 Kalman 滤波，再预测 1 步（`results.apply(endog, refit=False)`），不重新估计参数 | `regression_point` |
| `predict(steps)` | 从训练段末尾递推预测（`results.forecast`），即每步用前一步的预测值作为输入 | `recursive_point` |

点预测是条件期望，可能为负。**负值不截断**，`reason = "negative_interval"`，评测表的 `n_negative` 列计数。

### 预测分布（正态近似）

`predictive_logpdf(history, x)` / `predictive_cdf(history, x)` 用正态分布近似下一间隔：

- 均值：`results.apply(history.intervals, refit=False).get_forecast(1).predicted_mean`；
- 方差：statsmodels 0.14 只提供 `var_pred_mean`（预测均值的方差），代码加上模型参数 `sigma2` 作为含新息的一步预测总方差；若未来版本提供 `var_pred`，优先使用 `var_pred`；
- 这是**近似**，不是 ARIMA 的精确预测分布；正态分布允许负值，代码不截断。该接口只用于组合模型的序列似然比和第 5 周的预测质量诊断，不改变点预测与指标。

## 7. 失败状态

| 状态 | 条件 |
|---|---|
| `FAILED` | 间隔数少于 20；所有 (p, q) 组合都拟合失败；输入为分组数据 |
| `NOT_CONVERGED` | 选中阶数的优化出现 statsmodels `ConvergenceWarning`，此时预测返回 `NOT_FITTED` |
| `OK` | 其余情况。特征根、白噪声检验不通过时状态仍为 OK，但在 warnings 中注明，由报告解读 |

## 8. 阶数选择的收敛约束

AIC 只在**真正到达极大值**的拟合之间可比。statsmodels 的默认优化器（L-BFGS）在近乎确定性的间隔序列上（典型是几何衰减）经常报 `ConvergenceWarning`，而这条警告在 Windows 与 Linux 上并不一致——同一序列可能一边收敛、一边不收敛，进而让推荐结果随平台变化。

因此阶数选择按两条规则收紧：

1. **只在已收敛的候选里比较 AIC/SC**；只有全部候选都未收敛时，才退回 AIC 最小值，并把状态记为 `NOT_CONVERGED`。
2. 默认优化器报 `ConvergenceWarning` 的阶，用 **Nelder-Mead 单纯形重试一次**；重试后不再报该警告且 AIC 有限，就按已收敛处理。

`Candidate` 仍完整保留每个 (p, q) 的 AIC、BIC 与收敛标记，`_select_best()` 返回 `(best_by_aic, best_by_bic, any_converged)`。测试 A7 覆盖选择规则，A8 是几何衰减序列的回归测试（这条序列在 CI 上曾经从 `OK` 掉成 `NOT_CONVERGED`）。

## 9. 测试（`core/tests/unit/test_arima.py`）

教材的 ARMA(1,1) 例题（X′ₜ = −0.3114X′ₜ₋₁ + εₜ − 0.6966εₜ₋₁，p104）所用的 160 组数据书中没有给出，无法做黄金测试。改用结构已知的仿真数据：

| # | 数据 | 检验内容 |
|---|---|---|
| A1 | AR(1)，φ = 0.6，n = 500 | d = 0，含 AR 项，φ̂ 在 0.6 ± 0.1 内（实测 0.558） |
| A2 | 随机游走，n = 300 | d = 1 |
| A3 | 白噪声，n = 300 | SC 选中 (0, 0)，Ljung–Box p > 0.05。AIC 选中 (0, 0, 3)，体现 AIC 在小样本上过度拟合的已知倾向（Hurvich & Tsai, 1989） |
| A4 | 游程检验手算例 | 见 `test_stationarity.py` |
| A5 | 冻结参数 | `predict_next` 前后参数不变 |
| A6 | sys1 前 100 个间隔 | 能运行，检验统计量均为有限值 |
| A7 | 构造候选（含 AIC 更小的未收敛拟合） | 选中已收敛候选中 AIC 最小者；全部未收敛时才退回 AIC |
| A8 | 几何衰减 `geomspace(500, 1, 40)` | 状态为 `OK`（Nelder-Mead 重试生效） |

## 10. 伪代码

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

## 参考文献

- Box, G. E. P., Jenkins, G. M., Reinsel, G. C., & Ljung, G. M. (2015). *Time Series Analysis: Forecasting and Control* (5th ed.). Wiley.
- Dickey, D. A., & Fuller, W. A. (1979). Distribution of the estimators for autoregressive time series with a unit root. *JASA*, 74(366), 427–431.
- Wald, A., & Wolfowitz, J. (1940). On a test whether two samples are from the same population. *Annals of Mathematical Statistics*, 11(2), 147–162.
- Ljung, G. M., & Box, G. E. P. (1978). On a measure of lack of fit in time series models. *Biometrika*, 65(2), 297–303.
- Akaike, H. (1974). A new look at the statistical model identification. *IEEE TAC*, 19(6), 716–723.
- Schwarz, G. (1978). Estimating the dimension of a model. *Annals of Statistics*, 6(2), 461–464.
- Hurvich, C. M., & Tsai, C.-L. (1989). Regression and time series model selection in small samples. *Biometrika*, 76(2), 297–307.
