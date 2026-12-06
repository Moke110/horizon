# 自动任务精准度验收

基线提交为 `032adc6`。Windows 正式桌面样例通过独立工作树的 hostrun.desktop --sample 启动，隔离的甲湾东岸工作区。窗口视口 1442 × 942 CSS 像素，缩放 125%。两条已有任务保持暂停，间隔均为 1440 分钟。

| 页面 | 修改前留存 | 相同任务数据的基线界面 | 实现后 |
|---|---|---|---|
| 列表 | [前](before-list.png) | [前，含新增任务](baseline-matched-list.png) | [后](after-list.png) |
| 新建 | [前](before-create.png) | [前，含新增任务](baseline-matched-create.png) | [后](after-create.png) |
| 编辑 | [前](before-edit.png) | [前，含新增任务](baseline-matched-edit.png) | [后](after-edit.png) |

进入「自动任务」后打开新建窗口，保存「精准度调度验收」，选择随意模式。重新打开并改为严格模式，再次打开核对严格模式仍被选中。启用和暂停状态、工作区与间隔仍显示在原任务下。列表新增精准度一行，窗口在下次执行时间之前新增精准度选择框。相同数据的补充对照使用基线版本的 SchedulePanel 重新构建，以展示三个任务。

真实计时触发记录的 schedule_id 为 `2eb6bb66-52e0-4e24-8862-67c640cf8081`，UTC 秒为 `1796554541`。该次触发生成的 task_id 为 `3b6e75cf-17f1-5c10-b8c6-b3697423fda7`，turn_id 为 `228210be-63bd-5e10-98c2-672696294f83`，两者均持久化为 strict。退出样例后轮次状态为 recovery_required。
