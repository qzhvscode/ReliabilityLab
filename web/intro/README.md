# 介绍页

滚动式 3D 介绍页，地址是 `/intro.html`，从工作台导航的“介绍”进入。需要浏览器支持 WebGL，不支持时显示图文版。

本目录只存源码。打包结果是 `web/public/intro.html`，随仓库提交，启动工作台时不需要安装这里的依赖。

- 画面由 Three.js 实时渲染，没有使用视频或图片素材。柱顶数字是间隔秒数，每道刻痕 100 秒。显卡较慢时会自动降低渲染分辨率。
- 数据是一次 sys1 滚动一步评测（八个模型）的真实结果，保存在 `src/data.json`。它是固定快照，不随数据库变化。更新方法：启动演示系统后运行 `python fetch-data.py [后端地址] [实验编号]`。
- 修改 `src/` 后重新打包：`npm ci`，然后 `npm run build`。不要直接修改 `web/public/intro.html`。
- 标题是场景里的立体字，文案在 `src/type.js`。改标题后先运行 `python fetch-glyphs.py` 取字形（需要 fonttools），再重新打包。
- `src/page.html` 中的同一份文案留给读屏软件和不支持 WebGL 的浏览器，修改时请同步。

第三方内容：Three.js（MIT）；标题字形取自 Noto Serif SC（SIL Open Font License 1.1）。
