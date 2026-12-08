# 分析输出隔离与迁移

原v2 CLI对Oracle/rerank都使用ROOT/analysis/analysis.json，确有覆盖风险。现在两个CLI和共享分析器写到：

```
ROOT/analysis/<experiment-version>/<backend>/<phase>/<run-identity>/analysis.json
```

run-identity由manifest hash和raw目录的绝对来源路径生成。source.json记录完整身份；同源续跑后重建可更新该来源的结果，并记录raw_revision hash。不同阶段/backend/version/物理运行来源写到不同目录；未知身份资产或source.json不符则拒绝覆盖。单独拷贝同一raw到另一个目录被视为新来源，这是迁移时的预期行为。

CLI会输出analysis_path。旧ROOT/analysis/analysis.json不会移动、删除或改写；不要手工将它覆盖到新目录。旧raw可按下面方式生成新的只读重建结果，不需API或新模型调用：

```bash
uv run python scripts/diagnose_retrieval_v2.py --output artifacts/new-analysis analyze \
  --raw-dir /path/to/oracle/raw
uv run python scripts/diagnose_retrieval_v2.py --output artifacts/new-analysis analyze \
  --raw-dir /path/to/rerank/raw
```

新增回归依次分析两个阶段、检查两份文件/身份、同源重建、拷贝来源新目录以及旧flat资产保留；预算暂停、续跑去重、旧缺耗时/usage兼容仍在测试中。执行代码身份已变化，旧offline proof不会自动解锁当前付费执行。请在新输出目录重新prepare/validate；旧协议/归档/结果仍保持原样。
