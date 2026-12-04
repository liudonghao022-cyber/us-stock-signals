1. 不要当舔狗
2. 记得 git commit

---

## git 工作流（强制）

**每完成一个独立改动就提交一次**，不要攒。改 3 个互不相关的东西 = 3 个 commit。

### 提交前必做

```bash
python scripts/git_snapshot.py     # 刷新 DATA_STATE.md 数据指纹
git add -A && git commit -m "..."  # 代码 + 指纹一起提交
```

如果这次改动**没有重跑脚本**（纯改代码/文档），指纹不会变，照样提交 —— DATA_STATE.md 显示数据仍是旧版本产物，这本身就是有用信息。

### commit message 格式

```
<动词>: <改了什么> —— <效果>

原因: ...
验证: <跑了什么校验，结果如何>
```

例子：

```
feat: 每日精选加过热门槛 r5<=15% 距MA60<=25%

原因: TARS 2026-09-08 五日涨 17.5% 仍被选中，候选池只有 gain60<=40% 一条位置约束
验证: 定稿 10975 条 dm 最大 24.99%，逐条重算 r5>15% 命中 0 条
```

### 回滚

```bash
git log --oneline                  # 找到目标 commit
git revert <hash>                  # 推荐：生成反向 commit，历史可追溯
git reset --hard <hash>            # 危险：丢弃之后所有提交，仅本地未推送时用
```

**回滚代码后必须处理数据**：

```bash
python scripts/git_snapshot.py --check
```

- 输出「全部一致」→ 数据与回滚后的代码配套，直接用
- 输出「变了 / 缺失」→ 数据是另一版脚本的产物，按改动涉及的脚本重跑
  （每日精选 4 步：`build_candle_feat` → `run_daily_model` → `predict_live` → `build_daily_model_dashboard`，
  最后 `build_dashboard` 重建 K 线标记）

### 不纳入版本控制的东西

`data/`（行情 443M）、`dashboard/data/`（K线 662M）、`output/*.csv|npz|xlsx|png`（310M）全部忽略，
理由见 `.gitignore` 注释。这些都能用脚本重建，靠 DATA_STATE.md 的 md5 判断当前是哪一版。
