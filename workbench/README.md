# 工作台证据核对

本目录提供可单独复测的只读视图、报告核对代码和数学模型。使用合成项目测试，无需设备或真实资料。公开站点不提供工作台服务，也不随构建发布本地快照。

## 在仓库根目录复测

第一条使用 Python 标准库。后两条要求本机已安装 Lean 4.19.0 和配套 Lake。最后一条在临时目录生成无外部依赖的 Lean 工程，把本目录的检查器复制到合成工程中运行。默认测试模式会跳过需要实际编译器的模型对照。

```sh
python3 -B -m unittest discover -s tests -p test_workbench_evidence.py -v
lean -DwarningAsError=true workbench/Evidence.lean
LEAN_NUM_THREADS=1 DIY_TEST_LEAN=1 python3 -B -m unittest discover -s tests -p test_workbench_evidence.py -v
```

## 资料、版本与追溯

从项目详情打开「制作版本与证据」，逐段看登记值，展开「核对版本与来源资料」。版本段数相同仍可能是不同版本。快照时间表示工作台何时生成，不能证明文件此刻未变。

- **选择资料**　只在当前项目的 `sources` 和已登记的 `documents` 中按完整相对路径匹配。唯一匹配且有完整摘要才给出版本链接。无匹配、多个匹配或无摘要时先核对来源，禁止按同名文件猜测。文件已变会返回 409，重建视图并重新选取。原有不带摘要的普通文档入口只读取当前位置。
- **核对证据**　项目页和验证中心共用版本栏。验证入口用 `verify.html#<项目ID>`，无追溯时回到该项目的检查回执。过期的 PASS 仅供查历史。只有报告、定理映射和对应的未过期回执同时支持，证明层才显示通过。模拟、脚本、运行、人工验收独立列示。核对缺失的资料和检查项后再生成快照，展示不触发执行或授权。
- **核对定理归属**　优先在追溯表写报告中的全限定名。短名须在整份报告中唯一。若指定模块，还要在 `proof/src/` 对应的 Lean 文件内核对命名空间和声明，不能把模块名直接拼成定理名。未指定模块时只能核对报告。歧义时补全名，缺少声明时核实来源。旧快照缺归属依据时保留报告记录，按当前输入重新检查并生成视图后再判断。
- **维护**　保留现有目录和派生视图。读取旧快照时，`/api/workbench` 按同项目回执在内存中更新追溯展示。磁盘旧 JSON 不会自动更新。优先跑 [离线回归](../tests/test_workbench_evidence.py)。可选的作者端检查包括 `python3 workbench/check_evidence_ui.py`（已安装 Playwright 和 Chrome）及 `lean workbench/Evidence.lean`（Lean 4.19）。网站运行无需这些工具。

[查看本次反例、测量与限制](EVIDENCE_REVIEW.md)
