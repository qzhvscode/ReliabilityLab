# 任务卡

本项目由学生本人主导，借助 AI 辅助开发：Claude 负责总体方案与代码审查，GPT 负责 Python 计算核心与后端，Gemini 负责前端。所有需求决策、验收和合并由学生本人完成。协作规则见 [`AGENTS.md`](../../AGENTS.md)。

每张任务卡自包含背景、改动范围、接口、验收条件和测试命令，由用户转交给对应的 AI 执行。卡号格式：GPT 为 `T<周>.<序号>`，Gemini 为 `G<周>.<序号>`，对应 GitHub Issue。

| 周 | 文件 | 执行者 |
|---|---|---|
| W1 | [W1_GPT_任务卡.md](W1_GPT_任务卡.md) | GPT |
| W2 | [W2_GPT_任务卡.md](W2_GPT_任务卡.md) | GPT |
| W3（一） | [W3_GPT_任务卡.md](W3_GPT_任务卡.md)：ISS、ARIMA、BP、SVR | GPT |
| W3（二） | [W3_GPT_任务卡_二.md](W3_GPT_任务卡_二.md)：GM(1,1)、H1 滚动评测、MySQL、FastAPI | GPT |
| W4 | [W4_GPT_任务卡.md](W4_GPT_任务卡.md)：组合模型、H5 泄漏审计、四类图、HTML 报告 | GPT |
| W5 | [W5_GPT_任务卡.md](W5_GPT_任务卡.md)：H2 模型推荐、H3 预测质量诊断、似然曲面、Web 接口 | GPT |
| W5 | [W5_Gemini_任务卡.md](W5_Gemini_任务卡.md)：Web 脚手架、数据页、建模页 | Gemini |
| W6 | [W6_GPT_任务卡.md](W6_GPT_任务卡.md)：H4 可靠性结论卡、对比 / 诊断 / 结论接口 | GPT |
| W6 | [W6_Gemini_任务卡.md](W6_Gemini_任务卡.md)：Web 对比页、诊断页、结论卡页 | Gemini |
| W7 | 未单独发卡：第 7 周前五批功能由 Claude 直接实现，见 PR #81–#85 | Claude |
| W7–W8 | [W7-W8_GPT_任务卡.md](W7-W8_GPT_任务卡.md)：进度记录、课程报告、第六批功能、AI 助手、AI 模型推荐（T7.17）、发布；Claude 验收 | GPT |
