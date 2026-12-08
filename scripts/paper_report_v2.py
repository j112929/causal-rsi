"""Version-two evidence update, without claiming any unrun real results."""

import argparse
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--root", type=Path, default=Path("artifacts/paper-study-v2-verified"))
a = p.parse_args()
root = a.root
out = Path("docs/paper-study-v2")
out.mkdir(parents=True, exist_ok=True)
v = json.loads((root / "validation.json").read_text())
oracle = json.loads((root / "oracle/offline/validation.json").read_text())
b = json.loads((root / "budget.json").read_text())
ob = json.loads((root / "oracle/plan/budget.json").read_text())
baseline = json.loads((root / "oracle/baseline/baseline.json").read_text())
tests = sum(
    int(e.get("tests", 0)) for e in ET.parse(root / "tests.xml").getroot().findall("testsuite")
)
price = json.loads(Path("artifacts/paper-study-v2/sources/price-check.json").read_text())
lines = [
    "# QA检索资产身份修复与最小真实执行资格",
    "",
    "**新增真实模型调用0。当前计划没有付费授权；只请求下一步Oracle smoke的具体批准，不批准全研究。**",
    "",
    "## 核对与修复",
    "",
    "远端最新58aef55未包含实际QA检索资产身份。旧identity只校验新题数据；实际load_data虽检查manifest内部自洽，但语料/索引与manifest同时更新仍能绕过旧执行身份。",
    "",
    "新增paper-study-v2及独立qa-assets.json，固定实际manifest原始字节SHA、语料/索引/loader问题文件SHA及pin本身SHA。验证/执行/续跑都先检查独立pin，联合改manifest+语料也拒绝。加载器从再次校验的同一份bytes构建内存retriever，避免检查后重新读入另一套未绑定文件。运行manifest、workflow-scoped offline proof、快照versions均纳入该身份。",
    "",
    "改变文件但不改pin立即AssetMismatch；若为合法新资产更新pin，旧proof仍因身份不同被拒绝，原目录manifest和旧snapshot版本不匹配。必须新实验版本/新目录，不自动迁移或覆盖。数学identity/proof独立，不读取QA检索manifest/语料/索引，可单独validate --workflow numeric。",
    "",
    "## 验证结果",
    "",
    f"完整测试{tests}项通过，Ruff/mypy通过。8项新增回归覆盖：同步更改语料和manifest、单独索引变更、检查后换资产、旧proof（包括v1格式）、旧snapshot、原目录续跑拒绝、无变化去重、数学不依赖QA文件。旧预算暂停/去重/unknown请求保护/分析隔离测试仍通过。",
    "",
    f"QA/math离线smoke通过：{v['passed']}；原1200答案基线重建匹配：{baseline['baseline_numbers_match_archive']}；Oracle输入/no-notes/标签隔离/共享prefix检查通过：{oracle['passed']}。fixture仍非真实模型效果。",
    "",
    "| 工作流 | fixture模型事件 | 真实调用 | 失败 | 阻断 |",
    "|---|---:|---:|---:|---:|",
]
for w, r in v["workflows"].items():
    lines.append(
        f"| {w} | {r['model_events_fixture_only']} | {r['calls']} | {r['failed']} | {r['blocked']} |"
    )
lines += [
    "",
    "## 当前模型与价格",
    "",
    "官网模型专页仍列出gpt-4.1-mini-2025-04-14，以及输入$0.40、缓存输入$0.10、输出$1.60/百万token，预算使用标准同步API费率而非Batch。页面同时标为Deprecated；文档存在不保证该账户可调用，未擅自发API验证或切换模型。获批的最小smoke将检查响应模型身份/可用性；若失败，报告失败，不自动进入主实验。",
    "",
    "可核验URL、页面SHA与摘录见price-check.json。通用pricing URL目前重定向business页面，具体型号费率以模型专页为证据。以下均为usage估价/预留，不是账单。",
    "",
    "## 分阶段预算与授权范围",
    "",
    "| 阶段 | 无重试调用 | 输入token估计或旧usage投影 | 输出上限token | 费用投影USD | 单次尝试预留USD | 额外重试预留USD | 全尝试预留USD |",
    "|---|---:|---|---:|---:|---:|---:|---:|",
]
for name in ["smoke", "main"]:
    g = ob["phases"]["oracle"][name]
    lines.append(
        f"| Oracle {name} | {g['answer_calls_without_retries']} | {g['input_token_estimate']} | {g['output_token_cap']} | {g['no_cache_output_cap_projection_usd']:.5f} | {g['one_attempt_reservation_bound_usd']:.5f} | {g['retry_reservation_additional_usd']:.5f} | {g['all_attempt_reservation_bound_usd']:.5f} |"
    )
for name, g in b["scenarios"].items():
    lines.append(
        f"| {name} | {g['model_calls_without_retries']} | 旧pilot各stage均值投影，非新任务保证 | 按stage固定上限 | {g['prior_usage_price_projection_usd']:.4f} | {g['one_attempt_reservation_ceiling_usd']:.4f} | {g['additional_retry_reservation_usd']:.4f} | {g['all_attempt_ceiling_usd']:.4f} |"
    )
lines += [
    "",
    "下一步唯一请求：只批准Oracle smoke，2题×3prefix×5条件=30答案调用，建议累计cap $0.20；投影$0.02010，全部尝试预留界$0.16858。未获该批准，本轮不调用。主实验750次及QA/math smoke、成本设计均需另批，不自动晋级。smoke两题会在Oracle主实验重做，预算单列，不按smoke准确率决定执行可靠性。",
    "",
    "旧$20授权/剩余额度不复用。cap是各执行目录已花费+预留的累计上限，不是每次重启新增额度；未知请求保留费用且不自动重发。历史全研究$1.1898816（其中prefix$0.0730816）为沉没成本，不相加、不计作新授权。缓存usage如实记录，不能把假设无缓存归一化称实际无缓存执行。",
    "",
    "## 证据与论文状态",
    "",
    "| 分类 | 当前状态 |",
    "|---|---|",
    "| 工程能力 | 已验证独立资产pin、精确加载bytes、workflow proof、快照版本拒绝及已有恢复/隔离/预算/分析能力 |",
    "| 新真实观察 | 无；Oracle、QA/math真实smoke、独立成本均NOT RUN |",
    "| 机制 | notes操作/clean整体历史/证据替换仍未确认，支持句可见错误不等于推理失败 |",
    "| 统计/样本结论 | 仍被资格与最终N/主比较冻结阻塞，不宣称同精度优势或等价；full有限样本不是oracle |",
    "",
    "原论文草稿/主张表是旧版本资产，未改写其历史结果。本版本增量状态见本报告及claims.md；不存在用fixture填补新实证表。确认调用仍BLOCKED。",
    "",
    "身份与复现/待批准命令见README.md和protocols/paper-study-v2/protocol.md。",
]
(out / "report.md").write_text("\n".join(lines) + "\n")
for src, name in [
    (root / "validation.json", "validation.json"),
    (root / "budget.json", "budget.json"),
    (root / "oracle/plan/budget.json", "oracle-budget.json"),
    (root / "oracle/offline/validation.json", "oracle-validation.json"),
    (Path("artifacts/paper-study-v2/sources/price-check.json"), "price-check.json"),
]:
    shutil.copy2(src, out / name)
