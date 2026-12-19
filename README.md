# 从遥操作到视觉语言动作模型：SO-ARM101 木鱼实验

本项目用 SO-ARM101、双摄像头和 LeRobot 记录同一项任务的多次实验。机械臂需要找到木槌、拿起、敲三下、放回并归位。

## 2026-12-18 · 从 A4 纸标定、三维重建到真机操作

**[XLaC 专栏 · 再让机械臂敲木鱼，Astra 6.3 空间能力大增，我看到了 RUA 路线的希望](https://oopslink.github.io/so-arm101/10-xlac-astra.html)**

以 A4 纸为尺度参照，结合 8 张照片、木鱼高度和机械臂模型，7 分 49 秒建出两套可加载的三维场景。文章配有实拍与重建图，并与 9 月的真机操作对照。

| 实验日志 | 现场结果 |
| --- | --- |
| [JEPA](https://oopslink.github.io/so-arm101/07-jepa-log.html) | 8 次执行调试、5 轮 INTACT 试验。2 轮从板上提起木槌，完整三击任务未通过。 |
| [Skydive](https://oopslink.github.io/so-arm101/08-skydive-log.html) | 14 组请求，现场未完成。保留逐次提示和可核实的双摄画面、抓点偏差与中断记录。 |
| [Codex 与 Astra 6.3](https://oopslink.github.io/so-arm101/09-codex-log.html) | 两轮可见抓起、下敲、回提和放回。回程中板位均有变化，第二轮保持摆位的要求未达成。 |

[专栏原稿](docs/10-xlac-astra.md) · [关键帧与公开数据表](docs/assets/muyu-20261218/) · [JEPA 原文](docs/07-jepa-log.md) · [Skydive 原文](docs/08-skydive-log.md) · [Codex 原文](docs/09-codex-log.md)

**2026-12-16 · JEPA 真机复现失败。** 五轮 Platonic INTACT 调试中，两轮提起木槌。没有一轮确认完成三次敲击、放回和归位。

[双摄实验报告](https://oopslink.github.io/so-arm101/06-jepa-so101-20261216.html) · [报告原文](docs/06-jepa-so101-20261216.md) · [训练适配与实验数据](experiments/jepa-20261216/) · [9 月 π₀ 成品演示](docs/assets/demo.mp4)

## 技术文档

1. **[知识总结和经验分享](docs/01-beginner-guide.md)**：以敲木鱼实验为线索，梳理SO-ARM101、LeRobot和VLA的基本原理，分享环境、校准、采集、训练和部署中的选择与教训，附配置和命令参考。
2. **[Codex 辅助实验记录](docs/02-experiment-log.md)**：按实验顺序复盘三轮模型迭代、真实截图、关键错误、证据与解决方案。

3. **[零基础仿真建模指南](docs/03-simulation-modeling-guide.md)**：从实物尺寸、坐标、MJCF 几何与双相机，到 Mac 运行、物理接触抓握和模型验证，解释当前场景的实现。

## 配套材料

- [脚本使用说明](scripts/README.md)：批量采集、检查、合并、发布校验、日志整理和离线诊断。
- [环境配置模板](config/lab.env.example)：集中填写设备路径、数据目录和仓库名称，不含密钥。
- [证据与复现范围](evidence/README.md)：区分历史实操、新整理脚本和未验证结论。

记录日期：2026-09-12。实验主线为Python 3.12 / LeRobot 0.6.1；不是适用于所有版本和所有机械臂的一键安装包。[只读核验](evidence/spark-readonly-audit.md)记录了实际环境、批编码补丁、数据数值检查和历史动作曲线；这些检查没有重新执行采集、训练或真机动作。

最重要的结论：**模型不是一个权重文件。训练生成的前后处理配置、归一化统计、tokenizer 和关节语义必须一起正确部署。** 本次“零位不动”的关键故障来自打包覆盖了后处理配置，而非已证明的“模型没学会”。

本仓库不包含模型权重、原始训练数据、标定文件或任何登录凭据。真机动作需要现场监护；不能把文档命令当成碰撞保护系统。

## 仿真强化学习实验

[simulation/](simulation/README.md) 提供基于官方 SO-101 MuJoCo 模型的单次敲击环境、脚本验证、PPO 训练和视频评估。当前演示支持虎头木鱼与物理接触抓握，RL 训练仍是历史固定持槌基线，验证范围见 [仿真验证记录](simulation/VALIDATION.md)。

## 2026-09-17 GPT-6 Astra 直接驱动机械臂实验

[实验报告与训练示教对照](https://oopslink.github.io/so-arm101/04-direct-control-experiment-20260917.html) · [统计与证据](reports/direct-control-20260917/)
