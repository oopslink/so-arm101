# SO-ARM101 敲木鱼 · 2026-12-16

**真机复现失败。** [图文报告和双摄回放](https://oopslink.github.io/so-arm101/06-jepa-so101-20261216.html)记录了五轮调试的起点、动作和结束原因。这里保留训练适配、离线摘要、证据导出方法与手动调试用的界面和录像组件。原始训练集、设备配置、模型权重、远程接入和真机驱动保留在实验环境。

## 用公开材料核对数字

在本目录执行 `python3 verify.py`。只需 Python 标准库。脚本从 [measurements.json](records/measurements.json) 复算动作历史对照的误差变化、底座反向的轨迹编号、开度匹配范围、五轮下发和存档数量。它检查已导出的摘要，无法从摘要重新推理或认定物理接触。

- `test_mae` 按每步每轴的绝对误差除以训练集对应轴最大绝对增量再求平均。输入是八条留出示教的原图与实测状态。每五帧推理一次，最后一组只计轨迹内的有效步。model 反馈自身预测，teacher 反馈上一组实测增量。previous_delta 把上一帧实测增量重复五次，起步用零。
- `pregrasp_pan` 以开度首次在随后 15 帧内下降超过 5 个百分点的帧为参考，统计之前 30 帧的底座增量之和，单位为度。
- `training` 的首次合爪按肩角超过 50°、前 45 帧开度曾达到 6%、当前开度降至 5.2% 及以下定位。reopen 表示随后第 5 至 120 帧内开度超过 6%。matched_g 为接近 10.3% 的开度，matched_x 是在该帧腕图第 74 至 81 行、第 35 至 80 列内估计的木色像素列中位数。定位失败记为 null。像素坐标从 0 开始。
- `trials` 的 writes 只计已下发步数。last_write_s 是最后一行的相对时间。未记录的正式控制时长保留 null。samples 中的 frame 为从 0 开始的动作行号。
- `task_progress.py` 是离线任务判据原型。真机没有为它提供独立的接触信号。报告的结论依据双摄取样、动作日志和结束状态。

保有原始归档和 FFmpeg 的环境可运行 `python3 export.py /path/to/runs`。输入为 intact/run01 下的 result、audit、coverage/report 及 lerobot_jepa 下五轮 trial-intact 目录。它会覆写本目录的公开摘要和 [双摄素材](../../docs/assets/jepa-20261216/)，不连接相机或电机。

## 训练适配

[上游代码 fe5a803](https://github.com/vanwayplus/open_solved_jepa/tree/fe5a80305fbfded21a6a9d4c81e4aad59253b38d) 的 dataset.py、train.py 经修改后收在 [so101/adapter](so101/adapter/)，保留上游 MIT 许可。so101_train.py 负责从实测状态构造六维增量。split.json 由 NumPy default_rng(42) 打乱 80 个编号后在第 64、72 条处分割生成。

在独立的上游工作副本中按其说明安装依赖并准备 third_party/SADL。将本目录下的 so101 复制到该副本根目录。还需 pandas、PyArrow、OpenCV、CUDA 训练环境、原始双摄 LeRobot 数据和本地 SigLIP 模型。数据路径见 cache.py，文本权重目录为 runs/intact/weights/siglip。在上游副本根目录执行以下离线步骤，输出目录须为新目录。

```sh
(cd so101 && python3 cache.py)
PYTHONPATH="$PWD/src" python3 so101/adapter/so101_train.py runs/intact/new-run --steps 2200
```

这里归档的是实验代码与结果。公开材料支持复核报告中的统计，重新训练还依赖上述本地输入和上游库版本。

## 手动调试组件

[manual/console](manual/console/) 保留网页前端，包含双摄、六轴点动、相对数组、回车执行和录像。它依赖实验室本机服务注入的会话令牌与 /frame、/control、/recording 接口。GitHub Pages 只展示实验材料。录像模块 [arm_recording.py](manual/arm_recording.py) 保存 dual.mp4、frames.jsonl、commands.jsonl 和 session.json。装有 PyAV、Pillow 的环境可执行 `python3 -m unittest discover -s manual`，使用合成画面和模拟读数。
