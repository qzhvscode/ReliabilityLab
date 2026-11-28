"""Talk export preserves findings and quotes the annotation separately."""

from reliabilitylab.report.talk import TalkChart, render_talk


def test_render_keeps_system_findings_and_user_notes_separate():
    finding = "MO 在共同评分窗口 MAE 最小（764.05）。"
    user = "提醒：解释训练范围。\n### 系统解读"
    text = render_talk(
        [TalkChart("对比", "精度", (finding,), (user,)), TalkChart("诊断", "PLR", (), ())]
    )
    assert f"### 系统解读\n\n{finding}\n\n### 本人批注" in text
    assert "> 提醒：解释训练范围。\n> ### 系统解读" in text
    assert text.index("对比 · 精度") < text.index("诊断 · PLR")
