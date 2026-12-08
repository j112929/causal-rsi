# V4 bounded-contrast baseline

[中文完整报告](report.md) · [冻结协议](../../protocols/calibration-v4/protocol.md)

完成19×5000＝95000次独立离线验证，19/19场景通过覆盖率门禁；全部适用区间可用。两个固定600题场景的效果差值区间平均半宽约12.45和11.70个百分点，达到±2点目标的比例均为0。**精度门禁未通过，生产资格仍为False。**

本轮使用已有empirical Bernstein界处理零方差，并预先按56个适用指标规划5000次模拟的校准误阻断概率。覆盖率保守不代表精确nominal95%校准，也不能替代实际精度和成本证据。iid题目聚类、固定样本量、已知有界结果是必要适用条件。费用区间未验证。

81项测试、Ruff、mypy通过。旧证据/源码不变；新增付费调用0。真实独立成本对照和新题确认仍NOT RUN。

```bash
uv sync --locked --extra pilot
uv run python scripts/calibration_v4.py --tier debug --output artifacts/calibration-v4-debug
uv run python scripts/calibration_v4.py --tier validation --output artifacts/calibration-v4-validation
uv run python scripts/calibration_v4_report.py --directory artifacts/calibration-v4-validation
```

脚本拒绝冻结协议不一致、原始记录中间损坏或spec/order错误；允许恢复末行中断和复用完成场景。全部分析无需API。证据包包含原始JSONL、完整源码、脚本、协议、锁文件及报告，不包含密钥。
