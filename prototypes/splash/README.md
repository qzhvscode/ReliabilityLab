# 进入工作台过渡动画 · 独立演示

`splash-demo.html` 是单文件演示，直接双击用浏览器打开即可，不依赖网络和业务代码。

- 底部模拟介绍页最后一屏，点“打开工作台”播放动画。
- 演示系统在 15173 端口运行时，结尾显现的是真实工作台 `/questions`，否则显示模拟工作台。
- 顶部调试栏只在演示里有：重播 (R)、0.5x 慢放、配色切换、文案切换、模拟减弱动效、回到展示页。
- 播放中按 Esc、空格，或点右下角 Skip 可跳过。
- 节奏、文案、配色都在文件开头的 `CONFIG` 里。

## 手写字形

手写阶段用的是单线连笔字体 EMS Allure 的笔画骨架（`EMSAllure.svg`，来自 npm 包 `hersheytext` 2.0.0）。
该字体由 Sheldon B. Michaels 制作，Windell H. Oskay 转为 SVG，衍生自 Rob Leuschke（TypeSETit）的 Allura，
按 SIL Open Font License 1.1 发布。

改动字体或要加字符时运行：

```
python make_glyphs.py
```

脚本会把字形数据写回 `splash-demo.html` 里 `GLYPHS-BEGIN` 和 `GLYPHS-END` 之间。
