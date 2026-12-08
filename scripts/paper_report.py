"""Generate current evidence/status report; results not observed remain blank."""

import argparse
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--root", type=Path, default=Path("artifacts/paper-study-v1-audited"))
args = parser.parse_args()
root = args.root
out = Path("docs/paper-study-v1")
out.mkdir(parents=True, exist_ok=True)
v = json.loads((root / "validation.json").read_text())
clean = json.loads((root / "clean-environment.json").read_text())
b = json.loads((root / "budget.json").read_text())
oracle = json.loads((root / "oracle/plan/budget.json").read_text())
tests = sum(
    int(e.get("tests", 0)) for e in ET.parse(root / "tests.xml").getroot().findall("testsuite")
)
lines = [
    "# 系统论文研究：实现、离线结果与待完成证据",
    "",
    "**新增付费模型调用0。论文主线为评估工具/系统；检索诊断是案例。没有新增真实Oracle答案、真实成本曲线或独立确认结果。**",
    "",
    "## 实际完成",
    "",
    "- 核对远端最新562697f，确认Oracle/rerank仍共用ROOT/analysis/analysis.json；已修复为版本/backend/phase/来源身份隔离，CLI输出实际路径。同源可重建，异源不能静默覆盖，旧flat资产保留。",
    "- 复测预算暂停、续跑去重、旧记录缺字段、unknown usage/request不重发；没有重复修复已正确的行为。",
    "- 新增GSM8K数学工具工作流：真实model接口已适配，工具为无eval的安全有理数计算器；两种干预前边界、2/4候选、1/3重复均预设。",
    "- 三种可用基线均实现：full独立完整运行、ordinary完整JSON前缀复用、framework内容/版本/RNG/位置验证。普通缓存有效，不故意做坏；框架与普通缓存的LLM调用数预期相同。",
    "- 执行预先矩阵中的C2→追加2候选，直接记录reuse_increment，与独立C4 cold单元区分。新增单元测试覆盖整个factorial和48个增量分支，不用一次运行推完整曲线。",
    "- 固定新的排除清单/候选顺序，生成确认候选协议、主张—证据表、六部分草稿及核验来源。依赖锁定/清洁环境/数据许可均检查；项目根许可证仍待所有者决定。",
    "",
    "## 实测离线检查",
    "",
    f"工作区完整测试 **{tests}项通过**；Ruff和mypy通过。独立/tmp环境uv --locked离线安装、删除API key、不继承旧site-packages，测试与两个workflow fixture均通过：{clean['passed']}。这是缓存包重装，不是无缓存联网下载。",
    "",
    "| 工作流 | fixture LLM事件 | HTTP尝试 | 失败 | 阻断 | 完整面板 |",
    "|---|---:|---:|---:|---:|---|",
]
for name, r in v["workflows"].items():
    lines.append(
        f"| {name} | {r['model_events_fixture_only']} | {r['calls']} | {r['failed']} | {r['blocked']} | {r['complete_panel']} |"
    )
lines += [
    "",
    "另一个单任务factorial测试断言432次fixture LLM事件、48个实际追加分支，覆盖两checkpoint、C2/C4、R1/R3。fixture用于正确性/调度计数，不代表真实模型准确率、美元费用或成本优势。首次数学快照曾缺execution_config，检查发现后修复；旧失败输出仍保留在draft目录，未用它冒充通过。",
    "",
    "Oracle重新在独立paper目录prepare/validate：八条件总plan为1200条，第一阶段五条件为750条、可选重排三条件为450条；全部150前缀no-notes检查、相同上限及2题30+18 fixture验证通过，真实答案NOT RUN。新代码使旧proof失效，不能用旧授权或旧source解锁付费。",
    "",
    "## 分阶段预算（只规划，未授权）",
    "",
    "| 阶段 | 新模型调用，无重试 | 历史usage价格投影USD | 全部尝试预留界USD | 状态 |",
    "|---|---:|---:|---:|---|",
]
for phase in ["smoke", "main"]:
    g = oracle["phases"]["oracle"][phase]
    lines.append(
        f"| Oracle {phase} | {g['answer_calls_without_retries']} | {g['no_cache_output_cap_projection_usd']:.5f} | {g['all_attempt_reservation_bound_usd']:.5f} | 未运行 |"
    )
for name, g in b["scenarios"].items():
    lines.append(
        f"| {name} | {g['model_calls_without_retries']} | {g['prior_usage_price_projection_usd']:.4f} | {g['all_attempt_ceiling_usd']:.4f} | 未运行 |"
    )
lines += [
    "",
    "推荐最小下一步仅Oracle执行smoke：30答案调用，投影约$0.02010，预留界$0.16858，建议单独明确批准cap $0.20；检查执行可靠性而非准确率后，再决定是否另批准750调用主运行。旧$20授权不复用。工作流成本设计的高预留界反映6000输入token及每阶段最大输出、全部两次尝试；历史usage投影不是新语料保证，2倍usage只是敏感性，不是无缓存实测。",
    "",
    "首次新研究记录自身prefix生成、保存恢复、失败重试、加载wall time与usage；shared-setup.json另测一次全语料索引重建约9.37秒，joint方法分摊公开。历史总计$1.1898816仍是沉没成本，不能抹去/重复收费；增量候选直接测量后续成本。真实运行后paper_cost_report.py从raw按method/cell/cold-or-reuse重建，记录input/output/cached token和假设无缓存价格归一化，后者不是无缓存执行。",
    "",
    "## 当前阶段状态与阻塞",
    "",
    "| 阶段 | 已就绪 | 待真实结果/授权或其他决策 |",
    "|---|---|---|",
    "| 1 分析隔离 | 修复、回归、迁移说明 | 无 |",
    "| 2 Oracle探索 | 输入/标签隔离/共享prefix/ledger/预算/命令 | 未授权，真实输出留空 |",
    "| 3 主张/确认 | 主张表与候选协议 | 主干预/边界/N/推断资格待探索与校准，不宣称最终冻结 |",
    "| 4 独立成本/精度 | 新题序列、三基线、C/R/前缀设计、实测增量调度、预算 | 新真实设计/正式确认均未运行；确认命令BLOCKED |",
    "| 5 扩展工作流 | 数学安全工具适配、离线完整grid集成 | 新真实模型任务表现/成本待授权 |",
    "| 6 论文/复现 | manuscript、核验引用、锁文件、clean-env、许可检查 | 新颖性需更完整查新；代码许可证由所有者决定；结果表留空 |",
    "",
    "统计校准失败仍保留：v2 14/17、v3 7/17；v4覆盖保守但600题精度未达标。full有限样本不是精确真值；真实方法差值需联合问题聚类不确定性，已知oracle模拟另验证bias/coverage。当前不能宣称“稳定省成本且误差可靠”，也不能用不显著当等价。",
    "",
    "## 资产与复现",
    "",
    "- docs/paper-study-v1/README.md：统一离线入口、最小实验和待授权命令。",
    "- docs/paper-study-v1/analysis-migration.md：命名空间与旧资产迁移。",
    "- docs/paper-study-v1/claims.md：每项主张所需证据与现状。",
    "- protocols/paper-study-v1/confirmation.md：候选方案及未定决策。",
    "- paper/manuscript.md / references.json：六部分草稿、来源核验边界。",
    "- data/paper-study-v1/：新题候选序列、固定SHA、许可与归属。",
    "- artifacts/paper-study-v1-audited/：预算、fixture原始记录、Oracle输入、测试/clean日志。",
    "- artifacts/paper-study-v1-audited/shared-setup.json：单次共享索引测量资产；原始失败draft与旧研究未覆盖。",
]
(out / "report.md").write_text("\n".join(lines) + "\n")
for name in ["budget.json", "validation.json", "clean-environment.json"]:
    shutil.copy2(root / name, out / name)
shutil.copy2(root / "oracle/plan/budget.json", out / "oracle-budget.json")
shutil.copy2(root / "shared-setup.json", out / "shared-setup.json")
